# -*- coding: utf-8 -*-
"""fig 6.4 - one glare-affected pixel: the information was never lost, only discarded.

A single real pixel from the S2 halo, with every decision level the OURS pipeline draws
on it. The near peak is the blooming ghost that B1 and B2 report (both are single-target
frameworks, so they take the strongest and stop); the far peak is the true 28 m wall,
still standing well above the noise floor. Nothing had to be reconstructed -- the
background echo is in the histogram the whole time, and recovering it is a matter of
choosing the second peak instead of the first.

The two thresholds live in different domains, and the figure keeps them there:
  I_sat (Stage 2)          compares the SINGLE-BIN peak count      -> left axis
  echo_valid_thr (Stage 0) compares the CoM sliding-window sum      -> right axis
Mixing them into one axis is the easiest way to misread this figure.

Run:  python plots/fig6_04_glare_pixel_histogram.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from algorithms.base import sliding_window_sum
from algorithms.ours import OursAdaptiveGlare
from config import ALGORITHM_CONFIG, SYSTEM_CONFIG, bin_to_meter
from plots.ch6_common import C, s2_scene_data, save, set_ch5_style


def pick_pixel(sd, res):
    """A representative recovered pixel: median 2nd-peak strength among the glare flags.

    Median rather than best-case on purpose -- a hand-picked strong pixel would overstate
    how comfortable the decision is, and fig 6.2 has just shown it is not comfortable.
    """
    ex = res.extra
    flag = res.glare_flag & (sd.ground_truth.object_id == 0)   # halo, not the object itself
    ys, xs = np.where(flag)
    vals = ex["peak2_val"][ys, xs]
    k = np.argsort(vals)[len(vals) // 2]
    return int(ys[k]), int(xs[k])


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    sd = s2_scene_data()
    algo = OursAdaptiveGlare()
    res = algo.run(sd.histogram, sd.config)
    y, x = pick_pixel(sd, res)
    ex = res.extra

    h = sd.histogram[y, x].astype(float)
    cm = ALGORITHM_CONFIG["ours"]["cm_size"]
    S = sliding_window_sum(sd.histogram[y:y + 1, x:x + 1].astype(float), cm)[0, 0]

    T = len(h)
    d_bin = bin_to_meter(np.arange(T))
    d_S = bin_to_meter(np.arange(len(S)) + cm / 2.0)            # window centre

    p1_bin, p2_bin = ex["peak1_bin"][y, x], ex["peak2_bin"][y, x]
    d1, d2 = bin_to_meter(p1_bin), bin_to_meter(p2_bin)
    thr = ex["echo_valid_thr"][y, x]
    i_sat = ex["i_sat"][y, x]
    floor = cfg["ambient_kcps"] * 1e3 * cfg["bin_width_ns"] * 1e-9 * cfg["laser_pulses"]
    gt_d = sd.ground_truth.true_distance[y, x]

    fig, ax = plt.subplots(figsize=(16, 8.4))
    ax.bar(d_bin, h, width=bin_to_meter(1) * 0.92, color=C["raw"], alpha=0.85,
           label="histogram (raw counts)")
    ax.axhline(floor, color="0.45", ls=":", lw=2.6)
    ax.text(16.0, floor * 1.15, f"Stage 0 noise floor ({floor:.0f})", va="bottom",
            ha="center", fontsize=17, color="0.35")
    ax.axhline(i_sat, color=C["glare"], ls="--", lw=2.8,
               label=f"Stage 2 $I_{{sat}}$ = {i_sat:.0f} (single-bin)")

    ax2 = ax.twinx()
    ax2.plot(d_S, S, color=C["truth"], lw=3.0, label=f"CoM sliding sum ({cm} bins)")
    ax2.axhline(thr, color=C["filtered"], lw=3.0, ls="-.",
                label=f"Stage 0 echo_valid_thr = {thr:.0f}")
    ax2.grid(False)

    # the two candidate echoes
    ax.annotate(f"peak$_1$ = blooming ghost\n{d1:.1f} m — B1 / B2 report this",
                xy=(d1, h[int(round(p1_bin))]), xytext=(d1 + 1.6, h.max() * 0.92),
                fontsize=20, color=C["glare"],
                arrowprops=dict(arrowstyle="->", color=C["glare"], lw=2.8))
    ax.annotate(f"peak$_2$ = true wall\n{d2:.1f} m — OURS reports this",
                xy=(d2, h[int(round(p2_bin))]), xytext=(d2 - 12.5, h.max() * 0.52),
                fontsize=20, color=C["filtered"],
                arrowprops=dict(arrowstyle="->", color=C["filtered"], lw=2.8))

    ax.set_xlabel("Distance (m)")
    ax.set_ylabel("Counts per bin")
    ax2.set_ylabel(f"CoM window sum", color=C["truth"])
    ax.set_xlim(0, cfg["max_range_m"])
    ax.set_ylim(0, h.max() * 1.18)
    ax2.set_ylim(0, S.max() * 1.18)
    ax.set_title(f"S2 halo pixel (row {y}, col {x});  ground truth = {gt_d:.1f} m",
                 fontsize=22, pad=12)

    lines = ax.get_legend_handles_labels()
    lines2 = ax2.get_legend_handles_labels()
    ax.legend(lines[0] + lines2[0], lines[1] + lines2[1],
              loc="upper center", fontsize=16, framealpha=0.95, ncol=2)

    save(fig, "fig6-04_glare_pixel_histogram")
    plt.close(fig)
    print(f"  pixel ({y},{x})  GT={gt_d:.2f} m  peak1={d1:.2f} m  peak2={d2:.2f} m")
    print(f"  peak1 count={h[int(round(p1_bin))]:.0f} vs I_sat={i_sat:.0f}  |  "
          f"peak2 CoM={ex['peak2_val'][y, x]:.0f} vs thr={thr:.0f}")


if __name__ == "__main__":
    main()
