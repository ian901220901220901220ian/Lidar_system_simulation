# -*- coding: utf-8 -*-
"""
ground_truth.py - GroundTruth dataclass + scene-to-GT logic (CLAUDE.md 6.4).

Builds per-pixel ground truth from Scene + RaycastResult for evaluation metrics.
GT comes from the geometric truth (raycasting); it is independent of sensor noise.

Mixed-pixel structure: each pixel has rays_per_pixel sub-rays; if they hit >=2
distinct objects it is a mixed pixel (edge), recording foreground/background layers
(n_layers capped at 2, 6.4).

is_glare_affected: region influenced by an HR object's line-scan blooming PSF (HR
pixels + horizontal halo). These pixels, even if not geometrically mixed, can be
corrupted by glare ghosts -> the focus of OURS / background-recall evaluation.
"""

from dataclasses import dataclass
import numpy as np
from scipy.ndimage import binary_dilation

from .geometry import RaycastResult
from .scene import Scene


@dataclass
class GroundTruth:
    # --- geometric GT ---
    true_distance: np.ndarray        # (H, W) true distance (m), nearest surface (foreground)
    surface_normal: np.ndarray       # (H, W, 3) main-surface outward normal
    object_id: np.ndarray            # (H, W) int, 0=background, id of the main (majority) surface

    # --- material GT ---
    true_reflectivity: np.ndarray    # (H, W) main-surface rho (= spec + diff)
    is_hr: np.ndarray                # (H, W) bool, rho > 0.7

    # --- mixed-pixel structure ---
    is_mixed_pixel: np.ndarray       # (H, W) bool, sub-rays hit >=2 objects
    n_layers: np.ndarray             # (H, W) int, 1 or 2
    layer_distances: np.ndarray      # (H, W, 2) [foreground, background] (m)
    layer_reflectivities: np.ndarray # (H, W, 2) [fg_rho, bg_rho]

    # --- evaluation-only ---
    is_glare_affected: np.ndarray    # (H, W) bool, HR PSF region (HR + horizontal halo)
    is_veil_affected: np.ndarray     # (H, W) bool, veiling ring just OUTSIDE the blooming halo
                                     # (background pixels carrying a range-anomalous veil ghost).
                                     # Mirrors the forward-model veil band; the focus of B3's
                                     # veiling-removal metric (where B3 beats top-2 OURS).

    # --- environment params ---
    ambient_kcps: float
    laser_pulses: int

    def summary(self) -> str:
        """Return a GT summary string (for debug checkpoints)."""
        finite = self.true_distance[np.isfinite(self.true_distance)]
        return (
            f"GroundTruth: depth[min={finite.min():.2f} max={finite.max():.2f}]m | "
            f"objects={np.unique(self.object_id).tolist()} | "
            f"HR px={int(self.is_hr.sum())} | mixed px={int(self.is_mixed_pixel.sum())} | "
            f"glare-affected px={int(self.is_glare_affected.sum())} | "
            f"veil-affected px={int(self.is_veil_affected.sum())} | "
            f"2-layer px={int((self.n_layers == 2).sum())}"
        )


def hr_pixel_mask(scene: Scene, rc: RaycastResult, thr: float = 0.7) -> np.ndarray:
    """(H, W) bool: pixels whose surface includes a high-reflectivity (rho > thr) object.

    Shared single source of truth for "is this an HR pixel": used by GT
    (is_glare_affected / is_veil_affected) AND by the forward model (spad_model) to gate
    blooming/veiling to HR objects ONLY (a bright but normal-reflectivity near object must
    NOT bloom). Keeps GT masks and the rendered halos consistent."""
    rho_spec, rho_diff, _rough = scene.reflectivity_lookup()
    rho_total = rho_spec + rho_diff                    # (n_ids,)
    ids = rc.material_id                               # (H, W, R)
    n_ids = rho_total.shape[0]
    counts = np.stack([(ids == k).sum(axis=-1) for k in range(n_ids)], axis=-1)  # (H,W,n_ids)
    present = counts > 0
    return (present & (rho_total[None, None, :] > thr)).any(axis=-1)


