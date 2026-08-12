# -*- coding: utf-8 -*-
"""fig 6.1 - the lens PSF leaks BOTH ways: the wall's light bleeds INTO the object.

Blooming is usually told as a one-way story (the bright target smears outward onto the
wall). The convolution is symmetric, so the wall smears inward too: at the WALL's time
bin the object's columns are not empty after the PSF -- they carry a fake background
echo. That fake echo is what cond_B must block, and it is why the recovery threshold has
almost no room (fig 6.2).

Measured on S2 (object spans 31 columns, sigma_x = 6.97 px): PRE-PSF the wall bin is
EXACTLY zero inside the object (analytic raycasting -- the box is opaque); POST-PSF it is
back to ~43% of the clean wall at the edge column and still ~2% at the centre.

Run:  python plots/fig6_01_psf_inward_leak.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from scipy.ndimage import gaussian_filter

from config import SYSTEM_CONFIG, OPTICS_CONFIG
from plots.ch6_common import C, save, set_ch5_style
from simulator.histogram import Simulator
from simulator.scenes import s2_single_hr
from simulator.spad_model import _build_signal_volume


def measure(cfg):
    """Return (columns, pre, post, clean, object_span, wall_bin) for the S2 centre rows."""
    sim = Simulator(cfg, OPTICS_CONFIG)
    rng = np.random.RandomState(cfg["random_seed"])
    res = sim.run(s2_single_hr(cfg), rng=rng, with_ground_truth=True, return_clean=False)
    gt = res.ground_truth

    pre = _build_signal_volume(res.raycast, res.received, cfg)      # photons/pulse
    sx, sy = cfg["psf_sigma_x_px"], cfg["psf_sigma_y_px"]
    post = gaussian_filter(pre, sigma=(sy, sx, 0.0),
                           mode=("nearest", "nearest", "constant"), cval=0.0)

    # the wall is the farthest GT surface -> its time bin
    c_light, bw = 3e8, cfg["bin_width_ns"] * 1e-9
    wall_z = float(np.nanmax(gt.true_distance))
    wb = int(round(wall_z / (bw * c_light / 2)))

    obj = gt.object_id > 0
    rows = np.where(obj.any(axis=1))[0]
    # average over the object's own rows so the profile is not a single noisy line
    rsel = rows[len(rows) // 4: 3 * len(rows) // 4]
    ccols = np.where(obj[rows[len(rows) // 2]])[0]
    span = (int(ccols.min()), int(ccols.max()))

    pre_p = pre[rsel][:, :, wb].mean(axis=0)
    post_p = post[rsel][:, :, wb].mean(axis=0)
    clean = float(post_p[5:25].mean())          # clean wall, far from the object
    return np.arange(cfg["W"]), pre_p, post_p, clean, span, wb, wall_z


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    cols, pre, post, clean, (L, R), wb, wall_z = measure(cfg)

    edge_pct = 100 * post[L] / clean
    ctr = (L + R) // 2
    ctr_pct = 100 * post[ctr] / clean

    fig, ax = plt.subplots(figsize=(15, 7.5))
    ax.axvspan(L, R, color="0.88", zorder=0)
    ax.text((L + R) / 2, 108, f"opaque object ({R - L + 1} px)", ha="center",
            va="bottom", fontsize=19, color="0.25")

    y_pre = 100 * pre / clean
    y_post = 100 * post / clean
    ax.plot(cols, y_pre, color=C["truth"], lw=3.0, label="PRE-PSF (geometry)")
    ax.plot(cols, y_post, color=C["glare"], lw=3.2, label="POST-PSF (imaged)")

    # the two numbers the section turns on
    ax.annotate(f"{edge_pct:.0f}% at the edge\n(fake background echo)",
                xy=(L, y_post[L]), xytext=(L - 44, 66),
                fontsize=20, color=C["glare"],
                arrowprops=dict(arrowstyle="->", color=C["glare"], lw=2.6))
    ax.annotate(f"{ctr_pct:.1f}% at the centre",
                xy=(ctr, y_post[ctr]), xytext=(ctr - 30, 17),
                fontsize=20, color=C["glare"],
                arrowprops=dict(arrowstyle="->", color=C["glare"], lw=2.6))
    ax.annotate("PRE-PSF is exactly 0\ninside the object",
                xy=(ctr + 9, 0), xytext=(ctr + 16, 33), fontsize=19, color=C["truth"],
                arrowprops=dict(arrowstyle="->", color=C["truth"], lw=2.4))

    ax.set_xlabel("Scan-axis column (px)")
    ax.set_ylabel(f"Signal at the wall bin\n(% of clean wall)")
    ax.set_title(f"S2: the wall's own light leaks into the object "
                 f"($\\sigma_x$ = {cfg['psf_sigma_x_px']:.2f} px, wall {wall_z:.1f} m, bin {wb})",
                 fontsize=22, pad=12)
    ax.set_xlim(0, cfg["W"] - 1)
    ax.set_ylim(-4, 120)
    ax.legend(loc="lower right", framealpha=0.95)

    save(fig, "fig6-01_psf_inward_leak")
    plt.close(fig)
    print(f"  clean wall = {clean:.4g} photons/pulse;  edge {edge_pct:.1f}%  centre {ctr_pct:.1f}%")


if __name__ == "__main__":
    main()
