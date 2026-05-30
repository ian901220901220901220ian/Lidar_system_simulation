# -*- coding: utf-8 -*-
"""
ground_truth.py — GroundTruth dataclass + 場景轉 GT 邏輯 (CLAUDE.md §6.4)

由 Scene + RaycastResult 產生 per-pixel ground truth,供 evaluation 計算各 metric。
GT 來自「幾何真值」(raycasting),與感測器雜訊無關。

mixed-pixel 結構:每 pixel 有 rays_per_pixel 條子光線,若打到 ≥2 個不同物體 →
是混合像素 (邊緣),記錄前景/背景兩層 (n_layers 最多 2,§6.4)。

is_glare_affected:HR 物體經 line-scan blooming PSF 影響的區域 (HR 像素 + 水平halo),
這些像素即使幾何上非 mixed,也可能被眩光鬼影污染 → OURS / background recall 的評估重點。
"""

from dataclasses import dataclass
import numpy as np
from scipy.ndimage import binary_dilation

from .geometry import RaycastResult
from .scene import Scene


@dataclass
class GroundTruth:
    # --- 幾何 GT ---
    true_distance: np.ndarray        # (H, W) 真實距離 (m),取最近表面 (foreground)
    surface_normal: np.ndarray       # (H, W, 3) 主表面外法向
    object_id: np.ndarray            # (H, W) int,0=background,主表面 (占像素多數) 的 id

    # --- 材質 GT ---
    true_reflectivity: np.ndarray    # (H, W) 主表面 rho (= spec + diff)
    is_hr: np.ndarray                # (H, W) bool,rho > 0.7

    # --- Mixed-pixel 結構 ---
    is_mixed_pixel: np.ndarray       # (H, W) bool,子光線打到 ≥2 物體
    n_layers: np.ndarray             # (H, W) int,1 或 2
    layer_distances: np.ndarray      # (H, W, 2) [foreground, background] (m)
    layer_reflectivities: np.ndarray # (H, W, 2) [fg_rho, bg_rho]

    # --- 評估專用 ---
    is_glare_affected: np.ndarray    # (H, W) bool,HR PSF 影響區 (HR + 水平 halo)

    # --- 環境參數 ---
    ambient_kcps: float
    laser_pulses: int

    def summary(self) -> str:
        """回傳 GT 摘要字串 (英文,debug checkpoint 用)。"""
        finite = self.true_distance[np.isfinite(self.true_distance)]
        return (
            f"GroundTruth: depth[min={finite.min():.2f} max={finite.max():.2f}]m | "
            f"objects={np.unique(self.object_id).tolist()} | "
            f"HR px={int(self.is_hr.sum())} | mixed px={int(self.is_mixed_pixel.sum())} | "
            f"glare-affected px={int(self.is_glare_affected.sum())} | "
            f"2-layer px={int((self.n_layers == 2).sum())}"
        )