def build_ground_truth(scene: Scene, rc: RaycastResult, config) -> GroundTruth:
    """
    Build GroundTruth from a Scene and a RaycastResult.

    Args:
        scene  : Scene
        rc     : RaycastResult (from geometry.raycast_scene)
        config : SYSTEM_CONFIG
    """
    ids = rc.material_id             # (H, W, R)
    t = rc.t_hit                     # (H, W, R)
    normals = rc.hit_normal          # (H, W, R, 3)
    H, W = config['H'], config['W']

    rho_spec, rho_diff, _rough = scene.reflectivity_lookup()
    rho_total = rho_spec + rho_diff  # (n_ids,)
    n_ids = rho_total.shape[0]

    # per-pixel sub-ray count / distance sum for each object_id
    counts = np.stack([(ids == k).sum(axis=-1) for k in range(n_ids)], axis=-1)        # (H,W,n_ids)
    dist_sum = np.stack([np.where(ids == k, t, 0.0).sum(axis=-1) for k in range(n_ids)], axis=-1)
    present = counts > 0
    safe_counts = np.where(counts > 0, counts, 1)
    id_mean_dist = dist_sum / safe_counts                                              # valid only where present

    distinct = present.sum(axis=-1)                                                    # (H,W)
    is_mixed_pixel = distinct > 1
    n_layers = np.minimum(distinct, 2).astype(np.int32)

    majority_id = counts.argmax(axis=-1)                                               # (H,W) majority surface

    # foreground = nearest present id; background = farthest present id
    fg_id = np.where(present, id_mean_dist, np.inf).argmin(axis=-1)
    bg_id = np.where(present, id_mean_dist, -np.inf).argmax(axis=-1)

    ii, jj = np.meshgrid(np.arange(H), np.arange(W), indexing='ij')
    fg_dist = id_mean_dist[ii, jj, fg_id]
    bg_dist = id_mean_dist[ii, jj, bg_id]

    true_distance = fg_dist                                                            # nearest opaque surface
    object_id = majority_id.astype(np.int32)
    true_reflectivity = rho_total[majority_id]
    is_hr = true_reflectivity > 0.7

    layer_distances = np.stack([fg_dist, bg_dist], axis=-1)                             # (H,W,2)
    layer_reflectivities = np.stack([rho_total[fg_id], rho_total[bg_id]], axis=-1)

    # main-surface normal = mean of sub-ray normals belonging to majority_id
    maj_mask = (ids == majority_id[..., None])                                         # (H,W,R)
    n_sum = (normals * maj_mask[..., None]).sum(axis=2)                                 # (H,W,3)
    nlen = np.linalg.norm(n_sum, axis=-1, keepdims=True)
    surface_normal = n_sum / (nlen + 1e-12)

    # is_glare_affected: any pixel containing an HR surface + line-scan blooming horizontal halo
    hr_present = hr_pixel_mask(scene, rc)                                              # (H,W) shared HR gate
    hx = int(np.ceil(3 * config['psf_sigma_x_px']))
    hy = int(np.ceil(3 * config['psf_sigma_y_px']))
    struct = np.ones((2 * hy + 1, 2 * hx + 1), dtype=bool)
    is_glare_affected = binary_dilation(hr_present, structure=struct)

    # is_veil_affected: the veiling ring at lateral offset [guard, guard+band) OUTSIDE the
    # HR/bright boundary - mirrors the forward-model veil band (spad_model), x-only dilation
    # (line-scan rows independent). The inner `guard` px (= HR + blooming halo) are excluded.
    veil_guard = int(config.get('veil_inner_guard_px', 0))
    veil_band = int(config.get('veil_band_px', 0))
    if veil_band > 0:
        hstruct = np.array([[0, 0, 0], [1, 1, 1], [0, 0, 0]], dtype=bool)
        v_inner = binary_dilation(hr_present, hstruct, iterations=veil_guard)
        v_outer = binary_dilation(hr_present, hstruct, iterations=veil_guard + veil_band)
        is_veil_affected = v_outer & ~v_inner
    else:
        is_veil_affected = np.zeros_like(hr_present)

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
        is_veil_affected=is_veil_affected,
        ambient_kcps=float(config['ambient_kcps']),
        laser_pulses=int(config['laser_pulses']),
    )


if __name__ == "__main__":
    # ---- Debug checkpoint: build GT for an HR-edge scene and visualize ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, get_debug_dir
    from simulator.geometry import raycast_scene
    from simulator.scenes import s2_single_hr

    scene = s2_single_hr(SYSTEM_CONFIG)   # FOV-scaled HR box + background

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
            (gt.is_glare_affected.astype(int) + 2 * gt.is_veil_affected.astype(int),
             "glare halo (1) + veil ring (2)", "viridis"),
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
