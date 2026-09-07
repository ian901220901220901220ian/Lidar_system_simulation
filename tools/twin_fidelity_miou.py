# -*- coding: utf-8 -*-
"""
twin_fidelity_miou.py - Quantify the bench calibration with a segmentation metric.

The halo widths in CALIBRATION_LOG say how far the glare spreads along one axis. This
adds the metric the advisor asked for: run the SAME ground truth through the SAME
readout on both systems and compare mIoU.

Three quantities, per material:

  mIoU vs GT          two classes (object / background) against the target's true
                      geometric footprint, for the hardware capture and for the twin.
                      Note this is NOT to be maximised: blooming makes the HARDWARE
                      score poorly, so a faithful twin must score EQUALLY poorly.
                      The fidelity figure of merit is the gap |sim - real|.

  IoU(sim, real)      direct agreement of the two object masks -- does the twin claim
                      the same pixels the hardware claims.

  depth agreement     |sim_bin - real_bin| over valid pixels, raw and after removing the
                      known global read-out offset (the simulated centre of mass lands
                      ~1 bin nearer than the bench TDC on the same screen).

Reported for the pre-calibration model (digital-twin-v1) and the calibrated one (v2), so
the calibration gain is a number rather than a claim.

Held out: the retro target took no part in the PSF fit (black + white did), so its row is
a prediction test, not a fit residual. Its right-hand halo runs into the capture's dead
columns, which makes that side a lower bound.

Run:  python -m tools.twin_fidelity_miou
Out:  results/twin_fidelity_miou.csv
      results/debug/real_calibration/twin_fidelity_miou.png
"""

from __future__ import annotations

import csv
import io
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from tools.bloom_metrics import object_mask
from tools.load_real_depth_image import load_depth_image
from tools.real_bench import BG_BIN, OBJ_BIN, pre_calibration, render_depth_bins
from tools.show_real_bloom import MATERIALS, scene_geometry

LABELS = {"black": "matte black", "white": "white", "HR": "retroreflective"}
CAPTURES = Path("hardware_calibration")
CSV_OUT = os.path.join("results", "twin_fidelity_miou.csv")
FIG_OUT = os.path.join("results", "debug", "real_calibration", "twin_fidelity_miou.png")


# --------------------------------------------------------------------------- #
# masks and metrics
# --------------------------------------------------------------------------- #
def gt_object_mask(fp, shape=(32, 32)) -> np.ndarray:
    """The target's true footprint rasterised onto the grid.

    A pixel belongs to the object when the footprint covers at least half of it, so the
    mask is the geometry alone -- no depth reading, no threshold, identical for both
    systems. This is the "same ground truth" the comparison rests on.
    """
    n_rows, n_cols = shape
    cols = np.arange(n_cols)
    rows = np.arange(n_rows)
    # overlap of each pixel's [x-0.5, x+0.5] extent with the footprint interval
    cov_c = np.clip(np.minimum(cols + 0.5, fp.col1) - np.maximum(cols - 0.5, fp.col0), 0, 1)
    cov_r = np.clip(np.minimum(rows + 0.5, fp.row1) - np.maximum(rows - 0.5, fp.row0), 0, 1)
    return (cov_r[:, None] >= 0.5) & (cov_c[None, :] >= 0.5)


def bloom_band(fp, shape=(32, 32), pad_x=12, pad_y=8) -> np.ndarray:
    """The ring around the target where a halo can land.

    Purely geometric: the true footprint grown by a fixed margin, minus the footprint
    itself. It is derived from the target's known size and position only -- neither
    system's output touches it -- so restricting the comparison to it cannot favour the
    twin or the bench. The margin comfortably contains both (the widest halo measured is
    ~9 px per side horizontally, ~7 rows below).

    Inside this band the ground truth is background everywhere, which is why a
    "mIoU against ground truth" is meaningless here: the object class does not exist in
    the truth. The reference that does mean something is the hardware itself.
    """
    n_rows, n_cols = shape
    cols, rows = np.arange(n_cols), np.arange(n_rows)
    outer_c = (cols >= fp.col0 - pad_x - 0.5) & (cols <= fp.col1 + pad_x - 0.5)
    outer_r = (rows >= fp.row0 - pad_y - 0.5) & (rows <= fp.row1 + pad_y - 0.5)
    outer = outer_r[:, None] & outer_c[None, :]
    return outer & ~gt_object_mask(fp, shape)


