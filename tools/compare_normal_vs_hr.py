"""Standalone figure: a NORMAL object vs an HR object that are IDENTICAL in size
and depth -> the glare difference is purely the material.

Two boxes at z = 5 m, same footprint; left = normal (rho 0.40), right = HR retro
sign. Forward model once, then B1 strongest. Panels: GT depth | measured depth
(B1) | photon-count.  The HR box pile-ups (reads too near) and blooms a halo onto
the far wall; the normal box images cleanly.

Run:  python -m tools.compare_normal_vs_hr
Out:  results/figures/normal_vs_hr_compare.png
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.scene import Scene, make_box
from simulator.scenes import _background, _size_for_px, _fov_half_width_m, MEDIUM, HR_SIGN
from simulator.histogram import Simulator
from evaluation.runner import SceneData, run_algorithm

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "results", "figures", "normal_vs_hr_compare.png")


def build_scene(config, z=5.0, px=26):
    sc = Scene(name="normal_vs_hr", background=_background(config))
    w = _size_for_px(config, px, z)
    half = _fov_half_width_m(config, z)
    sc.add(make_box(1, center=[-0.5 * half, 0.0, z], size_xyz=[w, w, 0.5],
                    name="normal", **MEDIUM))      # rho 0.40, non-retro
    sc.add(make_box(2, center=[+0.5 * half, 0.0, z], size_xyz=[w, w, 0.5],
                    name="HR", **HR_SIGN))          # retro sign -> glare
    return sc


def main():
    cfg = SYSTEM_CONFIG
    scene = build_scene(cfg)
    sim = Simulator(cfg, OPTICS_CONFIG)
    rng = np.random.RandomState(cfg["random_seed"])
    res = sim.run(scene, rng=rng, with_ground_truth=True, return_clean=False)
    hist, gt = res.histogram, res.ground_truth
    sd = SceneData(name="normal_vs_hr", histogram=hist, ground_truth=gt, config=cfg)

    b1 = run_algorithm("b1", sd)
    meas = np.where(b1.valid_mask, b1.depth_map, np.nan)
    err = np.abs(meas - gt.true_distance)
    counts = hist.max(axis=-1).astype(float)            # peak photon count per pixel (post-SPAD)
    intensity = res.received.sum(axis=-1)               # photons/pulse, pre-SPAD (TRUE optical intensity)

    # HR-vs-normal ratio on each, measured over each box's pixels (object_id 1=normal, 2=HR)
    oid = gt.object_id
    def ratio(arr):
        n = np.median(arr[oid == 1]); h = np.median(arr[oid == 2])
        return h / max(n, 1e-9), n, h
    r_int, in_n, in_h = ratio(intensity)
    r_cnt, cn_n, cn_h = ratio(counts)
    vmax = cfg.get("max_range_m", 30.0)

    fig, axes = plt.subplots(2, 3, figsize=(15.5, 9.2))
    a = axes.ravel()
    im0 = a[0].imshow(gt.true_distance, cmap="viridis", vmin=0, vmax=vmax)
    a[0].set_title("Ground truth depth\n(both boxes: same size & depth)", fontsize=12.5)
    fig.colorbar(im0, ax=a[0], shrink=0.80, label="Depth (m)")

    im1 = a[1].imshow(meas, cmap="viridis", vmin=0, vmax=vmax)
    a[1].set_title("Measured depth (B1 strongest)", fontsize=12.5)
    fig.colorbar(im1, ax=a[1], shrink=0.80, label="Depth (m)")

    im2 = a[2].imshow(err, cmap="hot", vmin=0, vmax=vmax)
    a[2].set_title("Depth error |measured - GT|\nHR ghost halo lights up; normal stays dark", fontsize=12.5)
    fig.colorbar(im2, ax=a[2], shrink=0.80, label="Error (m)")

    im3 = a[3].imshow(intensity, cmap="inferno")
    a[3].set_title(f"TRUE optical intensity (pre-SPAD)\nHR returns ~{r_int:.0f}x normal", fontsize=12.5)
    fig.colorbar(im3, ax=a[3], shrink=0.80, label="Photons / pulse")

    im4 = a[4].imshow(counts, cmap="inferno")
    a[4].set_title(f"Measured photon count (post-SPAD)\nonly ~{r_cnt:.1f}x — SPAD saturates", fontsize=12.5)
    fig.colorbar(im4, ax=a[4], shrink=0.80, label="Counts")

    a[5].axis("off")
    a[5].text(0.5, 0.62,
              f"Same size, same depth.\n\nTrue return:  HR / normal  =  {r_int:.0f}x\n"
              f"     (normal {in_n:.0f}  ->  HR {in_h:.0f} photons/pulse)\n\n"
              f"After SPAD:  HR / normal  =  {r_cnt:.1f}x\n"
              f"     (Geiger + dead-time clip the count)\n\n"
              f"=> glare is the material, and the\nsensor hides how extreme it really is.",
              transform=a[5].transAxes, ha="center", va="center", fontsize=13,
              fontweight="bold", color="#1F3864")

    for ax in a[:5]:
        ax.set_xticks([]); ax.set_yticks([])
        ax.text(0.27, -0.05, "NORMAL", transform=ax.transAxes, ha="center",
                fontsize=11.5, fontweight="bold", color="#1565C0")
        ax.text(0.73, -0.05, "HR", transform=ax.transAxes, ha="center",
                fontsize=11.5, fontweight="bold", color="#C0392B")

    fig.suptitle("Normal vs HR object — identical size and depth, glare is purely the material",
                 fontsize=15, fontweight="bold")
    fig.tight_layout(rect=[0, 0.01, 1, 0.96])
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=170, bbox_inches="tight")
    plt.close(fig)
    print("WROTE", OUT)


if __name__ == "__main__":
    main()
