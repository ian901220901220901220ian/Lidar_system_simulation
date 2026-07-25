# -*- coding: utf-8 -*-
"""fig5-11: bloom check (credibility core).

Two scenes with IDENTICAL geometry (one box at z=5 m, same size) that differ ONLY in
material: a normal diffuse box (rho 0.40) vs an HR retro box. Forward-model each, take
the B1 strongest-echo depth. The normal box images cleanly; the HR box pile-ups (reads
too near) and blooms a ghost halo onto the far wall. => the simulator produces glare
ONLY for HR material, never for a normal object -> glare is not hand-injected.

Run:  .venv-figs/Scripts/python.exe plots/fig5_11_bloom_check.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.scene import Scene, make_box
from simulator.scenes import _background, _size_for_px, MEDIUM, HR_SIGN
from simulator.histogram import Simulator
from evaluation.runner import SceneData, run_algorithm
from plots.ch5_style import set_ch5_style

DEPTH_VMIN, DEPTH_VMAX = 0.0, 30.0     # shared with fig5-9 / fig5-14 / Ch.6


def _b1_depth(cfg, material):
    sc = Scene(name='bloomchk', background=_background(cfg))
    w = _size_for_px(cfg, 26, 5.0)
    sc.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[w, w, 0.5], name='obj', **material))
    sim = Simulator(cfg, OPTICS_CONFIG)
    rng = np.random.RandomState(cfg['random_seed'])
    res = sim.run(sc, rng=rng, with_ground_truth=True, return_clean=False)
    sd = SceneData(name='bloomchk', histogram=res.histogram,
                   ground_truth=res.ground_truth, config=cfg)
    b1 = run_algorithm('b1', sd)
    depth = np.where(b1.valid_mask, b1.depth_map, np.nan)
    return depth, res.ground_truth.true_distance


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    normal_depth, gt_d = _b1_depth(cfg, MEDIUM)
    hr_depth, _ = _b1_depth(cfg, HR_SIGN)

    fig, axes = plt.subplots(1, 3, figsize=(16.5, 6.2))
    kw = dict(cmap='viridis', vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)
    titles = ['(a) Ground truth', '(b) Normal ρ', '(c) High reflectivity']
    for ax, data, title in zip(axes, [gt_d, normal_depth, hr_depth], titles):
        im = ax.imshow(data, **kw)
        ax.set_title(title, fontsize=24, pad=10)
        ax.set_xticks([]); ax.set_yticks([])

    # annotate the ghost halo on panel (c)
    H, W = hr_depth.shape
    axes[2].annotate('glare halo', xy=(0.30 * W, 0.36 * H), xytext=(0.02 * W, 0.06 * H),
                     fontsize=19, color='white', fontweight='bold',
                     arrowprops=dict(arrowstyle='->', color='white', lw=2.4))

    cb = fig.colorbar(im, ax=axes.tolist(), shrink=0.82, pad=0.02, location='right')
    cb.set_label('Depth (m)')

    out_png = os.path.normpath(os.path.join(
        os.path.dirname(__file__), '..', 'figures', 'fig5-11_bloom_check.png'))
    fig.savefig(out_png, bbox_inches='tight')
    fig.savefig(out_png[:-4] + '.pdf', bbox_inches='tight')
    plt.close(fig)
    print(f'saved -> {out_png}')
    gh = np.nanmean(np.abs(hr_depth - gt_d))
    gn = np.nanmean(np.abs(normal_depth - gt_d))
    print(f'  mean |depth-GT|: normal={gn:.3f} m   HR={gh:.3f} m')


if __name__ == '__main__':
    main()
