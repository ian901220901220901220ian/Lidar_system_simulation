# -*- coding: utf-8 -*-
"""fig5-9: ground-truth layers for scene S2 (four panels).

Shows that the ground truth is pure geometry, decoupled from the SPAD noise chain:
  (a) true_distance      - foreground depth (m)
  (b) object_id          - 0 = background, >=1 = objects
  (c) is_glare_affected  - the HR PSF-influenced region (evaluation mask)
  (d) background layer   - layer_distances[...,1], the wall behind every pixel
                           (this is why a 'background recall' metric is even possible)

Depth colour scale is fixed via DEPTH_VMIN/VMAX so (a), (d), fig5-14 and the Ch.6
depth maps all share one scale.

Run:  .venv-figs/Scripts/python.exe plots/fig5_9_ground_truth_layers.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from matplotlib.colors import ListedColormap
from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.histogram import Simulator
from simulator import scenes as S
from plots.ch5_style import set_ch5_style, C

DEPTH_VMIN = 0.0
DEPTH_VMAX = 30.0        # = SYSTEM_CONFIG['max_range_m']; shared with fig5-14 + Ch.6 depth maps


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    scene = S.s2_single_hr(cfg)
    res = sim.run(scene, with_ground_truth=True)
    gt = res.ground_truth

    true_d = np.asarray(gt.true_distance, float)
    obj = np.asarray(gt.object_id, float)
    glare = np.asarray(gt.is_glare_affected, float)
    bg_layer = np.asarray(gt.layer_distances, float)[..., 1]

    fig, axes = plt.subplots(2, 2, figsize=(10.5, 9.2))
    plt.rcParams.update({'axes.grid': False})

    def panel(ax, data, tag, title, **imkw):
        im = ax.imshow(data, **imkw)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(title, fontsize=20, pad=8)
        ax.text(0.03, 0.97, tag, transform=ax.transAxes, va='top', ha='left',
                fontsize=24, fontweight='bold', color='white',
                bbox=dict(boxstyle='round,pad=0.2', fc='black', ec='none', alpha=0.6))
        return im

    im_a = panel(axes[0, 0], true_d, '(a)', 'true_distance',
                 cmap='viridis', vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)
    fig.colorbar(im_a, ax=axes[0, 0], fraction=0.046, pad=0.03, label='depth (m)')

    n_obj = int(obj.max())
    im_b = panel(axes[0, 1], obj, '(b)', 'object_id',
                 cmap='tab10', vmin=0, vmax=9)
    cb = fig.colorbar(im_b, ax=axes[0, 1], fraction=0.046, pad=0.03,
                      ticks=range(0, n_obj + 1))
    cb.set_label('object id')

    panel(axes[1, 0], glare, '(c)', 'is_glare_affected',
          cmap=ListedColormap(['#EDEDED', C['glare']]), vmin=0, vmax=1)

    im_d = panel(axes[1, 1], bg_layer, '(d)', 'background layer',
                 cmap='viridis', vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)
    fig.colorbar(im_d, ax=axes[1, 1], fraction=0.046, pad=0.03, label='depth (m)')

    fig.tight_layout()
    out_png = os.path.normpath(os.path.join(
        os.path.dirname(__file__), '..', 'figures', 'fig5-9_ground_truth_layers.png'))
    fig.savefig(out_png, bbox_inches='tight')
    fig.savefig(out_png[:-4] + '.pdf', bbox_inches='tight')
    plt.close(fig)
    print(f'saved -> {out_png}')
    print(f'  objects={n_obj}  glare px={int(glare.sum())}  '
          f'bg-layer range=[{bg_layer.min():.1f},{bg_layer.max():.1f}] m')


if __name__ == '__main__':
    main()
