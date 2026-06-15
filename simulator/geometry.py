# -*- coding: utf-8 -*-
"""
geometry.py - Analytic raycasting (plane / box / cylinder).

Responsibilities (CLAUDE.md 6.1 step 2):
    - generate per-pixel ray directions from FOV/resolution (incl. rays_per_pixel sub-rays)
    - analytic intersection against all scene surfaces, keep nearest hit
    - output per-ray: t_hit (distance m), surface normal, material_id (object_id)
    - provide the 1D Gaussian beam profile (line-scan horizontal energy distribution)

Coordinates: see scene.py (sensor at origin, +Z optical axis, +X right, +Y up).
Fully vectorized (NumPy); few surfaces, so "compute t per surface then argmin".

Note: this module computes geometry + incidence only; reflected energy is optics.py
(the two are decoupled).
"""

from dataclasses import dataclass
import numpy as np

from .scene import Scene, ObjectType


# =============================================================================
# Camera intrinsics - derived from FOV; shared by raycasting and B3/B4 unprojection
# =============================================================================
@dataclass
class Intrinsics:
    """Pinhole intrinsics. fx/fy focal length (pixels), cx/cy principal point (pixels)."""
    fx: float
    fy: float
    cx: float
    cy: float
    W: int
    H: int


def make_intrinsics(config) -> Intrinsics:
    """Derive pinhole intrinsics from config FOV and resolution."""
    W, H = config['W'], config['H']
    fov_x = np.deg2rad(config['fov_x_deg'])
    fov_y = np.deg2rad(config['fov_y_deg'])
    fx = (W / 2.0) / np.tan(fov_x / 2.0)
    fy = (H / 2.0) / np.tan(fov_y / 2.0)
    cx = (W - 1) / 2.0
    cy = (H - 1) / 2.0
    return Intrinsics(fx=fx, fy=fy, cx=cx, cy=cy, W=W, H=H)


# 2x2 sub-ray offsets within a pixel (rays_per_pixel=4), for mixed-pixel edges
_SUBRAY_OFFSETS_2x2 = np.array([[-0.25, -0.25], [-0.25, 0.25],
                                [0.25, -0.25], [0.25, 0.25]], dtype=np.float64)


def generate_ray_directions(config, intr: Intrinsics):
    """
    Generate the unit direction for each (pixel, sub-ray).

    Returns:
        dirs : (H, W, R, 3) np.ndarray, unit directions (world frame, origin at sensor)
    where R = rays_per_pixel. Image row i increasing maps to world -Y (down), hence -y.
    """
    H, W = config['H'], config['W']
    R = config['rays_per_pixel']
    assert R == 4, "generate_ray_directions currently implements only 2x2 sub-rays (R=4)"

    ii, jj = np.meshgrid(np.arange(H), np.arange(W), indexing='ij')  # (H, W)
    # expand to (H, W, R) and add sub-ray offsets
    u = jj[..., None] + _SUBRAY_OFFSETS_2x2[:, 0]   # (H, W, R) horizontal pixel coord
    v = ii[..., None] + _SUBRAY_OFFSETS_2x2[:, 1]   # (H, W, R) vertical pixel coord

    x = (u - intr.cx) / intr.fx
    y = -(v - intr.cy) / intr.fy
    z = np.ones_like(x)
    dirs = np.stack([x, y, z], axis=-1)             # (H, W, R, 3)
    dirs /= np.linalg.norm(dirs, axis=-1, keepdims=True)
    return dirs


def horizontal_beam_profile(config):
    """
    1D Gaussian beam profile: in line-scan a whole row (W channels) is illuminated at
    once, with laser energy Gaussian across x (brightest center channel, dimmer edges).

    Returns:
        weight : (W,) np.ndarray, energy weight normalized to 1.0 at center
    """
    W = config['W']
    # Uniform beam: every channel gets the peak (center) energy -> no center-bright/
    # edge-dim gradient. Simplifies the environment so the HR blooming halo is equally
    # bright across the row (OURS then recovers the full halo, not just the bright center).
    if config.get('beam_uniform', False):
        return np.ones(W)
    sigma = config['gaussian_sigma_normalized']
    # normalized horizontal coordinate u_norm in [-1, 1]
    if W > 1:
        u_norm = (np.arange(W) - (W - 1) / 2.0) / ((W - 1) / 2.0)
    else:
        u_norm = np.zeros(1)
    return np.exp(-0.5 * (u_norm / sigma) ** 2)


