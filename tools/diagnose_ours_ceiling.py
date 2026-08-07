# -*- coding: utf-8 -*-
"""
diagnose_ours_ceiling.py - Where OURS's remaining error actually comes from.

Two things look alarming in the S1-S6 numbers and neither means what it looks like:

  1. "RMSE is huge" -- on S2 the object sits at 4.75 m and the wall at 28.2 m, so every
     pixel that keeps the glare ghost is wrong by ~23.5 m. RMSE is then essentially
     23.5 * sqrt(failure rate); it measures a classification failure through a very long
     lever arm, not a distributed depth error. On the pixels it gets right OURS is at
     20 cm.

  2. "It fails at long range" -- the unrecovered pixels are NOT the far or dim ones. They
     hug the object edge, where the bloom is strongest. And they are not a physical
     ceiling either: their background echo is still in the histogram, merely dimmed by
     the bloom (mean wall count 1200 against 1426 on clean background). What rejects it
     is cond_B's own threshold, echo_valid_thr = K_sig * floor * cm = 1312, which after
     the forward-model recalibration sits only 8% below the clean wall -- so any bloom
     suppression pushes a perfectly good echo under it. 0% of the failures have lost the
     echo; 91% have it present and rejected. K_sig needs re-sweeping like I_sat did.

Run:  python -m tools.diagnose_ours_ceiling
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from algorithms.b1_strongest import B1StrongestEcho
from algorithms.ours import OursAdaptiveGlare
from config import OPTICS_CONFIG, SYSTEM_CONFIG, bin_to_meter, get_debug_dir
from simulator.histogram import Simulator
from simulator.scenes import s2_single_hr

TOL_M = 1.0


def main():
    cfg = dict(SYSTEM_CONFIG)
    res = Simulator(cfg, OPTICS_CONFIG).run(s2_single_hr(cfg),
                                            rng=np.random.RandomState(cfg['random_seed']))
    gt = res.ground_truth
    b1 = B1StrongestEcho().run(res.histogram, cfg)
    fr = OursAdaptiveGlare().run(res.histogram, cfg)

    bg = gt.object_id == 0
    corrupt = bg & (np.abs(b1.depth_map - gt.true_distance) > TOL_M)   # glare ghost in B1
    failed = bg & (np.abs(fr.depth_map - gt.true_distance) > TOL_M)    # still wrong after OURS
    fixed = corrupt & ~failed

    # distance from the object's horizontal edge
    cols = np.where((gt.object_id != 0).any(axis=0))[0]
    jj = np.tile(np.arange(cfg['W']), (cfg['H'], 1))
    dist = np.where(jj < cols.min(), cols.min() - jj,
                    np.where(jj > cols.max(), jj - cols.max(), 0))

    e = fr.depth_map - gt.true_distance
    print(f"S2: object {np.nanmin(gt.true_distance):.2f} m, wall {np.nanmax(gt.true_distance):.2f} m"
          f"  -> lever arm {np.nanmax(gt.true_distance)-np.nanmin(gt.true_distance):.1f} m")
    print(f"  OURS rmse {np.sqrt((e**2).mean()):.3f} m overall, "
          f"{np.sqrt((e[np.abs(e)<=TOL_M]**2).mean()):.3f} m on the {100*(np.abs(e)<=TOL_M).mean():.1f}% it gets right")
    print(f"  B1 ghosts {corrupt.sum()} px -> OURS fixes {fixed.sum()}, leaves {failed.sum()}")

    fig = plt.figure(figsize=(18, 5.4))

    # --- (a) who is where ---
    ax = fig.add_subplot(1, 3, 1)
    canvas = np.zeros(gt.true_distance.shape)
    canvas[gt.object_id != 0] = 1
    canvas[fixed] = 2
    canvas[failed] = 3
    from matplotlib.colors import ListedColormap
    ax.imshow(canvas, cmap=ListedColormap(['#eeeeee', '#666666', '#009E73', '#D55E00']),
              vmin=0, vmax=3, interpolation='nearest')
    ax.set_title("(a) S2 outcome map", fontsize=12)
    ax.set_xticks([]); ax.set_yticks([])
    for c, lab in [('#666666', 'HR object'), ('#009E73', f'ghost fixed ({fixed.sum()})'),
                   ('#D55E00', f'still wrong ({failed.sum()})')]:
        ax.plot([], [], 's', color=c, ms=12, label=lab)
    ax.legend(fontsize=10, loc='lower right')

    # --- (b) the histograms: failures have no background echo left ---
    ax = fig.add_subplot(1, 3, 2)
    bins = np.arange(cfg['T'])
    h = res.histogram.astype(float)
    for m, c, lab in [(fixed, '#009E73', 'ghost fixed'), (failed, '#D55E00', 'still wrong'),
                      (bg & ~corrupt, '#0072B2', 'clean background')]:
        if m.any():
            ax.plot(bins, h[m].mean(axis=0), color=c, lw=2.6, label=f"{lab}  (n={m.sum()})")
    wall_bin = float(np.nanmax(gt.true_distance)) / (bin_to_meter(1))
    ax.axvline(wall_bin, color='k', ls='--', lw=1.6)
    ax.text(wall_bin - 1, ax.get_ylim()[1] * 0.9, 'true background', ha='right', fontsize=11)
    ax.set_xlabel('TDC bin'); ax.set_ylabel('mean count')
    ax.set_title("(b) mean histogram per outcome", fontsize=12)
    ax.legend(fontsize=10); ax.grid(alpha=0.3)

    # --- (c) recovery vs distance from the object edge ---
    ax = fig.add_subplot(1, 3, 3)
    dmax = int(dist[corrupt].max())
    ds = np.arange(0, dmax + 1)
    rate, has_echo, n = [], [], []
    p2_m = bin_to_meter(fr.extra['peak2_bin'])
    usable = fr.extra['cond_B'] & (np.abs(p2_m - gt.true_distance) < TOL_M)
    for d in ds:
        m = corrupt & (dist == d)
        n.append(int(m.sum()))
        rate.append(float(fixed[m].mean()) if m.any() else np.nan)
        has_echo.append(float(usable[m].mean()) if m.any() else np.nan)
    ax.plot(ds, has_echo, 'o-', color='#0072B2', lw=2.6,
            label='background echo admitted by cond_B')
    ax.plot(ds, rate, 's-', color='#009E73', lw=2.6, label='recovered by OURS')
    ax.set_xlabel('distance from object edge (px)')
    ax.set_ylabel('fraction of glare pixels')
    ax.set_ylim(-0.03, 1.05); ax.grid(alpha=0.3); ax.legend(fontsize=10, loc='lower right')
    ax.set_title("(c) OURS recovers whatever cond_B admits", fontsize=12)

    fig.suptitle("OURS's remaining S2 error: the background echo survives the bloom but "
                 "falls under cond_B's threshold", fontsize=14)
    fig.tight_layout()
    out = os.path.join(get_debug_dir("compare"), "ours_ceiling_diagnosis.png")
    fig.savefig(out, dpi=130, bbox_inches='tight'); plt.close(fig)
    print(f"saved -> {out}")

    print("\n  dist_px  n_glare  bg_echo_present  recovered")
    for d, nn, he, rr in zip(ds, n, has_echo, rate):
        if nn:
            print(f"  {d:7d}  {nn:7d}  {he:15.2f}  {rr:9.2f}")


if __name__ == "__main__":
    main()
