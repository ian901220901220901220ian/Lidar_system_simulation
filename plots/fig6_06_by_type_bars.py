# -*- coding: utf-8 -*-
"""fig 6.6 - the distribution layer: 120 scenes, 12 types, four metrics.

The S1-S6 cases are hand-built stress tests, so on their own they cannot show that the
ranking generalises. This figure is the answer to that objection: ten randomly generated
scenes per structural type, scored on the same common-valid pixels.

One caveat has to travel with this figure. The stripes in T7-T9 are 3-8 px wide, BELOW
2*sigma_x = 13.9 px, so those three types sit under the resolution limit by construction
(unlike S5, which was rebuilt at a fixed 15 px precisely because it is used as a ruler).
They are kept as a legitimate stress case, but the OURS/B3 deficit there must not be read
as a general performance gap -- it is the 2-sigma law, and B4 leads there because a CNN
uses a spatial neighbourhood rather than one pixel's echo.

Data: results/preview_eval_by_type.csv.
Run:  python plots/fig6_06_by_type_bars.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from plots.ch6_common import (ALGO_COLORS, ALGO_HATCH, ALGO_LABELS, ALGO_ORDER,
                              benchmark_rows, save, set_ch5_style)

PANELS = [("depth_rmse", "Depth RMSE (m)", False),
          ("miou", "mIoU", True),
          ("background_recall", "Background recall", True),
          ("ghost_point_count", "Ghost points", False)]
BELOW_LIMIT = {"T7", "T8", "T9"}       # stripes narrower than 2*sigma_x


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    rows = benchmark_rows("preview_eval_by_type.csv")
    types = sorted({r["scene_type"] for r in rows}, key=lambda t: int(t[1:]))
    labels = {r["scene_type"]: r["type_label"] for r in rows}

    # generous hspace: the rotated type labels need room under the top row
    fig, axes = plt.subplots(2, 2, figsize=(24, 14.5),
                             gridspec_kw={"hspace": 0.42, "wspace": 0.18})
    x = np.arange(len(types))
    w = 0.16

    for ax, (metric, ylabel, _hb) in zip(axes.ravel(), PANELS):
        for i, a in enumerate(ALGO_ORDER):
            vals = []
            for t in types:
                m = [r[metric] for r in rows
                     if r["scene_type"] == t and r["algorithm"] == a]
                vals.append(m[0] if m and isinstance(m[0], float) else np.nan)
            ax.bar(x + (i - 2) * w, vals, w, color=ALGO_COLORS[a],
                   hatch=ALGO_HATCH[a], edgecolor="white", linewidth=0.8,
                   label=ALGO_LABELS[a] if metric == "depth_rmse" else None)
        # mark the types that sit below the resolution limit
        for j, t in enumerate(types):
            if t in BELOW_LIMIT:
                ax.axvspan(j - 0.5, j + 0.5, color="0.85", alpha=0.55, zorder=0)
        ax.set_xticks(x)
        ax.set_xticklabels([f"{t}  {labels[t]}" for t in types], fontsize=14,
                           rotation=40, ha="right")
        ax.set_ylabel(ylabel)
        ax.grid(axis="x", visible=False)

    axes[0][0].legend(fontsize=17, ncol=5, framealpha=0.95, loc="upper left")
    fig.suptitle("120 preview scenes (12 types $\\times$ 10)\n"
                 "Shaded types T7–T9 have stripes narrower than "
                 "2$\\sigma_x$ = 13.9 px — below the resolution limit by construction",
                 fontsize=21, y=0.985)

    save(fig, "fig6-06_by_type_bars")
    plt.close(fig)


if __name__ == "__main__":
    main()
