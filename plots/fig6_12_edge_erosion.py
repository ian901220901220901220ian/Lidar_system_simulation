# -*- coding: utf-8 -*-
"""fig 6.12 - edge erosion: the price every per-pixel recovery method pays.

Fig 6.1 showed the PSF puts a fake background echo inside the object, strongest right at
the boundary (~43% of a clean wall at the edge column). A recovery rule that trusts a
surviving background echo will therefore, on a thin rim of object pixels, believe the
object is not there and report the wall 23 m further away. In an automotive setting that
is the failure direction that matters: an obstacle partially dissolved into the
background, not a spurious obstacle.

Erosion is defined here as a GT-object pixel reported within 0.75 m (MATCH_TOL_M) of the
background wall. Measured over S2 / S3 / S6:

    OURS   1.01 / 0.22 / 0.87 %      B3   1.71 / 0.68 / 1.27 %
    B1     0    / 0    / 0    %      B4   0    / 0.19 / 0    %

B1 scores zero because it has no recovery mechanism at all, and B4 nearly zero because a
CNN decides from a spatial neighbourhood rather than from one pixel's echo -- so erosion
is not a defect of these two methods but the cost of the per-pixel recovery the other two
perform. B3 erodes about twice as much as OURS.

Run:  python plots/fig6_12_edge_erosion.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from evaluation.metrics import MATCH_TOL_M
from plots.ch6_common import (DEPTH_CMAP, DEPTH_VMAX, DEPTH_VMIN, C, save,
                              set_ch5_style)

SCENE = "s2_single_hr"
ALGOS = ["ours", "b3"]


def eroded_mask(result, gt, wall):
    """GT-object pixels the algorithm reports at (near) the background distance."""
    obj = gt.object_id > 0
    return (obj & result.valid_mask
            & (np.abs(result.depth_map - wall) <= MATCH_TOL_M)
            & (np.abs(gt.true_distance - wall) > MATCH_TOL_M))


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    from evaluation.runner import build_scene_data, run_algorithm

    sd = build_scene_data(SCENE)
    gt = sd.ground_truth
    wall = float(np.nanmax(gt.true_distance))
    obj = gt.object_id > 0

    results = {a: run_algorithm(a, sd) for a in ALGOS}
    masks = {a: eroded_mask(results[a], gt, wall) for a in ALGOS}
    pct = {a: 100.0 * masks[a].sum() / obj.sum() for a in ALGOS}

    # crop around the object's top-left corner, with margin so the wall is visible
    rows, cols = np.where(obj)
    r0, c0 = rows.min(), cols.min()
    m = 12
    rs = slice(max(0, r0 - m), min(gt.object_id.shape[0], r0 + 3 * m))
    cs = slice(max(0, c0 - m), min(gt.object_id.shape[1], c0 + 3 * m))

    fig, axes = plt.subplots(1, 4, figsize=(23, 6.6))
    kw = dict(cmap=DEPTH_CMAP, vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)

    # (a) full frame for context
    ours_full = np.where(results["ours"].valid_mask, results["ours"].depth_map, np.nan)
    im = axes[0].imshow(ours_full, **kw)
    axes[0].add_patch(Rectangle((cs.start, rs.start), cs.stop - cs.start,
                                rs.stop - rs.start, ec="red", fc="none", lw=3.0))
    axes[0].set_title("(a) OURS, full frame", fontsize=22, pad=10)

    # (b) GT crop
    axes[1].imshow(gt.true_distance[rs, cs], **kw)
    axes[1].set_title("(b) Ground truth", fontsize=22, pad=10)

    # (c)(d) the two per-pixel recovery methods, eroded pixels marked
    for ax, a, tag in zip(axes[2:], ALGOS, ["(c)", "(d)"]):
        d = np.where(results[a].valid_mask, results[a].depth_map, np.nan)
        ax.imshow(d[rs, cs], **kw)
        ys, xs = np.where(masks[a][rs, cs])
        ax.scatter(xs, ys, s=42, facecolors="none", edgecolors="red", linewidths=2.0)
        ax.set_title(f"{tag} {a.upper()}: eroded {pct[a]:.2f}%", fontsize=21, pad=10)

    for ax in axes:
        ax.set_xticks([]); ax.set_yticks([])
        ax.grid(False)

    cb = fig.colorbar(im, ax=axes.tolist(), shrink=0.85, pad=0.015, location="right")
    cb.set_label("Depth (m)")
    fig.suptitle("Object pixels dissolved into the background (red circles): "
                 "the loss concentrates at the CORNERS, where the 2-D PSF leaks in "
                 "from two sides", fontsize=21, y=0.99)

    save(fig, "fig6-12_edge_erosion")
    plt.close(fig)
    for a in ALGOS:
        print(f"  {a:5s} eroded {int(masks[a].sum()):4d} / {int(obj.sum())} object px "
              f"= {pct[a]:.2f}%")


if __name__ == "__main__":
    main()