def miou(pred: np.ndarray, truth: np.ndarray, valid: np.ndarray) -> dict:
    """Mean IoU over the two classes, plus each class on its own."""
    out = {}
    for name, p, t in (("object", pred & valid, truth & valid),
                       ("background", ~pred & valid, ~truth & valid)):
        union = (p | t).sum()
        out[name] = float((p & t).sum() / union) if union else float("nan")
    out["miou"] = float(np.mean([out["object"], out["background"]]))
    return out


def iou(a: np.ndarray, b: np.ndarray, valid: np.ndarray) -> float:
    a, b = a & valid, b & valid
    union = (a | b).sum()
    return float((a & b).sum() / union) if union else float("nan")


# --------------------------------------------------------------------------- #
# data
# --------------------------------------------------------------------------- #
def collect() -> list:
    _, fp = scene_geometry()
    gt = gt_object_mask(fp)
    band = bloom_band(fp)

    rows = []
    for mat, stem in MATERIALS:
        real = load_depth_image(CAPTURES / f"{stem}.png")
        real_bins, valid = real["bins"], real["valid"]     # dead columns are already false

        sims = {}
        with pre_calibration() as (cfg_v1, opt_v1):
            b1, _, _ = render_depth_bins(mat, cfg_v1, opt_v1)
            sims["v1 (pre-calibration)"] = b1
        b2, _, _ = render_depth_bins(mat)
        sims["v2 (calibrated)"] = b2

        # One ruler for every frame: claimed-by-object = pulled at least halfway from
        # that frame's OWN background level toward the object range.
        real_mask = object_mask(real_bins, valid, OBJ_BIN, BG_BIN)
        real_m = miou(real_mask, gt, valid)

        for tag, bins in sims.items():
            sim_mask = object_mask(bins, valid, OBJ_BIN, BG_BIN)
            sim_m = miou(sim_mask, gt, valid)

            # Reference = the hardware, not the geometric truth. This is the pair of
            # numbers the calibration is actually judged on.
            frame_vs_real = miou(sim_mask, real_mask, valid)
            band_vs_real = miou(sim_mask, real_mask, valid & band)

            d = (bins.astype(int) - real_bins.astype(int))[valid]
            offset = float(np.median(d))
            rows.append({
                "material": mat,
                "model": tag,
                # --- vs the hardware, whole frame ---
                "miou_sim_vs_real": frame_vs_real["miou"],
                "iou_sim_vs_real": frame_vs_real["object"],
                # --- vs the hardware, bloom band only (the region that matters) ---
                "miou_band_sim_vs_real": band_vs_real["miou"],
                "iou_band_sim_vs_real": band_vs_real["object"],
                "band_px": int((valid & band).sum()),
                "band_claimed_real": int((real_mask & valid & band).sum()),
                "band_claimed_sim": int((sim_mask & valid & band).sum()),
                # --- vs the geometric ground truth (context, not the target) ---
                "miou_real_vs_gt": real_m["miou"],
                "miou_sim_vs_gt": sim_m["miou"],
                "miou_gap": abs(sim_m["miou"] - real_m["miou"]),
                "px_claimed_real": int((real_mask & valid).sum()),
                "px_claimed_sim": int((sim_mask & valid).sum()),
                # --- depth agreement ---
                "depth_bin_offset": offset,
                "depth_mae_bins": float(np.mean(np.abs(d))),
                "depth_mae_bins_deoffset": float(np.mean(np.abs(d - offset))),
                "held_out": mat == "HR",
            })
    return rows


