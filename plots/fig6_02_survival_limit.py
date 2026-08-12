# -*- coding: utf-8 -*-
"""fig 6.2 - the physical ceiling on background recovery (chapter headline).

Every recovery method, whatever layer it works at, ends up asking the same question:
"is there still a background echo at this pixel?". So the achievable recovery is capped
by a curve that belongs to the OPTICS, not to any algorithm: how much of the wall's echo
survives at d pixels from the object edge, once the lens PSF has averaged it against the
hole the object punches in the background.

The curve leaves almost no room. A threshold must PASS the halo pixels just outside the
object (they really are wall) and BLOCK the fake wall the same PSF puts INSIDE the object
(fig 6.1) -- and those two levels differ by only ~1.2x. OURS (an absolute count test in
the histogram) and B3 (a relative brightness gate on a point cloud) are squeezed by the
same physical quantity, which is why neither can be tuned much further.

Measured on S2 in the CoM (sliding-sum) domain, i.e. the domain cond_B actually compares
in. Reproduces the canonical window recorded in STATUS section (I)/(G): the halo's true
wall sits at ~1082 counts and the object's fake wall just under the threshold of 1050.

Run:  python plots/fig6_02_survival_limit.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from algorithms.base import sliding_window_sum
from config import ALGORITHM_CONFIG, OPTICS_CONFIG, SYSTEM_CONFIG
from plots.ch6_common import C, save, set_ch5_style
from simulator.histogram import Simulator
from simulator.scenes import s2_single_hr

# B3's Step-3 recovery gate is relative (bg_imax / wall_int), so it maps directly onto
# this axis; bounds from STATUS section (I).
B3_GATE = ALGORITHM_CONFIG["udf"].get("recover_bg_frac", 0.70)


def measure(cfg):
    sim = Simulator(cfg, OPTICS_CONFIG)
    rng = np.random.RandomState(cfg["random_seed"])
    res = sim.run(s2_single_hr(cfg), rng=rng, with_ground_truth=True, return_clean=False)
    gt = res.ground_truth

    cm = ALGORITHM_CONFIG["ours"]["cm_size"]
    S = sliding_window_sum(res.histogram.astype(np.float64), cm)
    c_light, bw = 3e8, cfg["bin_width_ns"] * 1e-9
    wall_z = float(np.nanmax(gt.true_distance))
    wb = int(round(wall_z / (bw * c_light / 2)))
    b = int(np.clip(wb - cm // 2, 0, S.shape[-1] - 1))          # window containing the wall bin

    obj = gt.object_id > 0
    rows = np.where(obj.any(axis=1))[0]
    rsel = rows[len(rows) // 4: 3 * len(rows) // 4]
    ccols = np.where(obj[rows[len(rows) // 2]])[0]
    L, R = int(ccols.min()), int(ccols.max())

    prof = S[rsel][:, :, b].mean(axis=0)                        # (W,) wall-bin CoM sum
    clean = float(prof[5:25].mean())                            # clean wall reference

    W = cfg["W"]
    d_out = np.arange(1, min(W - R - 1, 45))
    surv_out = np.array([prof[R + d] for d in d_out]) / clean
    d_in = np.arange(0, (R - L) // 2 + 1)
    surv_in = np.array([prof[L + d] for d in d_in]) / clean

    floor = (cfg["ambient_kcps"] * 1e3 * bw * cfg["laser_pulses"])
    thr = ALGORITHM_CONFIG["ours"]["K_sig"] * floor * cm
    return d_out, surv_out, d_in, surv_in, clean, thr


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    d_out, surv_out, d_in, surv_in, clean, thr = measure(cfg)

    thr_rel = thr / clean
    must_block = float(surv_in.max())          # brightest fake wall inside the object
    first_pass = d_out[np.argmax(surv_out > thr_rel)]
    must_pass = float(surv_out[surv_out > thr_rel][0])
    width = must_pass / must_block

    fig, ax = plt.subplots(figsize=(15, 8.2))

    # the window every absolute threshold has to live in
    ax.axhspan(must_block, must_pass, color=C["glare"], alpha=0.16, zorder=0)
    ax.axhline(must_block, color=C["glare"], ls=":", lw=2.4)
    ax.axhline(must_pass, color=C["glare"], ls=":", lw=2.4)

    ax.plot(d_out, surv_out, "o-", color=C["raw"], ms=7, lw=3.0,
            label="background echo surviving on the halo")
    ax.axhline(1.0, color="0.55", ls="--", lw=2.0)
    ax.text(d_out[-1], 1.005, "clean wall", ha="right", va="bottom",
            fontsize=18, color="0.35")

    # the two thresholds that must fit inside the band
    ax.axhline(thr_rel, color=C["truth"], lw=3.0,
               label=f"OURS cond_B threshold ({thr:.0f} counts)")
    ax.axhline(B3_GATE, color=C["filtered"], lw=3.0, ls="-.",
               label=f"B3 recovery gate (recover_bg_frac = {B3_GATE:.2f})")

    ax.annotate(f"usable window = {width:.2f}$\\times$\n"
                f"({must_block:.2f} – {must_pass:.2f} of a clean wall)",
                xy=(26, (must_block + must_pass) / 2), xytext=(19, 0.46),
                fontsize=20, color=C["glare"],
                arrowprops=dict(arrowstyle="->", color=C["glare"], lw=2.6))
    ax.annotate("must BLOCK: the fake wall\nthe PSF puts inside the object (fig 6.1)",
                xy=(1.6, must_block), xytext=(2.0, 0.30), fontsize=19, color="0.25",
                arrowprops=dict(arrowstyle="->", color="0.25", lw=2.2))
    ax.annotate(f"must PASS: real wall,\nrecoverable from d = {first_pass} px",
                xy=(first_pass, must_pass), xytext=(1.0, 1.10), fontsize=19, color="0.25",
                arrowprops=dict(arrowstyle="->", color="0.25", lw=2.2))

    ax.set_xlabel("Distance from the object edge, d (px)")
    ax.set_ylabel("Background echo survival\n(fraction of a clean wall)")
    ax.set_title("The recovery ceiling is set by the optics, not by the algorithm  "
                 "(S2, $\\sigma_x$ = 6.97 px)", fontsize=22, pad=12)
    ax.set_xlim(0, d_out[-1])
    ax.set_ylim(0, 1.25)
    ax.legend(loc="lower right", fontsize=17, framealpha=0.95)

    save(fig, "fig6-02_survival_limit")
    plt.close(fig)
    print(f"  clean wall = {clean:.0f} counts;  threshold {thr:.0f} = {thr_rel:.3f} of clean")
    print(f"  must block {must_block:.3f} ({must_block*clean:.0f} counts)  |  "
          f"must pass {must_pass:.3f} ({must_pass*clean:.0f} counts) at d={first_pass} px")
    print(f"  window width = {width:.3f}x")


if __name__ == "__main__":
    main()