# =============================================================================
# Pixel-center ray dirs + unproject / reproject (shared by B3/B4 point-cloud post-proc)
# =============================================================================
def pixel_center_dirs(intr: Intrinsics) -> np.ndarray:
    """Unit ray direction through each PIXEL CENTER -> (H, W, 3). (Sub-ray free; B3/B4
    operate on the per-pixel depth map, so one ray per pixel.)"""
    ii, jj = np.meshgrid(np.arange(intr.H), np.arange(intr.W), indexing='ij')
    x = (jj - intr.cx) / intr.fx
    y = -(ii - intr.cy) / intr.fy
    z = np.ones_like(x, dtype=np.float64)
    dirs = np.stack([x, y, z], axis=-1)
    return dirs / np.linalg.norm(dirs, axis=-1, keepdims=True)


def unproject_depth(depth_map: np.ndarray, intr: Intrinsics) -> np.ndarray:
    """Back-project a depth map (RANGE along the ray, m) to a 3D point grid (H, W, 3).
    point = pixel_center_dir * range. Invalid (nan) depths give nan points."""
    return pixel_center_dirs(intr) * depth_map[..., None]


def plane_range_map(normal: np.ndarray, offset: float, intr: Intrinsics) -> np.ndarray:
    """For a plane {x : normal.x = offset}, return the RANGE (m) at which each pixel's
    center ray hits it: t = offset / (normal . dir). Used by B3 to fill cleaned ghost
    pixels with the recovered background-plane depth. inf where the ray is parallel."""
    dirs = pixel_center_dirs(intr)                       # (H,W,3)
    denom = dirs @ normal                                # (H,W)
    with np.errstate(divide='ignore', invalid='ignore'):
        t = offset / denom
    t[~np.isfinite(t)] = np.inf
    return t


# =============================================================================
# Per-surface ray intersection (vectorized; input D:(N,3), origin fixed at 0)
# Returns: t (N,) hit distance (+inf on miss), normal (N,3) outward normal at hit
# =============================================================================
_INF = np.inf


def _intersect_background_plane(D, z_m):
    """Infinite background plane z = z_m, normal (0,0,-1). Origin at 0, so t = z_m / D_z."""
    N = D.shape[0]
    Dz = D[:, 2]
    t = np.full(N, _INF)
    valid = Dz > 1e-9
    t[valid] = z_m / Dz[valid]
    t[t <= 0] = _INF
    normal = np.tile(np.array([0.0, 0.0, -1.0]), (N, 1))
    return t, normal


def _roll_local_xy(hit, center, roll_deg):
    """Express the hit point in the object's in-plane frame, UN-rotated by roll_deg about the
    optical +Z axis (so an axis-aligned extent test handles an in-plane-rolled target). Returns
    (lx, ly) local coordinates relative to the object center."""
    dx = hit[:, 0] - center[0]
    dy = hit[:, 1] - center[1]
    if roll_deg == 0.0:
        return dx, dy
    r = np.deg2rad(roll_deg)
    c, s = np.cos(r), np.sin(r)
    return c * dx + s * dy, -s * dx + c * dy


def _intersect_finite_plane(D, center, width_x, height_y, roll_deg=0.0):
    """Finite rectangle facing the sensor (normal -Z), center 'center', width_x by height_y.
    roll_deg rotates it in-plane about +Z (normal/depth unchanged)."""
    N = D.shape[0]
    pz = center[2]
    Dz = D[:, 2]
    t = np.full(N, _INF)
    valid = Dz > 1e-9
    t[valid] = pz / Dz[valid]
    t[t <= 0] = _INF
    # is the hit point inside the (possibly rolled) rectangle?
    hit = D * t[:, None]                            # (N,3)
    lx, ly = _roll_local_xy(hit, center, roll_deg)
    inside = (np.abs(lx) <= width_x / 2.0) & (np.abs(ly) <= height_y / 2.0)
    t[~inside] = _INF
    normal = np.tile(np.array([0.0, 0.0, -1.0]), (N, 1))
    return t, normal


def _intersect_disk(D, center, width_x, height_y, roll_deg=0.0):
    """Flat ellipse/circle facing the sensor (normal -Z), center 'center', full extents
    width_x by height_y (ellipse inscribed; circle when width_x == height_y). roll_deg rotates
    it in-plane about +Z (matters for an ellipse; a circle is roll-invariant)."""
    N = D.shape[0]
    pz = center[2]
    Dz = D[:, 2]
    t = np.full(N, _INF)
    valid = Dz > 1e-9
    t[valid] = pz / Dz[valid]
    t[t <= 0] = _INF
    hit = D * t[:, None]                            # (N,3)
    ax = np.maximum(width_x / 2.0, 1e-9)
    ay = np.maximum(height_y / 2.0, 1e-9)
    lx, ly = _roll_local_xy(hit, center, roll_deg)
    inside = ((lx / ax) ** 2 + (ly / ay) ** 2) <= 1.0
    t[~inside] = _INF
    normal = np.tile(np.array([0.0, 0.0, -1.0]), (N, 1))
    return t, normal


