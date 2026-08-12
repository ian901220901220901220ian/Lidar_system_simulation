# -*- coding: utf-8 -*-
"""fig 6.13 - the twin detected that B4 had gone out of distribution, and the retrain fixed it.

This is the one figure in the chapter that argues for the DIGITAL TWIN rather than for an
algorithm. The 2026-08 bench calibration changed the forward model (single fixed lens PSF,
sigma_x 1.5 -> 6.97 px). B4's weights had been trained on the pre-calibration twin, and the
controlled experiment -- the same network evaluated on both worlds -- showed it going from
the most accurate method to the least, degrading 2.6x harder than B3. Retraining on the
post-calibration dataset restored it to the best score in every scene.

Had the model not been recalibrated, B4 would have been published at 0.154 / 0.163 m: an
apparent win produced by a twin that no longer matched the bench.

    S2:  0.154  ->  2.919  ->  0.196          S6:  0.163  ->  2.917  ->  0.172

DATA PROVENANCE -- the first two bars cannot be recomputed from the current tree, because
they require the pre-calibration forward model AND the pre-calibration weights:
  bar 1 "old twin, old weights"  : STATUS section (L), controlled two-model experiment
                                   (tag digital-twin-v1; weights b4_unet_stale_veiling.pt)
  bar 2 "new twin, old weights"  : same experiment, calibrated model
  bar 3 "new twin, retrained"    : results/benchmark.csv, rows s2_single_hr / s6_range_res
Bar 3 is re-read from the CSV at plot time so it can never drift from the benchmark; the
first two are the recorded constants above. See docs/CALIBRATION_LOG.md appendix A, which
flags that these two numbers come from different runs and are a methodological-validity
result, not a benchmark row.

Run:  python plots/fig6_13_b4_retrain.py
"""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from config import RESULTS_DIR
from plots.ch6_common import C, save, set_ch5_style

# recorded constants (see DATA PROVENANCE above) -- scene -> (old twin, new twin, old weights)
RECORDED = {"s2_single_hr": (0.154, 2.919), "s6_range_res": (0.163, 2.917)}
SCENE_LABELS = {"s2_single_hr": "S2  (single HR)", "s6_range_res": "S6  (stacked HR)"}

BARS = [
    ("pre-cal. twin + pre-cal. weights", C["filtered"], ""),
    ("calibrated twin + pre-cal. weights", C["glare"], "//"),
    ("calibrated twin + RETRAINED weights", C["raw"], ""),
]


def retrained_rmse():
    """Bar 3 straight out of benchmark.csv, so the figure cannot drift from the benchmark."""
    out = {}
    path = os.path.join(RESULTS_DIR, "benchmark.csv")
    with open(path) as f:
        for r in csv.DictReader(f):
            if r["algorithm"] == "b4" and r["scene"] in RECORDED:
                out[r["scene"]] = float(r["depth_rmse"])
    missing = set(RECORDED) - set(out)
    if missing:
        raise SystemExit(f"benchmark.csv has no b4 row for {missing} - run the benchmark first")
    return out


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    new = retrained_rmse()
    scenes = list(RECORDED)
    vals = [[RECORDED[s][0] for s in scenes],
            [RECORDED[s][1] for s in scenes],
            [new[s] for s in scenes]]

    x = np.arange(len(scenes))
    w = 0.26
    fig, ax = plt.subplots(figsize=(14, 8))
    for i, ((label, color, hatch), v) in enumerate(zip(BARS, vals)):
        pos = x + (i - 1) * w
        ax.bar(pos, v, w, color=color, hatch=hatch, edgecolor="white",
               linewidth=1.2, label=label)
        for px, pv in zip(pos, v):
            ax.text(px, pv + 0.06, f"{pv:.3f}", ha="center", va="bottom", fontsize=19)

    # the diagnosis and the fix, told as two moves
    ax.annotate("", xy=(x[0], vals[1][0] - 0.15), xytext=(x[0] - w, vals[0][0] + 0.15),
                arrowprops=dict(arrowstyle="->", color="0.3", lw=3.0,
                                connectionstyle="arc3,rad=-0.25"))
    ax.text(x[0] - w * 1.0, 2.45, "out of\ndistribution", fontsize=19, color="0.3",
            ha="center")
    ax.annotate("", xy=(x[0] + w, vals[2][0] + 0.25), xytext=(x[0], vals[1][0] - 0.15),
                arrowprops=dict(arrowstyle="->", color="0.3", lw=3.0,
                                connectionstyle="arc3,rad=-0.25"))
    ax.text(x[0] + w * 0.62, 1.35, "retrain", fontsize=19, color="0.3", ha="center")

    ax.set_xticks(x)
    ax.set_xticklabels([SCENE_LABELS[s] for s in scenes])
    ax.set_ylabel("Depth RMSE (m)")
    ax.set_ylim(0, 3.5)
    ax.set_title("B4 detected out of distribution by the twin, then repaired by retraining",
                 fontsize=22, pad=12)
    ax.legend(fontsize=16, framealpha=0.95, loc="upper center",
              bbox_to_anchor=(0.5, -0.09), ncol=3, columnspacing=1.2)
    ax.grid(axis="x", visible=False)

    save(fig, "fig6-13_b4_retrain")
    plt.close(fig)
    for s in scenes:
        print(f"  {s}: {RECORDED[s][0]:.3f} -> {RECORDED[s][1]:.3f} -> {new[s]:.3f}")


if __name__ == "__main__":
    main()
