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
                        (dielectric ~0.04 for retro signs; the strong return is rho_retro)
        rho_diffuse   : diffuse (Lambertian) reflectance component
        roughness     : surface roughness m (Beckmann); smaller -> more mirror-like (stronger glare); ~(0, 1]
        name          : human-readable name (debug)
        rho_retro     : retro-reflective gain (NOT a [0,1] albedo). Folds ASTM R_A + the narrow
                        retro-cone concentration gain into one calibration scalar. 0 = non-retro.
        roll_deg      : in-plane roll (deg), rotation about the optical +Z axis in the image
                        plane. Only the sensor-facing planar primitives (PLANE, DISK) honor it
                        (a flat facing target stays flat under roll: normal/depth unchanged, only
                        its in-plane orientation rotates). 0 = axis-aligned. Used by the S5
                        lateral-resolution study: a rolled stripe projects a smaller gap onto the
                        horizontal scan axis, so lateral resolution becomes angle-dependent.

    Reflectance convention (used by optics.py):
        rho_total = rho_specular + rho_diffuse (geometry/GT albedo; EXCLUDES rho_retro);
        is_hr when rho_total > 0.7 OR rho_retro > 0 (a retro sign's albedo is <0.7 but it is HR).
    """
    obj_type: ObjectType
    object_id: int
    position: np.ndarray
    size: np.ndarray
    rho_specular: float
    rho_diffuse: float
    roughness: float = 0.1
    name: str = ""
    rho_retro: float = 0.0
    roll_deg: float = 0.0

    def __post_init__(self):
        # normalize to float ndarrays so downstream vectorization is safe
        self.position = np.asarray(self.position, dtype=np.float64).reshape(3)
        self.size = np.asarray(self.size, dtype=np.float64).reshape(3)

    @property
    def rho_total(self) -> float:
        """Albedo (specular + diffuse) for GT/geometry; intentionally EXCLUDES rho_retro."""
        return self.rho_specular + self.rho_diffuse

    @property
    def is_hr(self) -> bool:
        """High-Reflective: rho_total > 0.7 OR a retroreflector (rho_retro > 0). A retro sign's
        dielectric albedo (F0 ~0.04 + diffuse) is < 0.7, yet it is physically HR -> the label
        must not drop (it gates blooming and the GT glare masks)."""
        return (self.rho_total > 0.7) or (self.rho_retro > 0.0)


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
    rho_retro: float = 0.0      # background is never retroreflective
    object_id: int = 0

    @property
    def rho_total(self) -> float:
        return self.rho_specular + self.rho_diffuse

    @property
    def is_hr(self) -> bool:
        return (self.rho_total > 0.7) or (self.rho_retro > 0.0)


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
        Build object_id -> (rho_specular, rho_diffuse, roughness, rho_retro) lookup arrays
        for vectorized use in optics.py.

        Returns:
            rho_spec  : (max_id+1,) np.ndarray
            rho_diff  : (max_id+1,) np.ndarray
            roughness : (max_id+1,) np.ndarray
            rho_retro : (max_id+1,) np.ndarray  (0 for non-retro materials)
            index 0 is the background.
        """
        max_id = max([self.background.object_id] + [o.object_id for o in self.objects])
        rho_spec = np.zeros(max_id + 1, dtype=np.float64)
        rho_diff = np.zeros(max_id + 1, dtype=np.float64)
        roughness = np.full(max_id + 1, 0.1, dtype=np.float64)
        rho_retro = np.zeros(max_id + 1, dtype=np.float64)
        rho_spec[self.background.object_id] = self.background.rho_specular
        rho_diff[self.background.object_id] = self.background.rho_diffuse
        roughness[self.background.object_id] = self.background.roughness
        rho_retro[self.background.object_id] = self.background.rho_retro
        for o in self.objects:
            rho_spec[o.object_id] = o.rho_specular
            rho_diff[o.object_id] = o.rho_diffuse
            roughness[o.object_id] = o.roughness
            rho_retro[o.object_id] = o.rho_retro
        return rho_spec, rho_diff, roughness, rho_retro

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
               roughness=0.1, name="", rho_retro=0.0, roll_deg=0.0):
    """Build a finite rectangle facing the sensor (normal -Z). roll_deg rotates it in-plane."""
    return SceneObject(ObjectType.PLANE, object_id,
                       np.asarray(center, float), np.array([width_x, height_y, 0.0]),
                       rho_specular, rho_diffuse, roughness, name, rho_retro=rho_retro,
                       roll_deg=roll_deg)


def make_box(object_id, center, size_xyz, rho_specular, rho_diffuse,
             roughness=0.1, name="", rho_retro=0.0):
    """Build an axis-aligned box (AABB); size_xyz are full sizes (m)."""
    return SceneObject(ObjectType.BOX, object_id,
                       np.asarray(center, float), np.asarray(size_xyz, float),
                       rho_specular, rho_diffuse, roughness, name, rho_retro=rho_retro)


def make_cylinder(object_id, center, radius, height, rho_specular, rho_diffuse,
                  roughness=0.1, name="", rho_retro=0.0):
    """Build an upright cylinder (axis along +Y); center is the cylinder center."""
    return SceneObject(ObjectType.CYLINDER, object_id,
                       np.asarray(center, float), np.array([radius, height, 0.0]),
                       rho_specular, rho_diffuse, roughness, name, rho_retro=rho_retro)


def make_disk(object_id, center, width_x, height_y, rho_specular, rho_diffuse,
              roughness=0.1, name="", rho_retro=0.0, roll_deg=0.0):
    """Build a flat ellipse/circle facing the sensor (normal -Z). width_x/height_y are the
    FULL extents (ellipse inscribed; circle when width_x == height_y). roll_deg rotates in-plane."""
    return SceneObject(ObjectType.DISK, object_id,
                       np.asarray(center, float), np.array([width_x, height_y, 0.0]),
                       rho_specular, rho_diffuse, roughness, name, rho_retro=rho_retro,
                       roll_deg=roll_deg)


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
    rho_spec, rho_diff, roughness, rho_retro = scene.reflectivity_lookup()
    print(f"reflectivity LUT (spec): {rho_spec.tolist()}")
    print(f"reflectivity LUT (diff): {rho_diff.tolist()}")
    print(f"roughness LUT          : {roughness.tolist()}")
    print(f"retro LUT              : {rho_retro.tolist()}")
