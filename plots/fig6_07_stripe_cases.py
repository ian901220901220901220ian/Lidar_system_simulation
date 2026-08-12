# -*- coding: utf-8 -*-
"""fig 6.7 - T7-T9: what a spatial neighbourhood buys when a single pixel has nothing left.

These three preview types put thin lateral stripes (3-8 px, below 2*sigma_x = 13.9 px) on
the wall, so the PSF floods each stripe from both sides and the per-pixel question "is
there still a background echo here?" no longer has a reliable answer. OURS and B3 both ask
exactly that question, and both break the stripes up. B4 does not: a CNN reads a
neighbourhood, so it can still recognise a thin continuous object whose individual pixels
are each ambiguous.

    mIoU     T7  OURS 0.708 / B3 0.668 / B4 0.940
             T8       0.658 /    0.635 /    0.939
             T9       0.690 /    0.653 /    0.880

That is the concrete form of the learned method's architectural advantage, and it is the
same effect that lets B4 beat the 2-sigma prediction by ~2x in fig 6.9. It is NOT evidence
of a general performance gap: these types are below the resolution limit by construction
(see fig 6.6).

Data: data_preview/ (regenerate with `python -m tools.make_preview_dataset`);
      mIoU values are re-read from results/preview_eval_by_type.csv.
Run:  python plots/fig6_07_stripe_cases.py
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from config import SYSTEM_CONFIG
from plots.ch6_common import (ALGO_LABELS, benchmark_rows, depth_montage, save,
                              set_ch5_style)

# (file prefix, short name, row label, which of the ten scenes to show).
# The sample is chosen for legibility, not for score: T8's scene 00 has a 2 px gap that
# vanishes at print size, so scene 01 (4 px, still far below 2*sigma_x) is used instead.
# The printed mIoU is the ten-scene type average either way.
TYPES = [("T07", "T7", "two HR stripes", 0),
         ("T08", "T8", "two normal", 1),
         ("T09", "T9", "HR + normal", 0)]
ALGOS = ["ours", "b3", "b4"]
PREVIEW_DIR = "data_preview"


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    from evaluation.runner import ALGORITHMS

    rows = benchmark_rows("preview_eval_by_type.csv")
    miou = {(r["scene_type"], r["algorithm"]): r["miou"] for r in rows}

    fig, axes = plt.subplots(3, 4, figsize=(19, 14.6))
    im = None
    for r, (prefix, short, desc, sample) in enumerate(TYPES):
        paths = sorted(glob.glob(os.path.join(PREVIEW_DIR, f"{prefix}*.npz")))
        if not paths:
            raise SystemExit(f"no {prefix}*.npz in {PREVIEW_DIR}/ - "
                             "run `python -m tools.make_preview_dataset` first")
        d = np.load(paths[sample])
        hist = d["histogram"]
        depths = [d["true_distance"]]
        titles = ["Ground truth"] if r == 0 else [""]
        subs = [""]
        for a in ALGOS:
            res = ALGORITHMS[a]().run(hist, SYSTEM_CONFIG)
            depths.append(np.where(res.valid_mask, res.depth_map, np.nan))
            titles.append(ALGO_LABELS[a] if r == 0 else "")
            subs.append(f"mIoU {miou[(short, a)]:.3f}")
        im = depth_montage(fig, axes[r], depths, titles, sublabels=subs)
        axes[r][0].axis("on")
        axes[r][0].set_xticks([]); axes[r][0].set_yticks([])
        axes[r][0].set_ylabel(f"{short} — {desc}", fontsize=20, labelpad=14)

    cb = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.72, pad=0.02,
                      location="right")
    cb.set_label("Depth (m)")
    fig.suptitle("Stripes narrower than 2$\\sigma_x$: the per-pixel methods lose them "
                 "entirely, the CNN keeps them\n"
                 "(mIoU is the 10-scene type average, not this sample)",
                 fontsize=21, y=0.965)

    save(fig, "fig6-07_stripe_cases")
    plt.close(fig)
    for _p, short, _d, _s in TYPES:
        print(f"  {short}: " + "  ".join(f"{a}={miou[(short, a)]:.3f}" for a in ALGOS))


if __name__ == "__main__":
    main()
