# -*- coding: utf-8 -*-
"""
show_forward_model_change.py - The forward model before and after the bench calibration.

Both quantities the hardware actually reports are shown: the per-pixel centre-of-mass
COUNT of the selected echo, and the DEPTH derived from it. Count is where the change
originates -- a wider, ungated PSF spreads a bright target's return much further -- and
depth is where it shows up as a bigger glare halo.

What changed in SYSTEM_CONFIG (docs/CALIBRATION_LOG.md):
    psf_sigma_x_px           1.5  -> 6.97   (9.53 mrad)
    psf_sigma_y_px           0.0  -> 1.39   (1.91 mrad; rows were assumed independent)
    bloom_threshold_photons  30.0 -> 0.0    (one fixed PSF, no tiers)
    blooming gate            HR material -> none

Run:  python -m tools.show_forward_model_change
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from algorithms.b1_strongest import B1StrongestEcho
from config import OPTICS_CONFIG, SYSTEM_CONFIG, get_debug_dir
from simulator.histogram import Simulator
from simulator.scenes import s2_single_hr, s3_multi_object

# digital-twin-v1: narrow PSF, horizontal only, gated to HR material
V1 = dict(psf_sigma_x_px=1.5, psf_sigma_y_px=0.0,
          bloom_threshold_photons=30.0, bloom_material_gate=True)


def _render(cfg):
    """Centre-of-mass count and depth, i.e. the two maps the prototype reports."""
    def one(scene):
        res = Simulator(cfg, OPTICS_CONFIG).run(scene, rng=np.random.RandomState(cfg['random_seed']))
        fr = B1StrongestEcho().run(res.histogram, cfg)
        return fr.intensity_map, fr.depth_map, res.ground_truth
    return one


def _panel_pair(fig, cells, cax, maps, titles, cmap, vmin, vmax, cbar_label, row_label):
    for k in range(2):
        ax = fig.add_subplot(cells[k])
        im = ax.imshow(maps[k], cmap=cmap, vmin=vmin, vmax=vmax, interpolation='nearest')
        ax.set_title(titles[k], fontsize=12)
        ax.set_xticks([]); ax.set_yticks([])
        if k == 0:
            ax.set_ylabel(row_label, fontsize=13)
    cb = fig.colorbar(im, cax=fig.add_subplot(cax))
    cb.set_label(cbar_label, fontsize=11)


def build(scene_name, scene_fn, out_name):
    cfg_v2 = dict(SYSTEM_CONFIG)
    cfg_v1 = dict(SYSTEM_CONFIG); cfg_v1.update(V1)

    c1, d1, gt = _render(cfg_v1)(scene_fn(cfg_v1))
    c2, d2, _ = _render(cfg_v2)(scene_fn(cfg_v2))

    # profile through the row that cuts the brightest object
    row = int(np.argmax((gt.object_id != 0).sum(axis=1)))
    obj_cols = np.where(gt.object_id[row] != 0)[0]

    fig = plt.figure(figsize=(18.5, 9.2))
    gs = fig.add_gridspec(2, 4, width_ratios=[1, 1, 0.05, 1.35], hspace=0.20, wspace=0.16)

    cmax = float(np.percentile(np.concatenate([c1.ravel(), c2.ravel()]), 99.5))
    _panel_pair(fig, [gs[0, 0], gs[0, 1]], gs[0, 2], [c1, c2],
                ["before  (digital-twin-v1)", "after  (bench-calibrated)"],
                'inferno', 0, cmax, 'CoM count', 'COUNT')
    _panel_pair(fig, [gs[1, 0], gs[1, 1]], gs[1, 2], [d1, d2],
                ["before", "after"], 'viridis', 0, 30, 'depth (m)', 'DEPTH')

    ax = fig.add_subplot(gs[0, 3])
    ax.plot(c1[row], color='#D55E00', lw=2.4, label='before')
    ax.plot(c2[row], color='#009E73', lw=2.4, label='after')
    ax.axvspan(obj_cols.min(), obj_cols.max(), color='grey', alpha=0.22, label='object')
    ax.set_ylabel('CoM count'); ax.set_title(f'profile through row {row}', fontsize=12)
    ax.legend(fontsize=10); ax.grid(alpha=0.3)

    ax = fig.add_subplot(gs[1, 3])
    ax.plot(d1[row], color='#D55E00', lw=2.4, label='before')
    ax.plot(d2[row], color='#009E73', lw=2.4, label='after')
    ax.plot(gt.true_distance[row], color='black', lw=1.8, ls='--', label='ground truth')
    ax.axvspan(obj_cols.min(), obj_cols.max(), color='grey', alpha=0.22)
    ax.set_xlabel('channel'); ax.set_ylabel('depth (m)')
    ax.legend(fontsize=10); ax.grid(alpha=0.3)

    fig.suptitle(f"{scene_name}: forward model before vs after the bench calibration",
                 fontsize=15)
    out = os.path.join(get_debug_dir("compare"), out_name)
    fig.savefig(out, dpi=130, bbox_inches='tight'); plt.close(fig)

    # how far the ghost now reaches, measured the same way on both
    def halo_px(depth):
        bg = gt.object_id == 0
        wrong = bg & (np.abs(depth - gt.true_distance) > 1.0)
        return int(wrong.sum())
    print(f"{scene_name}: ghost pixels  before {halo_px(d1):5d}  ->  after {halo_px(d2):5d}"
          f"   |  peak CoM count  before {c1.max():.0f}  ->  after {c2.max():.0f}")
    print(f"  saved -> {out}")


def main():
    build("S2 single HR target", s2_single_hr, "forward_model_change_s2.png")
    build("S3 multi-object", s3_multi_object, "forward_model_change_s3.png")


if __name__ == "__main__":
    main()
