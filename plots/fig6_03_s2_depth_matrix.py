# -*- coding: utf-8 -*-
"""fig 6.3 - S2 depth maps: the reference case for a single high-reflectivity target.

One HR box at 4.75 m in front of a 28 m wall. B1 and B2 fill the blooming halo with the
box's own distance -- a 23 m error over a wide ring, which is what makes their RMSE so
large (the lever arm, not the precision). OURS, B3 and B4 each recover most of the wall,
by three different mechanisms and at three very different latencies.

Depth RMSE is printed under each panel, read from results/benchmark.csv so the figure
cannot drift from the benchmark table.

Run:  python plots/fig6_03_s2_depth_matrix.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from plots.ch6_common import (benchmark_rows, depth_montage, save,
                              scene_depth_panels, set_ch5_style)

SCENE = "s2_single_hr"


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    titles, depths, algos, _ = scene_depth_panels(SCENE)
    rows = benchmark_rows()
    rmse = {r["algorithm"]: r["depth_rmse"] for r in rows if r["scene"] == SCENE}
    subs = [""] + [f"RMSE {rmse[a]:.3f} m" for a in algos]

    fig, axes = plt.subplots(2, 3, figsize=(16.5, 11.4))
    im = depth_montage(fig, axes, depths, titles, sublabels=subs)
    cb = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.82, pad=0.02,
                      location="right")
    cb.set_label("Depth (m)")
    fig.suptitle("S2 — single HR target at 4.75 m, wall at 28.2 m", fontsize=24, y=0.97)

    save(fig, "fig6-03_s2_depth_matrix")
    plt.close(fig)
    print("  " + "  ".join(f"{a}={rmse[a]:.3f}" for a in algos))


if __name__ == "__main__":
    main()