# --------------------------------------------------------------------------- #
# figure
# --------------------------------------------------------------------------- #
def plot(rows, out=FIG_OUT):
    plt.rcParams.update({"font.family": "serif", "font.serif": ["DejaVu Serif"]})
    mats = [m for m, _ in MATERIALS]
    models = ["v1 (pre-calibration)", "v2 (calibrated)"]
    get = {(r["material"], r["model"]): r for r in rows}

    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.8), facecolor="white")
    x = np.arange(len(mats))
    w = 0.3

    def grouped(ax, key, title, ylabel, ylim=(0, 1.05)):
        for i, tag in enumerate(models):
            vals = [get[(m, tag)][key] for m in mats]
            bars = ax.bar(x + (i - 0.5) * w, vals, w,
                          label=f"Twin {tag.split(' ')[0]}",
                          color="#c0c0c0" if i == 0 else "#2e6db4",
                          edgecolor="#1f3864", linewidth=0.8)
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, v + 0.015, f"{v:.2f}",
                        ha="center", va="bottom", fontsize=9)
        ax.set_title(title, fontsize=11.5)
        ax.set_ylabel(ylabel)
        if ylim:
            ax.set_ylim(*ylim)

    grouped(axes[0], "miou_band_sim_vs_real",
            "Bloom-affected region only\nmIoU(twin, hardware)", "mIoU")
    grouped(axes[1], "iou_band_sim_vs_real",
            "Bloom-affected region only\nIoU of the halo itself", "IoU")
    grouped(axes[2], "miou_sim_vs_real",
            "Whole frame\nmIoU(twin, hardware)", "mIoU")

    for ax in axes:
        ax.set_xticks(x)
        ax.set_xticklabels([LABELS[m] + ("\n(held out)" if m == "HR" else "")
                            for m in mats], fontsize=9.5)
        ax.grid(axis="y", linestyle="--", linewidth=0.5, color="#cccccc")
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.legend(fontsize=9, frameon=False, loc="lower right")

    fig.suptitle("Digital-twin fidelity against the bench capture — reference is the "
                 "HARDWARE, not the geometric truth",
                 fontsize=13.5, fontweight="bold")
    fig.text(0.5, 0.012,
             "Left / centre: restricted to the geometric ring around the target where a "
             "halo can land (footprint grown 12 px across, 8 px down, footprint removed). "
             "Right: the whole frame, where\nthe untouched background dominates and "
             "compresses every difference. The retroreflective target took no part in the "
             "PSF fit, so its bars are a prediction.",
             ha="center", va="bottom", fontsize=9, color="#333333", linespacing=1.5)
    fig.tight_layout(rect=(0, 0.075, 1, 0.92))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=200, facecolor="white")
    fig.savefig(str(out)[:-4] + ".pdf", facecolor="white")  # vector copy for the thesis
    plt.close(fig)
    return out


def main():
    rows = collect()

    os.makedirs("results", exist_ok=True)
    with io.open(CSV_OUT, "w", encoding="utf-8", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)

    hdr = (f"{'material':>10} {'model':>20} | {'mIoU_band':>9} {'IoU_band':>8} | "
           f"{'mIoU_frame':>10} {'IoU_frame':>9} | {'MAE_bins':>8}")
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['material']:>10} {r['model']:>20} | "
              f"{r['miou_band_sim_vs_real']:9.3f} {r['iou_band_sim_vs_real']:8.3f} | "
              f"{r['miou_sim_vs_real']:10.3f} {r['iou_sim_vs_real']:9.3f} | "
              f"{r['depth_mae_bins']:8.2f}")

    for tag in ["v1 (pre-calibration)", "v2 (calibrated)"]:
        sel = [r for r in rows if r["model"] == tag]
        print(f"\n{tag}:  band mIoU {np.mean([r['miou_band_sim_vs_real'] for r in sel]):.3f}"
              f"   band IoU {np.mean([r['iou_band_sim_vs_real'] for r in sel]):.3f}"
              f"   frame mIoU {np.mean([r['miou_sim_vs_real'] for r in sel]):.3f}")
    b = rows[0]
    print(f"\nbloom band = {b['band_px']} px;  claimed in band: "
          + ", ".join(f"{r['material']}/{r['model'].split(' ')[0]} "
                      f"bench {r['band_claimed_real']} vs twin {r['band_claimed_sim']}"
                      for r in rows))

    print("\nwrote", CSV_OUT)
    print("wrote", plot(rows))


if __name__ == "__main__":
    main()
