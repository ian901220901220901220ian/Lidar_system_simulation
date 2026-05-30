# -*- coding: utf-8 -*-
"""
geometry.py — 解析幾何 raycasting (平面 / 方塊 / 圓柱)

職責 (CLAUDE.md §6.1 step 2):
    - 由 config 的 FOV / 解析度產生每 pixel 的光線方向 (含 rays_per_pixel 子光線)
    - 對場景所有表面做解析 intersection,取最近命中
    - 輸出 per-ray: t_hit (距離 m)、surface normal、material_id (object_id)
    - 提供 1D Gaussian beam profile (line-scan 水平方向能量分布)

座標系見 scene.py:感測器在原點,+Z 光軸,+X 右,+Y 上。
全程向量化 (NumPy),物體數量少時以「逐表面算 t、再取 argmin」合併。

註:本模組只算「幾何 + 入射方向」,反射能量由 optics.py 計算 (彼此不耦合)。
"""

from dataclasses import dataclass
import numpy as np

from .scene import Scene, ObjectType


# =============================================================================
# 相機內參 (intrinsics) — 由 FOV 推導,供 raycasting 與 B3/B4 unprojection 共用
# =============================================================================
@dataclass
class Intrinsics:
    """針孔模型內參。fx/fy 為焦距 (pixel),cx/cy 為主點 (pixel)。"""
    fx: float
    fy: float
    cx: float
    cy: float
    W: int
    H: int


def make_intrinsics(config) -> Intrinsics:
    """由 config 的 FOV 與解析度推導針孔內參。"""
    W, H = config['W'], config['H']
    fov_x = np.deg2rad(config['fov_x_deg'])
    fov_y = np.deg2rad(config['fov_y_deg'])
    fx = (W / 2.0) / np.tan(fov_x / 2.0)
    fy = (H / 2.0) / np.tan(fov_y / 2.0)
    cx = (W - 1) / 2.0
    cy = (H - 1) / 2.0
    return Intrinsics(fx=fx, fy=fy, cx=cx, cy=cy, W=W, H=H)


# 2×2 子光線在 pixel 內的偏移 (rays_per_pixel=4),處理 mixed-pixel 邊緣
_SUBRAY_OFFSETS_2x2 = np.array([[-0.25, -0.25], [-0.25, 0.25],
                                [0.25, -0.25], [0.25, 0.25]], dtype=np.float64)


def generate_ray_directions(config, intr: Intrinsics):
    """
    產生每個 (pixel, 子光線) 的單位方向向量。

    回傳:
        dirs : (H, W, R, 3) np.ndarray,單位方向 (世界座標,原點在感測器)
    其中 R = rays_per_pixel。影像列 i 增加對應世界 -Y (向下),故 y 取負號。
    """
    H, W = config['H'], config['W']
    R = config['rays_per_pixel']
    assert R == 4, "目前 generate_ray_directions 只實作 2x2 子光線 (R=4)"

    ii, jj = np.meshgrid(np.arange(H), np.arange(W), indexing='ij')  # (H, W)
    # 展成 (H, W, R) 後加子光線偏移
    u = jj[..., None] + _SUBRAY_OFFSETS_2x2[:, 0]   # (H, W, R) 水平 pixel 座標
    v = ii[..., None] + _SUBRAY_OFFSETS_2x2[:, 1]   # (H, W, R) 垂直 pixel 座標

    x = (u - intr.cx) / intr.fx
    y = -(v - intr.cy) / intr.fy
    z = np.ones_like(x)
    dirs = np.stack([x, y, z], axis=-1)             # (H, W, R, 3)
    dirs /= np.linalg.norm(dirs, axis=-1, keepdims=True)
    return dirs


def horizontal_beam_profile(config):
    """
    1D Gaussian beam profile:line-scan 中一整列 (W 個 channel) 同時被照亮,
    雷射能量沿水平方向呈高斯分布 (中央 channel 最亮,邊緣較暗)。

    回傳:
        weight : (W,) np.ndarray,正規化到中央 = 1.0 的能量權重
    """
    W = config['W']
    sigma = config['gaussian_sigma_normalized']
    # 正規化水平座標 u_norm in [-1, 1]
    if W > 1:
        u_norm = (np.arange(W) - (W - 1) / 2.0) / ((W - 1) / 2.0)
    else:
        u_norm = np.zeros(1)
    return np.exp(-0.5 * (u_norm / sigma) ** 2)


