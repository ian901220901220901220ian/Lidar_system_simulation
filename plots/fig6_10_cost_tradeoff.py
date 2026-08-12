# -*- coding: utf-8 -*-
"""fig 6.10 - accuracy vs latency vs hardware cost, in one view.

The chapter's thesis in a single panel: OURS sits in the top-left corner, spending B1-class
latency (1.31 vs 0.88 us) to buy most of the accuracy the post-processors reach. B3 and B4
are more accurate still, but four to five orders of magnitude slower -- they must buffer a
whole frame before emitting anything, whereas OURS is a fixed-depth streaming pipeline.

Accuracy is the DISTRIBUTION-level score (120 preview scenes, results/preview_eval_overall.csv)
rather than a single scene, so the placement is not an artefact of one geometry. Marker area
encodes FLOPs per frame, i.e. the third cost axis.

Run:  python plots/fig6_10_cost_tradeoff.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from plots.ch6_common import (ALGO_COLORS, ALGO_LABELS, ALGO_ORDER, benchmark_rows,
                              save, set_ch5_style)

# where to put each label relative to its marker (points), tuned to avoid collisions
OFFSETS = {"b1": (-6, 34), "b2": (0, 46), "ours": (24, 36), "b3": (14, -76),
           "b4": (-128, 4)}


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    rows = {r["algorithm"]: r for r in benchmark_rows("preview_eval_overall.csv")}

    fig, ax = plt.subplots(figsize=(14.5, 9))
    flops = np.array([rows[a]["flops"] for a in ALGO_ORDER])
    # area proportional to log10(FLOPs) so a 450x span stays legible
    sizes = 260 + 900 * (np.log10(flops) - np.log10(flops.min()))

    for a, s in zip(ALGO_ORDER, sizes):
        r = rows[a]
        ax.scatter(r["latency_us"], r["depth_rmse"], s=s, color=ALGO_COLORS[a],
                   edgecolors="black", linewidths=1.8, zorder=5,
                   alpha=0.95 if a == "ours" else 0.8)
        ax.annotate(f"{ALGO_LABELS[a]}\n{r['flops']/1e6:.1f} MFLOP",
                    xy=(r["latency_us"], r["depth_rmse"]),
                    xytext=OFFSETS[a], textcoords="offset points",
                    fontsize=19, ha="center",
                    fontweight="bold" if a == "ours" else "normal",
                    color=ALGO_COLORS[a] if a == "ours" else "0.15")

    # the region the thesis claims
    ax.axvspan(0.5, 2.5, color=ALGO_COLORS["ours"], alpha=0.10, zorder=0)
    ax.text(1.15, 1.45, "real-time\n(streaming pipeline)", fontsize=18, ha="center",
            va="top", color=ALGO_COLORS["ours"])
    ax.text(4.0e4, 5.85, "batch post-processing\n(whole frame buffered)", fontsize=18,
            ha="center", color="0.35")

    ax.set_xscale("log")
    ax.set_xlabel("Pipeline latency per frame (µs, log)")
    ax.set_ylabel("Depth RMSE over 120 scenes (m)")
    ax.set_title("Accuracy, latency and hardware cost together "
                 "(marker area $\\propto$ log FLOPs)", fontsize=22, pad=12)
    ax.set_xlim(0.4, 3e5)
    ax.set_ylim(1.2, 6.4)
    ax.invert_yaxis()          # up = better, so the good corner is top-left

    save(fig, "fig6-10_cost_tradeoff")
    plt.close(fig)
    for a in ALGO_ORDER:
        r = rows[a]
        print(f"  {a:5s} latency={r['latency_us']:>9.2f} us  rmse={r['depth_rmse']:.3f}  "
              f"flops={r['flops']/1e6:.2f} M")


if __name__ == "__main__":
    main()