def _intersect_box(D, center, size_xyz):
    """Axis-aligned box (AABB) slab method. size_xyz are full sizes, origin at 0."""
    N = D.shape[0]
    bmin = center - size_xyz / 2.0
    bmax = center + size_xyz / 2.0
    # avoid divide-by-zero (rays near-parallel to an axis)
    Dsafe = np.where(np.abs(D) < 1e-12, 1e-12, D)
    t_lo = (bmin - 0.0) / Dsafe                     # origin O=0
    t_hi = (bmax - 0.0) / Dsafe
    t1 = np.minimum(t_lo, t_hi)                     # (N,3) per-axis near intersection
    t2 = np.maximum(t_lo, t_hi)                     # (N,3) per-axis far intersection
    tmin = np.max(t1, axis=1)                       # entry point
    tmax = np.min(t2, axis=1)                       # exit point
    hit = (tmax >= tmin) & (tmax > 0)
    t = np.where(tmin > 0, tmin, tmax)              # take positive entry point
    t = np.where(hit, t, _INF)
    t[t <= 0] = _INF

    # normal: from the axis that determined tmin; direction opposes the ray's component (entry face)
    axis_sel = np.argmax(t1, axis=1)                # (N,)
    normal = np.zeros((N, 3))
    rows = np.arange(N)
    normal[rows, axis_sel] = -np.sign(D[rows, axis_sel])
    return t, normal


def _intersect_cylinder(D, center, radius, height):
    """Upright cylinder (axis along +Y), side surface only (no caps). Origin at 0."""
    N = D.shape[0]
    cx, cy, cz = center
    Dx, Dy, Dz = D[:, 0], D[:, 1], D[:, 2]
    # (x-cx)^2 + (z-cz)^2 = r^2, with x = t*Dx, z = t*Dz (O=0)
    a = Dx ** 2 + Dz ** 2
    b = 2.0 * ((-cx) * Dx + (-cz) * Dz)
    c = cx ** 2 + cz ** 2 - radius ** 2
    disc = b ** 2 - 4.0 * a * c
    t = np.full(N, _INF)
    normal = np.zeros((N, 3))

    ok = (disc >= 0) & (a > 1e-12)
    sqrt_disc = np.sqrt(np.where(ok, disc, 0.0))
    t_near = np.where(ok, (-b - sqrt_disc) / (2.0 * a), _INF)
    t_far = np.where(ok, (-b + sqrt_disc) / (2.0 * a), _INF)

    # near root must have t>0 and hit within cylinder height; otherwise try far root
    for t_cand in (t_near, t_far):
        py = t_cand * Dy
        within_h = np.abs(py - cy) <= height / 2.0
        good = ok & (t_cand > 1e-9) & within_h & (t_cand < t)  # keep the closer valid root
        t = np.where(good, t_cand, t)

    # side-surface normal at hit = normalize(px-cx, 0, pz-cz)
    hit_pt = D * t[:, None]
    nx = hit_pt[:, 0] - cx
    nz = hit_pt[:, 2] - cz
    nlen = np.sqrt(nx ** 2 + nz ** 2)
    valid = np.isfinite(t) & (nlen > 1e-12)
    normal[valid, 0] = nx[valid] / nlen[valid]
    normal[valid, 2] = nz[valid] / nlen[valid]
    return t, normal


# =============================================================================
# RaycastResult + main entry point
# =============================================================================
@dataclass
class RaycastResult:
    """
    Raycasting output (per pixel, per sub-ray). All shapes are prefixed (H, W, R).

        t_hit       : (H, W, R) hit distance (m), +inf on miss
        hit_normal  : (H, W, R, 3) outward normal at hit (unit vector)
        material_id : (H, W, R) int, object_id of the hit surface (0=background)
        ray_dir     : (H, W, R, 3) unit ray direction
        beam_weight : (W,) horizontal 1D Gaussian energy weight (center=1)
        valid       : (H, W, R) bool, whether any surface was hit
    """
    t_hit: np.ndarray
    hit_normal: np.ndarray
    material_id: np.ndarray
    ray_dir: np.ndarray
    beam_weight: np.ndarray
    valid: np.ndarray

    def cos_incidence(self):
        """
        Incidence cosine |cos theta| = |dot(-ray_dir, normal)|, used by the optics diffuse term.
        Returns (H, W, R) in [0, 1].
        """
        cos = -np.sum(self.ray_dir * self.hit_normal, axis=-1)
        return np.abs(cos)

    def nearest_depth_map(self):
        """
        Aggregate sub-rays into a per-pixel depth map (nearest hit, for debug viz).
        Returns (H, W); all-miss pixels are +inf.
        """
        return np.min(self.t_hit, axis=-1)