# =============================================================================
# 各幾何表面的 ray intersection (向量化,輸入 D:(N,3),原點固定在 0)
# 回傳: t (N,) 命中距離 (miss 為 +inf)、normal (N,3) 命中點外法向
# =============================================================================
_INF = np.inf


def _intersect_background_plane(D, z_m):
    """無限大背景平面 z = z_m,法向 (0,0,-1)。原點在 0,故 t = z_m / D_z。"""
    N = D.shape[0]
    Dz = D[:, 2]
    t = np.full(N, _INF)
    valid = Dz > 1e-9
    t[valid] = z_m / Dz[valid]
    t[t <= 0] = _INF
    normal = np.tile(np.array([0.0, 0.0, -1.0]), (N, 1))
    return t, normal


def _intersect_finite_plane(D, center, width_x, height_y):
    """正面朝向感測器 (法向 -Z) 的有限矩形平面,中心 center,水平 width_x、垂直 height_y。"""
    N = D.shape[0]
    pz = center[2]
    Dz = D[:, 2]
    t = np.full(N, _INF)
    valid = Dz > 1e-9
    t[valid] = pz / Dz[valid]
    t[t <= 0] = _INF
    # 命中點是否落在矩形範圍內
    hit = D * t[:, None]                            # (N,3)
    inside = (np.abs(hit[:, 0] - center[0]) <= width_x / 2.0) & \
             (np.abs(hit[:, 1] - center[1]) <= height_y / 2.0)
    t[~inside] = _INF
    normal = np.tile(np.array([0.0, 0.0, -1.0]), (N, 1))
    return t, normal


def _intersect_box(D, center, size_xyz):
    """軸對齊方塊 (AABB) slab method。size_xyz 為全尺寸,原點在 0。"""
    N = D.shape[0]
    bmin = center - size_xyz / 2.0
    bmax = center + size_xyz / 2.0
    # 避免除以 0:用極小值替代 (對應幾乎平行該軸的光線)
    Dsafe = np.where(np.abs(D) < 1e-12, 1e-12, D)
    t_lo = (bmin - 0.0) / Dsafe                     # 原點 O=0
    t_hi = (bmax - 0.0) / Dsafe
    t1 = np.minimum(t_lo, t_hi)                     # (N,3) 每軸近交點
    t2 = np.maximum(t_lo, t_hi)                     # (N,3) 每軸遠交點
    tmin = np.max(t1, axis=1)                       # 進入點
    tmax = np.min(t2, axis=1)                       # 離開點
    hit = (tmax >= tmin) & (tmax > 0)
    t = np.where(tmin > 0, tmin, tmax)              # 取正向進入點
    t = np.where(hit, t, _INF)
    t[t <= 0] = _INF

    # 法向:由決定 tmin 的軸決定,方向與光線該軸分量相反 (進入面朝外)
    axis_sel = np.argmax(t1, axis=1)                # (N,)
    normal = np.zeros((N, 3))
    rows = np.arange(N)
    normal[rows, axis_sel] = -np.sign(D[rows, axis_sel])
    return t, normal


def _intersect_cylinder(D, center, radius, height):
    """直立圓柱 (軸平行 +Y),側面 intersection (不含上下蓋)。原點在 0。"""
    N = D.shape[0]
    cx, cy, cz = center
    Dx, Dy, Dz = D[:, 0], D[:, 1], D[:, 2]
    # (x-cx)^2 + (z-cz)^2 = r^2,x = t*Dx, z = t*Dz (O=0)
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

    # 近交點需 t>0 且命中點落在圓柱高度範圍內,否則嘗試遠交點
    for t_cand in (t_near, t_far):
        py = t_cand * Dy
        within_h = np.abs(py - cy) <= height / 2.0
        good = ok & (t_cand > 1e-9) & within_h & (t_cand < t)  # 取更近的有效解
        t = np.where(good, t_cand, t)

    # 命中點側面法向 = (px-cx, 0, pz-cz) 正規化
    hit_pt = D * t[:, None]
    nx = hit_pt[:, 0] - cx
    nz = hit_pt[:, 2] - cz
    nlen = np.sqrt(nx ** 2 + nz ** 2)
    valid = np.isfinite(t) & (nlen > 1e-12)
    normal[valid, 0] = nx[valid] / nlen[valid]
    normal[valid, 2] = nz[valid] / nlen[valid]
    return t, normal


