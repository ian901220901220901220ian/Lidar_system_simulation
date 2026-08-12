# -*- coding: utf-8 -*-
"""fig 6.9 - lateral resolution d_min(R), and the 2-sigma law that PREDICTS it.

The dashed line is not a fit. It is 2*sigma_x converted to metres at range R, using the
lens PSF measured on the bench and the instantaneous FOV of one pixel:

    d_pred(R) = 2 * sigma_x[px] * (FOV_x / W)[rad/px] * R          (9.5 cm at 5 m)

Below that width the PSF floods a gap or a stripe from both sides, so the question every
per-pixel method asks -- "is there still a background echo in the gap?" -- has no reliable
answer. OURS tracks the prediction almost exactly from 3 to 15 m, within the sweep grid's
own resolution. B1 and B2 cannot resolve anything past 6 m at all.

B4 beats the 2-sigma line by about 2x, and that is the interesting part: a CNN reads a
spatial NEIGHBOURHOOD, so it is not bound by whether one pixel retained its background
echo. OURS and B3 are both per-pixel tests and are both bound by it. This is a concrete
architectural advantage of the learned method, which says more than "B4 has higher mIoU".

Data: results/s5_dmin_table.csv (inf = never resolved on the sweep grid).
Run:  python plots/fig6_09_dmin_curve.py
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
UNRESOLVED_Y = 90.0        # where 'never resolved' points are parked on the log axis


def two_sigma_prediction(R):
    """2*sigma_x expressed in cm at range R (no fitting involved)."""
    cfg = SYSTEM_CONFIG
    ifov = np.deg2rad(cfg["fov_x_deg"]) / cfg["W"]        # rad per pixel
    return 2 * cfg["psf_sigma_x_px"] * ifov * np.asarray(R, float) * 100.0


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    rows = benchmark_rows("s5_dmin_table.csv")
    R = np.array([r["range_m"] for r in rows])

    fig, ax = plt.subplots(figsize=(15, 8.8))

    Rline = np.linspace(R.min(), R.max(), 100)
    ax.plot(Rline, two_sigma_prediction(Rline), color="black", ls="--", lw=3.4,
            label="2$\\sigma_x$ prediction (not a fit)", zorder=6)

    for a in ALGO_ORDER:
        v = np.array([r[a] if isinstance(r[a], float) else np.inf for r in rows])
        good = np.isfinite(v)
        ax.plot(R[good], v[good], marker=MARKERS[a], ls=STYLES[a], ms=10,
                lw=3.4 if a == "ours" else 2.4, color=ALGO_COLORS[a],
                label=ALGO_LABELS[a], zorder=5 if a == "ours" else 3)
        if (~good).any():      # park the unresolved ranges on a dedicated band
            ax.plot(R[~good], np.full((~good).sum(), UNRESOLVED_Y), marker=MARKERS[a],
                    ls="none", ms=10, color=ALGO_COLORS[a], alpha=0.75)

    ax.axhline(UNRESOLVED_Y * 0.78, color="0.7", lw=1.6, ls=":")
    ax.text(R.max(), UNRESOLVED_Y * 1.06, "never resolved on the sweep grid",
            ha="right", va="bottom", fontsize=17, color="0.35")

    # the predict-then-verify claim, at the range the sweep grid resolves best
    pred5 = two_sigma_prediction(5.0)
    ax.annotate(f"at 5 m: prediction {pred5:.1f} cm;\n"
                "OURS resolves 10 cm, fails at 8 cm",
                xy=(5.0, pred5), xytext=(3.0, 21.0), fontsize=19,
                arrowprops=dict(arrowstyle="->", color="black", lw=2.6))

    ax.set_yscale("log")
    ax.set_xlabel("Range R (m)")
    ax.set_ylabel("Minimum resolvable gap $d_{min}$ (cm)")
    ax.set_title("Lateral resolution is predicted by the PSF, not measured empirically",
                 fontsize=22, pad=12)
    ax.set_ylim(1.4, 150)
    ax.legend(loc="lower right", fontsize=17, framealpha=0.95, ncol=2)

    save(fig, "fig6-09_dmin_curve")
    plt.close(fig)
    for r in rows[:6]:
        print(f"  R={r['range_m']:.0f} m  pred={two_sigma_prediction(r['range_m']):.1f} cm  "
              + "  ".join(f"{a}={r[a]}" for a in ALGO_ORDER))


if __name__ == "__main__":
    main()
