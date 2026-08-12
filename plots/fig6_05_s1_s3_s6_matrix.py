# -*- coding: utf-8 -*-
"""fig 6.5 - S1 / S3 / S6 depth maps: sanity, complexity, and stacking in one view.

S1 (flat wall, no glare) is the control: every method must agree, and does -- so any
difference later in the chapter is attributable to glare, not to the methods disagreeing
about an easy scene. S3 adds three targets at three ranges. S6 stacks two HR boxes 1 m
apart, where mIoU drops for everyone for a reason that is NOT a resolution failure (the
depth-layer assignment straddles the tolerance; see section 6.x and STATUS section 2).

Depth RMSE under each panel comes from results/benchmark.csv.

Run:  python plots/fig6_05_s1_s3_s6_matrix.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from plots.ch6_common import (benchmark_rows, depth_montage, save,
                              scene_depth_panels, set_ch5_style)

SCENES = [("s1_flat", "S1 — flat wall (control)"),
          ("s3_multi_object", "S3 — three targets"),
          ("s6_range_res", "S6 — stacked HR ($\\Delta$1 m)")]


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    rows = benchmark_rows()
    fig, axes = plt.subplots(3, 6, figsize=(27, 14.5))

    im = None
    for r, (scene, label) in enumerate(SCENES):
        titles, depths, algos, _ = scene_depth_panels(scene)
        rmse = {x["algorithm"]: x["depth_rmse"] for x in rows if x["scene"] == scene}
        subs = [""] + [f"{rmse[a]:.3f} m" for a in algos]
        im = depth_montage(fig, axes[r], depths, titles if r == 0 else [""] * 6,
                           sublabels=subs)
        axes[r][0].set_ylabel(label, fontsize=21, labelpad=14)
        # set_ylabel is invisible once the ticks are stripped, so re-enable the spine text
        axes[r][0].axis("on")
        axes[r][0].set_xticks([]); axes[r][0].set_yticks([])

    cb = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.7, pad=0.015,
                      location="right")
    cb.set_label("Depth (m)")
    fig.suptitle("Ground truth and the five algorithms across three scenes "
                 "(RMSE in metres under each panel)", fontsize=25, y=0.955)

    save(fig, "fig6-05_s1_s3_s6_matrix")
    plt.close(fig)


if __name__ == "__main__":
    main()
