# -*- coding: utf-8 -*-
"""
twin_vs_real_hr_panel.py - What the calibration actually bought, on the retro target.

The question this answers is NOT "does the twin match the geometric ground truth" -- the
hardware itself does not, because blooming is real. It is "does the twin bloom the way the
hardware blooms". So the headline number is IoU(twin, hardware): of the pixels the glare
claims on the bench, how many does the twin claim too.

The retroreflective target is the honest test: it took no part in the PSF fit (black and
white did), so its agreement is a prediction, not a residual.

Top row     - the four depth maps on one scale: true geometry, bench capture, twin v1
              (pre-calibration), twin v2 (calibrated). Red dashed box = true footprint.
Bottom row  - the same three read-outs turned into claimed-object masks, and where the
              twin agrees / over-claims / under-claims against the hardware.

Run:  python -m tools.twin_vs_real_hr_panel
Out:  results/debug/real_calibration/twin_vs_real_HR.png
"""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch, Rectangle

from tools.bloom_metrics import object_mask
from tools.load_real_depth_image import load_depth_image
from tools.real_bench import BG_BIN, BG_DIST_M, BIN_M, OBJ_BIN, pre_calibration, render_depth_bins
from tools.show_real_bloom import scene_geometry
from tools.twin_fidelity_miou import bloom_band, gt_object_mask, iou

MATERIAL = "HR"
CAPTURE = Path("hardware_calibration") / "HR_with_bk.png"
OUT = os.path.join("results", "debug", "real_calibration", "twin_vs_real_HR.png")

VMIN, VMAX = 6, 14                       # bins; the scene lives between 8 and 12.1
AGREE = ListedColormap(["#f4f4f4",       # 0 neither
                        "#2e6db4",       # 1 both      (agreement)
                        "#d55e00",       # 2 twin only (over-claim)
                        "#009e73"])      # 3 bench only(under-claim)


def _depth_panel(ax, bins, valid, fp, title, sub=None):
    img = np.where(valid, bins.astype(float), np.nan)
    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad("#d9d9d9")
    im = ax.imshow(img, cmap=cmap, vmin=VMIN, vmax=VMAX, interpolation="nearest")
    ax.add_patch(Rectangle((fp.col0 - 0.5, fp.row0 - 0.5), fp.width, fp.height,
                           fill=False, edgecolor="#d62728", linewidth=1.8, linestyle=(0, (4, 2))))
    ax.set_title(title, fontsize=12, pad=6)
    if sub:
        ax.set_xlabel(sub, fontsize=10.5, labelpad=4)
    ax.set_xticks([]); ax.set_yticks([])
    return im


def _mask_panel(ax, code, title, sub=None, band=None):
    img = np.where(np.isnan(code), np.nan, code)
    cmap = AGREE.copy()
    cmap.set_bad("#d9d9d9")
    ax.imshow(img, cmap=cmap, vmin=-0.5, vmax=3.5, interpolation="nearest")
    if band is not None:
        r, c = np.where(band)
        ax.add_patch(Rectangle((c.min() - 0.5, r.min() - 0.5),
                               np.ptp(c) + 1, np.ptp(r) + 1, fill=False,
                               edgecolor="#333333", linewidth=1.4, linestyle=(0, (5, 3))))
    ax.set_title(title, fontsize=12, pad=6)
    if sub:
        ax.set_xlabel(sub, fontsize=10.5, labelpad=4)
    ax.set_xticks([]); ax.set_yticks([])


