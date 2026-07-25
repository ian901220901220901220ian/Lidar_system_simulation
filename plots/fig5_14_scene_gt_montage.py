# -*- coding: utf-8 -*-
"""fig5-14: ground-truth depth montage for the six benchmark scenes (S1-S6).

One viridis scale shared with fig5-9 and the Ch.6 depth maps (DEPTH_VMIN/VMAX), so GT
and corrected depth are directly comparable across chapters. S4 (ambient sweep) reuses
the S2 geometry, so its GT depth is identical to S2.

Run:  .venv-figs/Scripts/python.exe plots/fig5_14_scene_gt_montage.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.histogram import Simulator
from simulator import scenes as S
from plots.ch5_style import set_ch5_style

DEPTH_VMIN, DEPTH_VMAX = 0.0, 30.0     # shared with fig5-9 / Ch.6 depth maps


def _gt_depth(sim, scene):
    res = sim.run(scene, rng=np.random.RandomState(SYSTEM_CONFIG['random_seed']),
                  with_ground_truth=True)
    return np.asarray(res.ground_truth.true_distance, float)


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    panels = [
        ('S1  Flat',        S.s1_flat_background(cfg)),
        ('S2  Single HR',   S.s2_single_hr(cfg)),
        ('S3  Multi-obj',   S.s3_multi_object(cfg)),
        ('S4  Ambient',     S.s2_single_hr(cfg)),                       # = S2 geometry
        ('S5  Lateral',     S.s5_lateral_resolution(cfg, 5.0, 20.0, 0.0)),
        ('S6  Range',       S.s6_range_resolution(cfg, 2.0)),
    ]

    fig, axes = plt.subplots(2, 3, figsize=(15.5, 9.4))
    plt.rcParams.update({'axes.grid': False})
    im = None
    for ax, (tag, scene) in zip(axes.ravel(), panels):
        depth = _gt_depth(sim, scene)
        im = ax.imshow(depth, cmap='viridis', vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)
        ax.set_xticks([]); ax.set_yticks([])
        ax.text(0.035, 0.965, tag, transform=ax.transAxes, va='top', ha='left',
                fontsize=23, fontweight='bold', color='white',
                bbox=dict(boxstyle='round,pad=0.25', fc='black', ec='none', alpha=0.55))

    fig.subplots_adjust(left=0.02, right=0.90, top=0.98, bottom=0.02,
                        wspace=0.06, hspace=0.06)
    cax = fig.add_axes([0.915, 0.10, 0.022, 0.80])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label('Depth (m)')

    out_png = os.path.normpath(os.path.join(
        os.path.dirname(__file__), '..', 'figures', 'fig5-14_scene_gt_montage.png'))
    fig.savefig(out_png, bbox_inches='tight')
    fig.savefig(out_png[:-4] + '.pdf', bbox_inches='tight')
    plt.close(fig)
    print(f'saved -> {out_png}')


if __name__ == '__main__':
    main()
