# -*- coding: utf-8 -*-
"""
scene.py - Scene definition (object list + background).

Coordinate convention (shared across the whole simulator):
    - sensor (LiDAR) at the origin (0, 0, 0)
    - +Z is the optical axis (into the scene, distance positive)
    - +X right, +Y up
    - units: meters (m)

This module only DESCRIBES the scene (data structures + factory functions); it
does no geometry. Raycasting is geometry.py, reflection is optics.py; they are
decoupled (CLAUDE.md 9.1).

material_id / object_id convention:
    0 = background (wall)
    1, 2, 3, ... = foreground objects (in insertion order)
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List
import numpy as np


class ObjectType(Enum):
    """Supported analytic primitive types (matched in geometry.py intersections)."""
    PLANE = "plane"        # finite rectangle facing the sensor (normal -Z)
    BOX = "box"            # axis-aligned box (AABB): center + per-axis size
    CYLINDER = "cylinder"  # upright cylinder (axis along +Y): center + (radius, height)
    DISK = "disk"          # flat ellipse/circle facing the sensor (normal -Z): size=(width_x, height_y, 0)


@dataclass
class SceneObject:
    """
    A single foreground object.

    Fields:
        obj_type      : ObjectType, primitive type
        object_id     : int, unique id within the scene (>=1; 0 reserved for background)
        position      : (3,) np.ndarray, object center (m)
        size          : (3,) np.ndarray, size (m), interpreted per type:
                          - PLANE   : (width_x, height_y, _) last ignored, zero thickness
                          - BOX     : (size_x, size_y, size_z) full sizes (not half)
                          - CYLINDER: (radius, height, _) last ignored
        rho_specular  : specular reflectance component; used as Cook-Torrance Fresnel F0
        rho_diffuse   : diffuse (Lambertian) reflectance component
        roughness     : surface roughness m (Beckmann); smaller -> more mirror-like (stronger glare); ~(0, 1]
        name          : human-readable name (debug)

    Reflectance convention (used by optics.py):
        total reflectance rho ~= rho_specular + rho_diffuse; is_hr when rho > 0.7 (CLAUDE.md 6.4)
    """
    obj_type: ObjectType
    object_id: int
    position: np.ndarray
    size: np.ndarray
    rho_specular: float
    rho_diffuse: float
    roughness: float = 0.1
    name: str = ""

    def __post_init__(self):
        # normalize to float ndarrays so downstream vectorization is safe
        self.position = np.asarray(self.position, dtype=np.float64).reshape(3)
        self.size = np.asarray(self.size, dtype=np.float64).reshape(3)

    @property
    def rho_total(self) -> float:
        """Total reflectance (specular + diffuse), used for GT and is_hr."""
        return self.rho_specular + self.rho_diffuse

    @property
    def is_hr(self) -> bool:
        """Whether this is a High-Reflective object, threshold rho > 0.7 (CLAUDE.md 6.4)."""
        return self.rho_total > 0.7


@dataclass
class Background:
    """
    Background wall: an infinite plane at z = z_m, normal facing the sensor (-Z).
    object_id is fixed to 0.
    """
    z_m: float
    rho_specular: float = 0.0
    rho_diffuse: float = 0.5
    roughness: float = 0.5      # walls are usually rough (diffuse-dominated), near-zero specular
    object_id: int = 0

    @property
    def rho_total(self) -> float:
        return self.rho_specular + self.rho_diffuse

    @property
    def is_hr(self) -> bool:
        return self.rho_total > 0.7


@dataclass
class Scene:
    """
    Full scene = background + list of foreground objects.

    Fields:
        name       : scene name (matches S1..S6 in CLAUDE.md 7)
        background : Background
        objects    : List[SceneObject]
    """
    name: str
    background: Background
    objects: List[SceneObject] = field(default_factory=list)

    def add(self, obj: SceneObject) -> SceneObject:
        """Add a foreground object and return it (chainable)."""
        self.objects.append(obj)
        return obj

    def reflectivity_lookup(self):
        """
        Build object_id -> (rho_specular, rho_diffuse, roughness) lookup arrays for
        vectorized use in optics.py.

        Returns:
            rho_spec  : (max_id+1,) np.ndarray
            rho_diff  : (max_id+1,) np.ndarray
            roughness : (max_id+1,) np.ndarray
            index 0 is the background.
        """
        max_id = max([self.background.object_id] + [o.object_id for o in self.objects])
        rho_spec = np.zeros(max_id + 1, dtype=np.float64)
        rho_diff = np.zeros(max_id + 1, dtype=np.float64)
        roughness = np.full(max_id + 1, 0.1, dtype=np.float64)
        rho_spec[self.background.object_id] = self.background.rho_specular
        rho_diff[self.background.object_id] = self.background.rho_diffuse
        roughness[self.background.object_id] = self.background.roughness
        for o in self.objects:
            rho_spec[o.object_id] = o.rho_specular
            rho_diff[o.object_id] = o.rho_diffuse
            roughness[o.object_id] = o.roughness
        return rho_spec, rho_diff, roughness

    def summary(self) -> str:
        """Return a scene summary string (for debug checkpoints)."""
        lines = [f"Scene '{self.name}': background wall at z={self.background.z_m:.2f}m "
                 f"(rho={self.background.rho_total:.2f}), {len(self.objects)} object(s)"]
        for o in self.objects:
            lines.append(
                f"  - id={o.object_id} {o.obj_type.value:8s} '{o.name}' "
                f"pos={o.position.tolist()} size={o.size.tolist()} "
                f"rho={o.rho_total:.2f} (spec={o.rho_specular:.2f} diff={o.rho_diffuse:.2f} "
                f"m={o.roughness:.2f}){' [HR]' if o.is_hr else ''}"
            )
        return "\n".join(lines)


# =============================================================================
# Factory functions (convenience for scenes.py and tests; caller manages ids)
# =============================================================================
def make_plane(object_id, center, width_x, height_y, rho_specular, rho_diffuse,
               roughness=0.1, name=""):
    """Build a finite rectangle facing the sensor (normal -Z)."""
    return SceneObject(ObjectType.PLANE, object_id,
                       np.asarray(center, float), np.array([width_x, height_y, 0.0]),
                       rho_specular, rho_diffuse, roughness, name)


def make_box(object_id, center, size_xyz, rho_specular, rho_diffuse,
             roughness=0.1, name=""):
    """Build an axis-aligned box (AABB); size_xyz are full sizes (m)."""
    return SceneObject(ObjectType.BOX, object_id,
                       np.asarray(center, float), np.asarray(size_xyz, float),
                       rho_specular, rho_diffuse, roughness, name)


def make_cylinder(object_id, center, radius, height, rho_specular, rho_diffuse,
                  roughness=0.1, name=""):
    """Build an upright cylinder (axis along +Y); center is the cylinder center."""
    return SceneObject(ObjectType.CYLINDER, object_id,
                       np.asarray(center, float), np.array([radius, height, 0.0]),
                       rho_specular, rho_diffuse, roughness, name)


def make_disk(object_id, center, width_x, height_y, rho_specular, rho_diffuse,
              roughness=0.1, name=""):
    """Build a flat ellipse/circle facing the sensor (normal -Z). width_x/height_y are the
    FULL extents (ellipse inscribed; circle when width_x == height_y)."""
    return SceneObject(ObjectType.DISK, object_id,
                       np.asarray(center, float), np.array([width_x, height_y, 0.0]),
                       rho_specular, rho_diffuse, roughness, name)


if __name__ == "__main__":
    # ---- Debug checkpoint: build a minimal scene and print its summary ----
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG

    scene = Scene(
        name="debug_single_hr",
        background=Background(z_m=SYSTEM_CONFIG['background_z_m'], rho_diffuse=0.5),
    )
    scene.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[0.5, 0.5, 0.5],
                       rho_specular=0.6, rho_diffuse=0.35, roughness=0.1, name="HR_cube"))
    scene.add(make_cylinder(2, center=[1.0, 0.0, 8.0], radius=0.2, height=1.8,
                            rho_specular=0.05, rho_diffuse=0.35, roughness=0.4, name="person_pole"))

    print("[scene.py checkpoint]")
    print(scene.summary())
    rho_spec, rho_diff, roughness = scene.reflectivity_lookup()
    print(f"reflectivity LUT (spec): {rho_spec.tolist()}")
    print(f"reflectivity LUT (diff): {rho_diff.tolist()}")
    print(f"roughness LUT          : {roughness.tolist()}")