def build():
    plt.rcParams.update({"font.family": "sans-serif",
                         "font.sans-serif": ["DejaVu Sans", "Arial"]})
    _, fp = scene_geometry()

    real = load_depth_image(CAPTURE)
    real_bins, valid = real["bins"], real["valid"]

    with pre_calibration() as (cfg_v1, opt_v1):
        v1_bins, _, _ = render_depth_bins(MATERIAL, cfg_v1, opt_v1)
    v2_bins, _, _ = render_depth_bins(MATERIAL)

    # Ideal read-out from geometry alone: object at its true range, screen behind it.
    gt_mask = gt_object_mask(fp, real_bins.shape)
    gt_bins = np.where(gt_mask, OBJ_BIN, BG_DIST_M / BIN_M)

    masks = {
        "bench": object_mask(real_bins, valid, OBJ_BIN, BG_BIN),
        "v1": object_mask(v1_bins, valid, OBJ_BIN, BG_BIN),
        "v2": object_mask(v2_bins, valid, OBJ_BIN, BG_BIN),
    }
    band = bloom_band(fp, real_bins.shape)
    ious = {k: iou(masks[k], masks["bench"], valid) for k in ("v1", "v2")}
    ious_band = {k: iou(masks[k], masks["bench"], valid & band) for k in ("v1", "v2")}
    claimed_band = {k: int((masks[k] & valid & band).sum()) for k in ("bench", "v1", "v2")}

    def agreement(twin):
        code = np.zeros(twin.shape, dtype=float)
        code[twin & masks["bench"]] = 1
        code[twin & ~masks["bench"]] = 2
        code[~twin & masks["bench"]] = 3
        code[~valid] = np.nan
        return code

    fig, axes = plt.subplots(2, 4, figsize=(15.2, 8.0), facecolor="white")

    # --- top row: depth read-outs ---
    _depth_panel(axes[0, 0], gt_bins, np.ones_like(valid), fp,
                 "Ground truth (geometry)", "target 5.1 x 10.9 cm @ 2.889 m")
    _depth_panel(axes[0, 1], real_bins, valid, fp,
                 "Bench capture (32 x 32)", "what the hardware reports")
    _depth_panel(axes[0, 2], v1_bins, valid, fp,
                 "Digital twin v1", "pre-calibration")
    im = _depth_panel(axes[0, 3], v2_bins, valid, fp,
                      "Digital twin v2", "bench-calibrated")

    cax = fig.add_axes([0.925, 0.545, 0.011, 0.33])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label("depth (TDC bins)", fontsize=10.5)
    cb.ax.tick_params(labelsize=9.5)

    # --- bottom row: what the glare claims, and whether the twin claims the same ---
    ax = axes[1, 0]
    ax.axis("off")
    ax.text(0.0, 0.97,
            "Fidelity target\n",
            fontsize=12.5, fontweight="bold", va="top", transform=ax.transAxes)
    ax.text(0.0, 0.86,
            "Not " + "“match the ground truth”: the bench\n"
            "cannot, because the blooming is real. The twin\n"
            "has to claim the pixels the bench claims.\n\n"
            f"IoU(twin, bench)\n"
            f"   whole frame      v1 {ious['v1']:.3f}   v2 {ious['v2']:.3f}\n"
            f"   bloom band       v1 {ious_band['v1']:.3f}   v2 {ious_band['v2']:.3f}\n\n"
            f"halo pixels in the band\n"
            f"   bench {claimed_band['bench']}   v1 {claimed_band['v1']}   "
            f"v2 {claimed_band['v2']}\n\n"
            "Dashed = the band: the geometric ring where a\n"
            "halo can land. Outside it the untouched back-\n"
            "ground compresses every difference.\n\n"
            "The retro target was HELD OUT of the PSF fit,\n"
            "so this is a prediction, not a residual.",
            fontsize=10, va="top", linespacing=1.45, transform=ax.transAxes)

    _mask_panel(axes[1, 1], np.where(valid, masks["bench"].astype(float), np.nan),
                "Claimed by the glare (bench)",
                f"{int((masks['bench'] & valid).sum())} px vs "
                f"{int((gt_mask & valid).sum())} px of true target", band=band)
    _mask_panel(axes[1, 2], agreement(masks["v1"]),
                f"Twin v1 vs bench   IoU = {ious['v1']:.3f}",
                f"halo too narrow · band IoU {ious_band['v1']:.3f}", band=band)
    _mask_panel(axes[1, 3], agreement(masks["v2"]),
                f"Twin v2 vs bench   IoU = {ious['v2']:.3f}",
                f"halo reproduced · band IoU {ious_band['v2']:.3f}", band=band)

    handles = [Patch(facecolor="#2e6db4", label="both (agreement)"),
               Patch(facecolor="#d55e00", label="twin only (over-claim)"),
               Patch(facecolor="#009e73", label="bench only (missed)"),
               Patch(facecolor="#f4f4f4", edgecolor="#999999", label="neither"),
               Patch(facecolor="#d9d9d9", label="dead columns (excluded)")]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False,
               fontsize=10.5, bbox_to_anchor=(0.58, 0.008))

    fig.suptitle("Retroreflective target: does the digital twin bloom the way the hardware blooms?",
                 fontsize=15, fontweight="bold", y=0.975)
    fig.subplots_adjust(left=0.02, right=0.91, top=0.90, bottom=0.095, wspace=0.12, hspace=0.26)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=250, facecolor="white")
    fig.savefig(OUT[:-4] + ".pdf", facecolor="white")  # vector copy for the thesis
    plt.close(fig)

    print(f"IoU(twin v1, bench) = {ious['v1']:.3f}")
    print(f"IoU(twin v2, bench) = {ious['v2']:.3f}")
    print(f"claimed px  bench {int((masks['bench'] & valid).sum())}  "
          f"v1 {int((masks['v1'] & valid).sum())}  v2 {int((masks['v2'] & valid).sum())}  "
          f"true target {int((gt_mask & valid).sum())}")
    print("wrote", OUT)


if __name__ == "__main__":
    build()
