# -*- coding: utf-8 -*-
"""Figure 6-14: what the glare suppression actually removes, scene by scene.

Four glare scenes, one row each: ground truth, the platform's own read-out (B1, the
strongest centre-of-mass echo the prototype reports today), OURS, and a map of what
changed.

The fourth column separates two error populations that a plain ghost count conflates:

  * GLARE ghosts -- pixels whose true surface is the background but whose depth was
    pulled forward by the bright target's halo. These are what the algorithm exists to
    remove, and it removes ~90% of them.
  * range walk ON the target itself -- the bright surface reads ~0.6 m near because of
    pile-up in the TDC. It is identical under B1 and OURS (same pixels, same error), so
    it is a property of the front end, not something an echo-selection stage can fix.
    Colouring it separately keeps the headline number honest in both directions.

    python -m plots.fig6_14_glare_removal
"""

import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from evaluation.metrics import GHOST_THR_M, background_recall
from evaluation.runner import build_scene_data, run_algorithm
from plots.ch5_style import plt
from plots.ch6_common import DEPTH_CMAP, DEPTH_VMAX, DEPTH_VMIN, save, set_ch5_style

SCENES = [
    ("s2_single_hr",    "S2  single HR target"),
    ("s3_multi_object", "S3  multi-object"),
    ("s5_rot0",         "S5  lateral stripes"),
    ("s6_range_res",    "S6  stacked fore/back"),
]

CHANGE = ListedColormap(["#f0f0f0",   # 0 correct under both
                         "#009E73",   # 1 glare ghost removed by OURS
                         "#D55E00",   # 2 glare ghost still wrong
                         "#CC79A7",   # 3 broken by OURS
                         "#9ecae1"])  # 4 range walk on the target (both, not glare)


def _rmse(depth, truth):
    return float(np.sqrt(np.nanmean((depth - truth) ** 2)))


def classify(b1_depth, ours_depth, gt):
    """Per-pixel outcome map plus the glare-only ghost tally."""
    truth = gt.true_distance
    on_target = gt.object_id > 0                      # true surface is the object
    wrong_b1 = np.abs(b1_depth - truth) > GHOST_THR_M
    wrong_ours = np.abs(ours_depth - truth) > GHOST_THR_M

    both = wrong_b1 & wrong_ours
    code = np.zeros(truth.shape)
    code[wrong_b1 & ~wrong_ours] = 1
    code[both & ~on_target] = 2
    code[~wrong_b1 & wrong_ours] = 3
    code[both & on_target] = 4

    glare_b1 = int((wrong_b1 & ~on_target).sum())     # ghosts caused by the halo
    glare_ours = int((wrong_ours & ~on_target).sum())
    return code, glare_b1, glare_ours


def build():
    set_ch5_style()
    n = len(SCENES)
    fig, axes = plt.subplots(n, 4, figsize=(18.5, 4.7 * n), facecolor="white")

    im_depth = None
    for r, (scene, label) in enumerate(SCENES):
        sd = build_scene_data(scene)
        gt = sd.ground_truth
        truth = gt.true_distance
        b1 = run_algorithm("b1", sd)
        ours = run_algorithm("ours", sd)
        code, glare_b1, glare_ours = classify(b1.depth_map, ours.depth_map, gt)

        # Same definition the benchmark CSV uses: candidates are the halo pixels B1 got
        # wrong, so B1 scores 0 against itself by construction. Calling it without the
        # baseline gives a different (looser) number that would not match benchmark.csv.
        def recall(res):
            return background_recall(res, gt, baseline_depth=b1.depth_map)

        panels = [
            (truth, "Ground truth", ""),
            (b1.depth_map, "B1  (platform read-out)",
             f"RMSE {_rmse(b1.depth_map, truth):.2f} m\n"
             f"glare ghosts {glare_b1} px · recall {recall(b1):.2f}"),
            (ours.depth_map, "OURS  (glare suppressed)",
             f"RMSE {_rmse(ours.depth_map, truth):.2f} m\n"
             f"glare ghosts {glare_ours} px · recall {recall(ours):.2f}"),
        ]

        for c, (d, title, sub) in enumerate(panels):
            ax = axes[r, c]
            im_depth = ax.imshow(d, cmap=DEPTH_CMAP, vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)
            if r == 0:
                ax.set_title(title, fontsize=19, pad=10)
            if sub:
                ax.set_xlabel(sub, fontsize=14.5, labelpad=6, linespacing=1.4)
            ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)

        ax = axes[r, 3]
        ax.imshow(code, cmap=CHANGE, vmin=-0.5, vmax=4.5, interpolation="nearest")
        if r == 0:
            ax.set_title("What OURS removed", fontsize=19, pad=10)
        removed = 100.0 * (glare_b1 - glare_ours) / max(glare_b1, 1)
        ax.set_xlabel(f"glare ghosts {glare_b1} $\\rightarrow$ {glare_ours} px\n"
                      f"{removed:.0f}% removed", fontsize=14.5, labelpad=6, linespacing=1.4)
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)

        axes[r, 0].set_ylabel(label, fontsize=19, labelpad=12)

    fig.subplots_adjust(left=0.055, right=0.885, top=0.945, bottom=0.105,
                        wspace=0.16, hspace=0.32)

    cax = fig.add_axes([0.905, 0.42, 0.013, 0.45])
    cb = fig.colorbar(im_depth, cax=cax)
    cb.set_label("Depth (m)", fontsize=18)
    cb.ax.tick_params(labelsize=15)

    handles = [Patch(facecolor="#009E73", label="glare ghost removed"),
               Patch(facecolor="#D55E00", label="glare ghost remaining"),
               Patch(facecolor="#CC79A7", label="broken by OURS"),
               Patch(facecolor="#9ecae1", label="range walk on target (front end, not glare)"),
               Patch(facecolor="#f0f0f0", edgecolor="#999999", label="correct under both")]
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False,
               fontsize=13.5, bbox_to_anchor=(0.5, 0.012), columnspacing=1.4,
               handlelength=1.6)

    fig.suptitle("Glare suppression: ghost pixels (|error| > 0.5 m) before and after OURS",
                 fontsize=22, y=0.985)
    save(fig, "fig6-14_glare_removal")
    plt.close(fig)


if __name__ == "__main__":
    build()
