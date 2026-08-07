# -*- coding: utf-8 -*-
"""
show_glare_mask.py - Calibrate and check the GT glare mask against reality.

is_glare_affected used to be the HR-material mask dilated by 3*psf_sigma. Two problems
after the bench calibration: it assumes only HR surfaces bloom (the black target
disproved that), and at the calibrated sigma the dilation is a flat +-21 px whatever the
target's brightness. It is now a contamination ratio computed from the rendered light
itself (spad_model.bloom_contamination), so its extent follows the source.

There is still a threshold to choose, and it should not be picked by taste. The mask
exists to say which pixels glare can corrupt, so it is scored against where B1 -- the
platform with glare suppression off -- actually reports the wrong depth: how much of
that region the mask covers, and how much it claims beyond it.

Run:  python -m tools.show_glare_mask
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from scipy.ndimage import binary_dilation

from algorithms.b1_strongest import B1StrongestEcho
from config import OPTICS_CONFIG, SYSTEM_CONFIG, get_debug_dir
from simulator.geometry import raycast_scene
from simulator.ground_truth import hr_pixel_mask
from simulator.histogram import Simulator
from simulator.optics import compute_received_photons
from simulator.scenes import (s2_single_hr, s3_multi_object, s5_lateral_resolution,
                              s6_range_resolution)
from simulator.spad_model import bloom_contamination

FRACS = [0.02, 0.05, 0.10, 0.20, 0.30, 0.50]
TOL_M = 1.0


def _old_mask(scene, rc, cfg):
    hx = int(np.ceil(3 * cfg['psf_sigma_x_px']))
    hy = int(np.ceil(3 * cfg['psf_sigma_y_px']))
    return binary_dilation(hr_pixel_mask(scene, rc),
                           structure=np.ones((2 * hy + 1, 2 * hx + 1), dtype=bool))


def _score(mask, corrupt, bg):
    """Coverage of the genuinely corrupted region, and how much is claimed beyond it."""
    m, c = mask & bg, corrupt & bg
    return (float((m & c).sum() / max(c.sum(), 1)),      # recall of the corrupted region
            float((m & ~c).sum() / max(m.sum(), 1)))     # share of the mask that is not corrupted


def main():
    cfg = dict(SYSTEM_CONFIG)
    scenes = [("S2", s2_single_hr), ("S3", s3_multi_object),
              ("S5", lambda c: s5_lateral_resolution(c, 5.0, 10)),
              ("S6", lambda c: s6_range_resolution(c, 1.0))]

    data = []
    for name, fn in scenes:
        sc = fn(cfg)
        res = Simulator(cfg, OPTICS_CONFIG).run(sc, rng=np.random.RandomState(cfg['random_seed']))
        gt = res.ground_truth
        b1 = B1StrongestEcho().run(res.histogram, cfg)
        bg = gt.object_id == 0
        corrupt = bg & (np.abs(b1.depth_map - gt.true_distance) > TOL_M)
        rc = raycast_scene(sc, cfg)
        recv = compute_received_photons(rc, sc, cfg, OPTICS_CONFIG)
        data.append({"name": name, "scene": sc, "rc": rc, "gt": gt, "bg": bg,
                     "corrupt": corrupt, "cont": bloom_contamination(rc, recv, cfg),
                     "old": _old_mask(sc, rc, cfg)})

    print(f"{'':>6} {'mask':>22} {'covers corrupted':>17} {'not corrupted':>15} {'px':>7}")
    for d in data:
        cov, spur = _score(d["old"], d["corrupt"], d["bg"])
        print(f"{d['name']:>6} {'old: HR dilated 3sigma':>22} {cov:>17.2f} {spur:>15.2f} "
              f"{int((d['old'] & d['bg']).sum()):>7}")
        for f in FRACS:
            m = d["cont"] >= f
            cov, spur = _score(m, d["corrupt"], d["bg"])
            print(f"{'':>6} {'new: contamination >= ' + format(f, '.2f'):>22} "
                  f"{cov:>17.2f} {spur:>15.2f} {int((m & d['bg']).sum()):>7}")
        print()

    chosen = cfg['glare_contamination_frac']
    fig, axes = plt.subplots(2, len(data), figsize=(4.6 * len(data), 9.0))
    cm = ListedColormap(['#f2f2f2', '#D55E00', '#0072B2', '#009E73'])
    for k, d in enumerate(data):
        for r, (mask, title) in enumerate([
                (d["old"], "old: HR mask dilated 3$\\sigma$"),
                (d["cont"] >= chosen, f"new: contamination $\\geq$ {chosen:.2f}")]):
            canvas = np.zeros(d["gt"].true_distance.shape)
            canvas[mask & d["bg"] & ~d["corrupt"]] = 1     # claimed but clean
            canvas[d["corrupt"] & ~mask] = 2               # corrupted but missed
            canvas[mask & d["corrupt"]] = 3                # correctly covered
            canvas[d["gt"].object_id != 0] = 0
            ax = axes[r, k]
            ax.imshow(canvas, cmap=cm, vmin=0, vmax=3, interpolation='nearest')
            cov, spur = _score(mask, d["corrupt"], d["bg"])
            ax.set_title(f"{d['name']}  {title}\ncovers {cov:.0%}, spurious {spur:.0%}",
                         fontsize=11)
            ax.set_xticks([]); ax.set_yticks([])
    for c, lab in [('#009E73', 'corrupted and covered'), ('#0072B2', 'corrupted but missed'),
                   ('#D55E00', 'claimed but actually clean')]:
        axes[0, 0].plot([], [], 's', color=c, ms=11, label=lab)
    axes[0, 0].legend(fontsize=9, loc='lower left')
    fig.suptitle("GT glare mask vs where B1 actually goes wrong", fontsize=14)
    fig.tight_layout()
    out = os.path.join(get_debug_dir("compare"), "glare_mask_calibration.png")
    fig.savefig(out, dpi=130, bbox_inches='tight'); plt.close(fig)
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
