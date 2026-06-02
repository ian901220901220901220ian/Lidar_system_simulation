# -*- coding: utf-8 -*-
"""
tune_oscfar_alpha.py - ROC-style tuning of the B2 OS-CFAR threshold multiplier alpha.

CLAUDE.md 5.2 ships alpha=4.0 as an INITIAL value "to be ROC-tuned". At alpha=4 the
threshold (alpha * 3N/4-order-statistic) sits far above the wall echo for this
simulator's SNR, so B2 detects almost nothing (valid_fraction ~0.09) and the
cross-algorithm common-valid mask collapses. This sweep picks an alpha that gives B2
sensible coverage of the illuminated region (wall + HR objects) while still being a
genuine adaptive detector.

Reported per alpha (B2):
  valid_all     fraction of ALL pixels with a detection
  valid_central fraction of the CENTRAL illuminated region detected (beam>0.1; dim
                edges are low-SNR and legitimately missed by every algorithm)
  rmse_central  depth RMSE over detected central pixels (m)

Pick the smallest alpha that detects ~all of the central region (valid_central ~1)
without the threshold collapsing onto noise (rmse should stay sane). Run:
    python -m tools.tune_oscfar_alpha
"""
from __future__ import annotations

import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, ALGORITHM_CONFIG
from simulator.histogram import Simulator
from simulator.scenes import s1_flat_background, s2_single_hr
from simulator.geometry import horizontal_beam_profile
from algorithms.b2_oscfar import B2OsCfar
from evaluation import metrics as M

ALPHAS = [1.1, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 4.0]


def _central_mask(config, beam_thr=0.1):
    beam = horizontal_beam_profile(config)
    return (beam > beam_thr)[None, :] & np.ones((config['H'], 1), bool)


def main():
    C = SYSTEM_CONFIG
    sim = Simulator(C, OPTICS_CONFIG)
    central = _central_mask(C)
    scenes = {"s1_flat": s1_flat_background(C), "s2_single_hr": s2_single_hr(C)}
    built = {name: sim.run(sc, with_ground_truth=True) for name, sc in scenes.items()}

    for name, res in built.items():
        gt = res.ground_truth
        print(f"\n=== {name} (central px = {int(central.sum())}) ===")
        print(f"  {'alpha':>6s} {'valid_all':>10s} {'valid_central':>14s} {'rmse_central(m)':>16s}")
        for a in ALPHAS:
            ALGORITHM_CONFIG['oscfar']['alpha'] = a
            fr = B2OsCfar().run(res.histogram, C)
            valid_all = float(fr.valid_mask.mean())
            cen = fr.valid_mask & central
            valid_central = float(cen.sum() / central.sum())
            rmse_cen = M.depth_rmse(fr, gt, region_mask=central)
            print(f"  {a:>6.2f} {valid_all:>10.3f} {valid_central:>14.3f} {rmse_cen:>16.3f}")

    ALGORITHM_CONFIG['oscfar']['alpha'] = 4.0  # restore default in-process


if __name__ == "__main__":
    main()
