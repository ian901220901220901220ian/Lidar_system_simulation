# -*- coding: utf-8 -*-
"""
debug_ours.py - Per-pixel diagnostic of OURS over-recovery (for algorithm debug).

The benchmark bar charts can't show WHERE/WHY OURS over-recovers; this does.
On one scene it renders a 4x3 panel of GT/B1/OURS depth, the error map, the three
glare conditions (cond_A/B/C) and the final glare_flag, plus the peak1_val vs
i_sat maps and a row profile through the HR object - so the I_sat threshold issue
is visible directly.

Run:
    python -m tools.debug_ours                 # default S2
    python -m tools.debug_ours s3_multi_object
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from config import get_figures_dir, bin_to_meter
from evaluation.runner import build_scene_data, run_algorithm


def _imshow(ax, data, title, cmap="viridis", vmin=None, vmax=None):
    im = ax.imshow(data, cmap=cmap, vmin=vmin, vmax=vmax)
    ax.set_title(title, fontsize=9)
    ax.set_xticks([]); ax.set_yticks([])
    plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)


def debug_scene(scene_name="s2_single_hr"):
    sd = build_scene_data(scene_name)
    gt = sd.ground_truth
    b1 = run_algorithm("b1", sd)
    ours = run_algorithm("ours", sd)
    ex = ours.extra

    vmax = 30.0
    err = np.abs(ours.depth_map - gt.true_distance)
    # over-recovery = pixels OURS flipped to background but whose REAL surface is the
    # HR object itself (is_hr) -> these are the wrongful flips we want to kill.
    over = ours.glare_flag & gt.is_hr

    fig, axes = plt.subplots(3, 4, figsize=(19, 12))

    _imshow(axes[0, 0], gt.true_distance, "GT depth (m)", vmin=0, vmax=vmax)
    _imshow(axes[0, 1], b1.depth_map, "B1 depth (m)", vmin=0, vmax=vmax)
    _imshow(axes[0, 2], ours.depth_map, "OURS depth (m)", vmin=0, vmax=vmax)
    _imshow(axes[0, 3], np.clip(err, 0, vmax), "|OURS - GT| (m)", cmap="inferno", vmin=0, vmax=vmax)

    _imshow(axes[1, 0], ex["cond_A"].astype(float), "cond_A : peak1 > i_sat (saturated)", cmap="gray")
    _imshow(axes[1, 1], ex["cond_B"].astype(float), "cond_B : peak2 > echo_thr (2nd echo)", cmap="gray")
    _imshow(axes[1, 2], ex["cond_C"].astype(float), "cond_C : neighbor same object", cmap="gray")
    # glare_flag with over-recovery (flips onto the real HR object) marked red
    axes[1, 3].imshow(ours.glare_flag.astype(float), cmap="gray")
    ys, xs = np.where(over)
    axes[1, 3].scatter(xs, ys, s=2, color="red")
    axes[1, 3].set_title(f"glare_flag (red = OVER-recovery onto HR, n={int(over.sum())})", fontsize=9)
    axes[1, 3].set_xticks([]); axes[1, 3].set_yticks([])

    p1 = ex["peak1_val"]; isat = ex["i_sat"]
    _imshow(axes[2, 0], np.log1p(p1), "peak1_val (log)", cmap="magma")
    _imshow(axes[2, 1], np.log1p(isat), "i_sat threshold (log)", cmap="magma")
    # energy_ratio = peak2/peak1: THE discriminator. Box edge ~0.12 (don't flip),
    # halo ~0.30 (flip). Clean gap -> an energy_ratio threshold on cond_B fixes
    # the over-recovery (CLAUDE.md 5.3 Phase-2 hook). Show only where a 2nd peak exists.
    er = np.where(ex["cond_B"], ex["energy_ratio"], np.nan)
    _imshow(axes[2, 2], er, "energy_ratio peak2/peak1  (box-edge ~0.12 vs halo ~0.30)",
            cmap="coolwarm", vmin=0.0, vmax=0.5)

    # --- row profile through the HR object: peak1_val vs i_sat ---
    hr_rows = np.where(gt.is_hr.any(axis=1))[0]
    row = int(hr_rows[len(hr_rows) // 2]) if hr_rows.size else gt.is_hr.shape[0] // 2
    axp = axes[2, 3]
    cols = np.arange(p1.shape[1])
    axp.plot(cols, p1[row], label="peak1_val", color="tab:blue")
    axp.plot(cols, isat[row], label="i_sat", color="tab:red", ls="--")
    axp.set_yscale("log")
    # shade HR-object columns and mark glare flips on this row
    hr_cols = np.where(gt.is_hr[row])[0]
    if hr_cols.size:
        axp.axvspan(hr_cols.min(), hr_cols.max(), color="orange", alpha=0.15, label="HR object")
    flip_cols = np.where(ours.glare_flag[row])[0]
    for c in flip_cols:
        axp.axvline(c, color="green", alpha=0.35, lw=0.8)
    axp.set_title(f"row {row}: peak1_val vs i_sat  (green = glare flip)", fontsize=9)
    axp.set_xlabel("column"); axp.legend(fontsize=7)
    axp.grid(alpha=0.3)

    fig.suptitle(f"OURS over-recovery debug - {scene_name}  "
                 f"(over-recovery onto HR object = {int(over.sum())} px)", fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.97])

    out = os.path.join(get_figures_dir(), f"debug_ours_{scene_name}.png")
    fig.savefig(out, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")
    print(f"  over-recovery onto HR object: {int(over.sum())} px "
          f"(of {int(gt.is_hr.sum())} HR px)")
    return out


if __name__ == "__main__":
    scene = sys.argv[1] if len(sys.argv) > 1 else "s2_single_hr"
    debug_scene(scene)