# =============================================================================
# RaycastResult + 主入口
# =============================================================================
@dataclass
class RaycastResult:
    """
    raycasting 輸出 (per pixel, per 子光線)。shape 前綴皆為 (H, W, R)。

        t_hit       : (H, W, R) 命中距離 (m),miss 為 +inf
        hit_normal  : (H, W, R, 3) 命中點外法向 (單位向量)
        material_id : (H, W, R) int,命中表面的 object_id (0=背景)
        ray_dir     : (H, W, R, 3) 光線單位方向
        beam_weight : (W,) 水平 1D 高斯能量權重 (中央=1)
        valid       : (H, W, R) bool,是否命中任何表面
    """
    t_hit: np.ndarray
    hit_normal: np.ndarray
    material_id: np.ndarray
    ray_dir: np.ndarray
    beam_weight: np.ndarray
    valid: np.ndarray

    def cos_incidence(self):
        """
        入射角餘弦 |cos θ| = |dot(-ray_dir, normal)|,供 optics diffuse 項使用。
        回傳 (H, W, R),範圍 [0, 1]。
        """
        cos = -np.sum(self.ray_dir * self.hit_normal, axis=-1)
        return np.abs(cos)

    def nearest_depth_map(self):
        """
        將子光線聚合成 per-pixel 深度圖 (取最近命中,debug 視覺化用)。
        回傳 (H, W),全 miss 的 pixel 為 +inf。
        """
        return np.min(self.t_hit, axis=-1)


def raycast_scene(scene: Scene, config, intr: Intrinsics = None, debug: bool = False) -> RaycastResult:
    """
    對整個場景做解析 raycasting。

    參數:
        scene  : Scene
        config : SYSTEM_CONFIG dict
        intr   : Intrinsics,None 則由 config 自動推導
        debug  : True 時印出英文中間統計 (checkpoint)
    回傳:
        RaycastResult
    """
    if intr is None:
        intr = make_intrinsics(config)

    H, W = config['H'], config['W']
    R = config['rays_per_pixel']

    dirs = generate_ray_directions(config, intr)    # (H, W, R, 3)
    D = dirs.reshape(-1, 3)                          # (N, 3),N = H*W*R
    N = D.shape[0]

    # 收集所有表面的 (t, normal, object_id)
    surf_t = []      # list of (N,)
    surf_n = []      # list of (N,3)
    surf_id = []     # list of int

    # 背景 (object_id=0)
    t_bg, n_bg = _intersect_background_plane(D, scene.background.z_m)
    surf_t.append(t_bg); surf_n.append(n_bg); surf_id.append(scene.background.object_id)

    # 前景物體
    for o in scene.objects:
        if o.obj_type == ObjectType.PLANE:
            t, n = _intersect_finite_plane(D, o.position, o.size[0], o.size[1])
        elif o.obj_type == ObjectType.BOX:
            t, n = _intersect_box(D, o.position, o.size)
        elif o.obj_type == ObjectType.CYLINDER:
            t, n = _intersect_cylinder(D, o.position, o.size[0], o.size[1])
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

    # reshape 回 (H, W, R, ...)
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
    from simulator.scene import Scene, Background, make_box, make_cylinder

    scene = Scene(name="debug_geom",
                  background=Background(z_m=SYSTEM_CONFIG['background_z_m'], rho_diffuse=0.5))
    scene.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[0.5, 0.5, 0.5],
                       rho_specular=0.6, rho_diffuse=0.35, name="HR_cube"))
    scene.add(make_cylinder(2, center=[1.5, 0.0, 8.0], radius=0.2, height=1.8,
                            rho_specular=0.05, rho_diffuse=0.35, name="person_pole"))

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