def raycast_scene(scene: Scene, config, intr: Intrinsics = None, debug: bool = False) -> RaycastResult:
    """
    Analytic raycasting against the whole scene.

    Args:
        scene  : Scene
        config : SYSTEM_CONFIG dict
        intr   : Intrinsics; if None, derived from config
        debug  : if True, print intermediate stats (checkpoint)
    Returns:
        RaycastResult
    """
    if intr is None:
        intr = make_intrinsics(config)

    H, W = config['H'], config['W']
    R = config['rays_per_pixel']

    dirs = generate_ray_directions(config, intr)    # (H, W, R, 3)
    D = dirs.reshape(-1, 3)                          # (N, 3), N = H*W*R
    N = D.shape[0]

    # collect (t, normal, object_id) for every surface
    surf_t = []      # list of (N,)
    surf_n = []      # list of (N,3)
    surf_id = []     # list of int

    # background (object_id=0)
    t_bg, n_bg = _intersect_background_plane(D, scene.background.z_m)
    surf_t.append(t_bg); surf_n.append(n_bg); surf_id.append(scene.background.object_id)

    # foreground objects
    for o in scene.objects:
        roll = getattr(o, 'roll_deg', 0.0)
        if o.obj_type == ObjectType.PLANE:
            t, n = _intersect_finite_plane(D, o.position, o.size[0], o.size[1], roll)
        elif o.obj_type == ObjectType.BOX:
            t, n = _intersect_box(D, o.position, o.size)
        elif o.obj_type == ObjectType.CYLINDER:
            t, n = _intersect_cylinder(D, o.position, o.size[0], o.size[1])
        elif o.obj_type == ObjectType.DISK:
            t, n = _intersect_disk(D, o.position, o.size[0], o.size[1], roll)
        else:
            raise ValueError(f"Unknown object type: {o.obj_type}")
        surf_t.append(t); surf_n.append(n); surf_id.append(o.object_id)

    T_stack = np.stack(surf_t, axis=0)              # (M, N)
    N_stack = np.stack(surf_n, axis=0)              # (M, N, 3)
    id_arr = np.array(surf_id)                      # (M,)

    nearest = np.argmin(T_stack, axis=0)            # (N,)
    rows = np.arange(N)
    t_hit = T_stack[nearest, rows]                  # (N,)
    hit_normal = N_stack[nearest, rows, :]          # (N, 3)
    material_id = id_arr[nearest]                    # (N,)
    valid = np.isfinite(t_hit)

    # reshape back to (H, W, R, ...)
    t_hit = t_hit.reshape(H, W, R)
    hit_normal = hit_normal.reshape(H, W, R, 3)
    material_id = material_id.reshape(H, W, R).astype(np.int32)
    valid = valid.reshape(H, W, R)
    beam_weight = horizontal_beam_profile(config)

    result = RaycastResult(t_hit=t_hit, hit_normal=hit_normal, material_id=material_id,
                           ray_dir=dirs, beam_weight=beam_weight, valid=valid)

    if debug:
        depth = result.nearest_depth_map()
        finite = depth[np.isfinite(depth)]
        print("[geometry.py checkpoint] raycast_scene")
        print(f"  rays total      : {N} ({H}x{W}x{R})")
        print(f"  hit rate        : {100.0 * valid.mean():.2f}%")
        print(f"  depth range (m) : min={finite.min():.3f} max={finite.max():.3f} "
              f"mean={finite.mean():.3f}")
        ids, counts = np.unique(material_id, return_counts=True)
        print(f"  material_id hist: {dict(zip(ids.tolist(), counts.tolist()))}")
        print(f"  beam weight     : center={beam_weight[W // 2]:.3f} "
              f"edge={beam_weight[0]:.3f}")

    return result


if __name__ == "__main__":
    # ---- Debug checkpoint: raycast a test scene and save a depth map PNG ----
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, get_debug_dir
    from simulator.scenes import s3_multi_object

    scene = s3_multi_object(SYSTEM_CONFIG)   # FOV-scaled (multi-object)

    res = raycast_scene(scene, SYSTEM_CONFIG, debug=True)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import os
        depth = res.nearest_depth_map()
        depth_vis = np.where(np.isfinite(depth), depth, np.nan)
        plt.figure(figsize=(5, 5))
        im = plt.imshow(depth_vis, cmap="viridis")
        plt.colorbar(im, label="distance (m)")
        plt.title("geometry checkpoint: nearest depth map")
        out = os.path.join(get_debug_dir("geometry"), "debug_geometry_depth.png")
        plt.savefig(out, dpi=120, bbox_inches="tight")
        print(f"  saved depth map -> {out}")
    except Exception as e:
        print(f"  [warn] depth map not saved: {e}")
