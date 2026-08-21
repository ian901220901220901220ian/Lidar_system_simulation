# -*- coding: utf-8 -*-
"""fig 6.8 - ambient degradation, including the failure this thesis has to own.

Three things must be readable off this figure, and none of them flatter OURS:

  1. OURS collapses at 10 000 kcps to 7.150 m -- B1's score to three decimals. cond_B
     stops firing entirely and the pipeline degenerates into the naive baseline.
  2. OURS and B4 are NOT monotonic in ambient light. Both are best at 3 000 kcps, i.e.
     near the level each was tuned/trained at (the operating point is 4 200). For OURS
     the cause is structural: echo_valid_thr = K_sig * ambient * cm_size is PROPORTIONAL
     to ambient, so too little light makes the gate too permissive (100 kcps scores 6.0,
     worse than 3 000's 2.8) and too much makes it never open.
  3. B3 is the robust one (1.4-2.6 m from 100 to 10 000) because its gate is RELATIVE
     (bg_imax / wall_int) and rescales itself.

So this is an absolute-vs-relative threshold trade-off, not an implementation defect --
and it bounds where OURS may be claimed to work: roughly 1 000-10 000 kcps on this
system, about 2.4x headroom above the 4 200 design point.

Data: results/s4_ambient_sweep.csv.
Run:  python plots/fig6_08_ambient_degradation.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from config import SYSTEM_CONFIG
from plots.ch6_common import (ALGO_COLORS, ALGO_LABELS, ALGO_ORDER, benchmark_rows,
                              save, set_ch5_style)

MARKERS = {"b1": "s", "b2": "^", "ours": "o", "b3": "D", "b4": "v"}
STYLES = {"b1": ":", "b2": "--", "ours": "-", "b3": "-.", "b4": (0, (3, 1, 1, 1))}


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    rows = benchmark_rows("s4_ambient_sweep.csv")
    amb = sorted({r["ambient_kcps"] for r in rows})
    series = {a: [next(r["depth_rmse"] for r in rows
                       if r["algorithm"] == a and r["ambient_kcps"] == k) for k in amb]
              for a in ALGO_ORDER}

    fig, ax = plt.subplots(figsize=(15, 8.6))
    for a in ALGO_ORDER:
        ax.plot(amb, series[a], marker=MARKERS[a], ls=STYLES[a], ms=11,
                lw=3.4 if a == "ours" else 2.6, color=ALGO_COLORS[a],
                label=ALGO_LABELS[a], zorder=4 if a == "ours" else 3)

    # the operating point the whole system was calibrated at. Label sits in the empty
    # top band to the right of the line -- every curve is below 8 m until 10 k kcps.
    op = SYSTEM_CONFIG["ambient_kcps"]
    ax.axvline(op, color="0.35", ls="--", lw=2.4)
    ax.text(op * 1.08, 23.0, f"operating point\n{op:.0f} kcps", fontsize=18, color="0.3",
            va="top")

    # Both call-outs live in the empty upper-left band, one line each and stacked well
    # apart: the earlier version put them side by side in mid-plot and they overlapped.
    # 1. the collapse
    i10 = amb.index(10000.0)
    ax.annotate(f"at 10 k OURS collapses to B1 ({series['ours'][i10]:.2f} m)",
                xy=(10000, series["ours"][i10]), xytext=(125, 16.5),
                ha="left", va="center", fontsize=19, color=ALGO_COLORS["ours"],
                # thin and curved on purpose: a thick straight vermillion leader reads
                # as another OURS segment on a line chart
                arrowprops=dict(arrowstyle="->", color=ALGO_COLORS["ours"], lw=1.8,
                                connectionstyle="arc3,rad=-0.16"))

    # 2. the non-monotonicity
    i3 = amb.index(3000.0)
    for a in ("ours", "b4"):
        ax.plot([3000], [series[a][i3]], marker="*", ms=26,
                color=ALGO_COLORS[a], mec="black", mew=1.4, zorder=6)
    ax.annotate("OURS and B4 best at 3 k, not at 100",
                xy=(3000, series["ours"][i3]), xytext=(125, 11.0),
                ha="left", va="center", fontsize=19, color="0.2",
                arrowprops=dict(arrowstyle="->", color="0.35", lw=1.8,
                                connectionstyle="arc3,rad=0.16"))

    ax.set_xscale("log")
    ax.set_xlabel("Ambient light (kcps)")
    ax.set_ylabel("Depth RMSE (m)")
    ax.set_title("Ambient degradation: OURS has a working window", fontsize=22, pad=12)
    ax.legend(loc="upper left", fontsize=18, framealpha=0.95, ncol=3)
    ax.set_ylim(0, 28)

    save(fig, "fig6-08_ambient_degradation")
    plt.close(fig)
    for a in ALGO_ORDER:
        print(f"  {a:5s} " + "  ".join(f"{k:.0f}:{v:.3f}" for k, v in zip(amb, series[a])))


if __name__ == "__main__":
    main()