def build_ground_truth(scene: Scene, rc: RaycastResult, config) -> GroundTruth:
    """
    由 Scene 與 RaycastResult 產生 GroundTruth。

    參數:
        scene  : Scene
        rc     : RaycastResult (來自 geometry.raycast_scene)
        config : SYSTEM_CONFIG
    """
    ids = rc.material_id             # (H, W, R)
    t = rc.t_hit                     # (H, W, R)
    normals = rc.hit_normal          # (H, W, R, 3)
    H, W = config['H'], config['W']

    rho_spec, rho_diff, _rough = scene.reflectivity_lookup()
    rho_total = rho_spec + rho_diff  # (n_ids,)
    n_ids = rho_total.shape[0]

    # 每 pixel 各 object_id 的子光線數 / 距離和
    counts = np.stack([(ids == k).sum(axis=-1) for k in range(n_ids)], axis=-1)        # (H,W,n_ids)
    dist_sum = np.stack([np.where(ids == k, t, 0.0).sum(axis=-1) for k in range(n_ids)], axis=-1)
    present = counts > 0
    safe_counts = np.where(counts > 0, counts, 1)
    id_mean_dist = dist_sum / safe_counts                                              # 僅 present 處有效

    distinct = present.sum(axis=-1)                                                    # (H,W)
    is_mixed_pixel = distinct > 1
    n_layers = np.minimum(distinct, 2).astype(np.int32)

    majority_id = counts.argmax(axis=-1)                                               # (H,W) 占多數表面

    # foreground = 最近的 present id;background = 最遠的 present id
    fg_id = np.where(present, id_mean_dist, np.inf).argmin(axis=-1)
    bg_id = np.where(present, id_mean_dist, -np.inf).argmax(axis=-1)

    ii, jj = np.meshgrid(np.arange(H), np.arange(W), indexing='ij')
    fg_dist = id_mean_dist[ii, jj, fg_id]
    bg_dist = id_mean_dist[ii, jj, bg_id]

    true_distance = fg_dist                                                            # 最近不透明表面
    object_id = majority_id.astype(np.int32)
    true_reflectivity = rho_total[majority_id]
    is_hr = true_reflectivity > 0.7

    layer_distances = np.stack([fg_dist, bg_dist], axis=-1)                             # (H,W,2)
    layer_reflectivities = np.stack([rho_total[fg_id], rho_total[bg_id]], axis=-1)

    # 主表面法向 = 屬於 majority_id 的子光線法向平均
    maj_mask = (ids == majority_id[..., None])                                         # (H,W,R)
    n_sum = (normals * maj_mask[..., None]).sum(axis=2)                                 # (H,W,3)
    nlen = np.linalg.norm(n_sum, axis=-1, keepdims=True)
    surface_normal = n_sum / (nlen + 1e-12)

    # is_glare_affected:任何 HR 表面所在像素 + line-scan blooming 水平 halo
    hr_present = (present & (rho_total[None, None, :] > 0.7)).any(axis=-1)              # (H,W)
    hx = int(np.ceil(3 * config['psf_sigma_x_px']))
    hy = int(np.ceil(3 * config['psf_sigma_y_px']))
    struct = np.ones((2 * hy + 1, 2 * hx + 1), dtype=bool)
    is_glare_affected = binary_dilation(hr_present, structure=struct)

    return GroundTruth(
        true_distance=true_distance,
        surface_normal=surface_normal,
        object_id=object_id,
        true_reflectivity=true_reflectivity,
        is_hr=is_hr,
        is_mixed_pixel=is_mixed_pixel,
        n_layers=n_layers,
        layer_distances=layer_distances,
        layer_reflectivities=layer_reflectivities,
        is_glare_affected=is_glare_affected,
        ambient_kcps=float(config['ambient_kcps']),
        laser_pulses=int(config['laser_pulses']),
    )


if __name__ == "__main__":
    # ---- Debug checkpoint: build GT for an HR-edge scene and visualize ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, get_debug_dir
    from simulator.scene import Scene, Background, make_box
    from simulator.geometry import raycast_scene

    scene = Scene(name="debug_gt",
                  background=Background(z_m=SYSTEM_CONFIG['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    scene.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[0.5, 0.5, 0.5],
                       rho_specular=0.6, rho_diffuse=0.35, roughness=0.08, name="HR_cube"))

    rc = raycast_scene(scene, SYSTEM_CONFIG)
    gt = build_ground_truth(scene, rc, SYSTEM_CONFIG)
    print("[ground_truth.py checkpoint]")
    print(" ", gt.summary())

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("ground_truth")
        fig, axes = plt.subplots(2, 2, figsize=(11, 9))
        panels = [
            (gt.true_distance, "true_distance (m)", "viridis"),
            (gt.object_id, "object_id (0=bg)", "tab10"),
            (gt.is_mixed_pixel, "is_mixed_pixel (HR edges)", "gray"),
            (gt.is_glare_affected, "is_glare_affected (HR + halo)", "gray"),
        ]
        for ax, (data, title, cmap) in zip(axes.ravel(), panels):
            im = ax.imshow(data, cmap=cmap)
            ax.set_title(title)
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_ground_truth.png")
        plt.tight_layout()
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved GT maps -> {out}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
