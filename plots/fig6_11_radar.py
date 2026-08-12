# -*- coding: utf-8 -*-
"""fig 6.11 - five-axis summary, normalised against FIXED references.

Deliberately NOT min-max normalised. Min-max rescales every axis to whichever algorithms
happen to be in the plot, so adding or dropping one silently changes all five shapes and
the figure stops meaning anything on its own. Each axis here is divided by a reference
that does not depend on the set being plotted:

    Latency, FLOPs        B1, the naive baseline  -> B1 sits at 1.0 by definition
    Depth RMSE            B1's RMSE               -> "how much of B1's error is removed"
    mIoU                  the perfect-prediction ceiling (0.97, see STATUS section 4.6)
    Background recall     1.0, perfect recall

All axes are oriented so the outer ring is better; latency, FLOPs and RMSE are inverted
for that reason and the first two are taken in log, since they span 4-5 decades and would
otherwise flatten the whole polygon.

The enclosed AREA has no physical meaning -- the axes have different units and the shape
depends on their order. Read it axis by axis; the numbers are in the results table.

Data: results/preview_eval_overall.csv (distribution level, 120 scenes).
Run:  python plots/fig6_11_radar.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from plots.ch6_common import (ALGO_COLORS, ALGO_LABELS, ALGO_ORDER, benchmark_rows,
                              save, set_ch5_style)

MIOU_CEILING = 0.97        # perfect depth-layer prediction, STATUS section 4.6

# axis -> (metric, label, mode); mode says how the fixed reference is applied
AXES = [
    ("latency_us",        "Latency\n(vs B1, log)",   "log_inv_b1"),
    ("flops",             "FLOPs\n(vs B1, log)",     "log_inv_b1"),
    ("depth_rmse",        "Depth RMSE\n(vs B1)",     "inv_b1"),
    ("miou",              "mIoU\n(vs ceiling)",      "ceiling"),
    ("background_recall", "BG recall\n(vs perfect)", "unit"),
]


def normalise(vals, ref_b1, mode):
    """Map a metric onto [0,1] with 'outer ring = better', using a FIXED reference."""
    v = np.asarray(vals, float)
    if mode == "unit":                       # already a 0-1 score, higher better
        return np.clip(v, 0, 1)
    if mode == "ceiling":                    # fraction of the achievable ceiling
        return np.clip(v / MIOU_CEILING, 0, 1)
    if mode == "inv_b1":                     # error removed relative to B1
        return np.clip(1.0 - v / ref_b1, 0, 1)
    if mode == "log_inv_b1":
        # cost relative to B1, in decades; 0 decades -> 1.0, >=5 decades -> 0.0
        decades = np.log10(np.maximum(v, 1e-12) / ref_b1)
        return np.clip(1.0 - np.maximum(decades, 0.0) / 5.0, 0, 1)
    raise ValueError(mode)


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    rows = {r["algorithm"]: r for r in benchmark_rows("preview_eval_overall.csv")}
    scores = {}
    for metric, _label, mode in AXES:
        ref = rows["b1"][metric]
        vals = normalise([rows[a][metric] for a in ALGO_ORDER], ref, mode)
        for a, v in zip(ALGO_ORDER, vals):
            scores.setdefault(a, []).append(v)

    n = len(AXES)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
    ang += ang[:1]

    fig, ax = plt.subplots(figsize=(12.5, 12.5), subplot_kw=dict(polar=True))
    for a in ALGO_ORDER:
        v = scores[a] + scores[a][:1]
        lw = 4.2 if a == "ours" else 2.6
        ax.plot(ang, v, color=ALGO_COLORS[a], lw=lw, label=ALGO_LABELS[a],
                zorder=5 if a == "ours" else 3)
        ax.fill(ang, v, color=ALGO_COLORS[a], alpha=0.16 if a == "ours" else 0.07)

    ax.set_xticks(ang[:-1])
    ax.set_xticklabels([lbl for _m, lbl, _md in AXES], fontsize=19)
    ax.set_ylim(0, 1.0)
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["0.25", "0.50", "0.75", "1.0"], fontsize=15)
    ax.tick_params(axis="x", pad=26)
    fig.suptitle("Outer ring = better on every axis;  fixed references, not min-max.\n"
                 "The enclosed area has no physical meaning.",
                 fontsize=20, y=1.06)
    ax.legend(loc="upper right", bbox_to_anchor=(1.22, 1.10), fontsize=18)

    save(fig, "fig6-11_radar")
    plt.close(fig)
    hdr = "  ".join(f"{lbl.splitlines()[0]:>12s}" for _m, lbl, _md in AXES)
    print(f"{'':6s}{hdr}")
    for a in ALGO_ORDER:
        print(f"{a:6s}" + "  ".join(f"{v:12.3f}" for v in scores[a]))


if __name__ == "__main__":
    main()
