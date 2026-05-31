# -*- coding: utf-8 -*-
"""
inspect_blooming.py - Diagnose the "concentric rings" in imaging and blooming directionality.

Answers two questions:
  1. Are the rings "background 15/cos(theta) radial geometry + bin quantization" or
     "isotropic blooming"?
  2. Under the line-scan assumption blooming should be horizontal (x) only, not vertical
     (y) -> verify it.

Uses the clean-expected (no Poisson noise) argmax to avoid noise confounds.
Usage: python -m tools.inspect_blooming
"""

import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, meter_to_bin, bin_to_meter
from simulator.scenes import s2_single_hr
from simulator.histogram import Simulator


def main():
    cfg = SYSTEM_CONFIG
    H, W = cfg['H'], cfg['W']
    sim = Simulator(cfg, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(cfg), with_ground_truth=True)

    expected = res.expected                      # (H,W,T) clean, no Poisson
    argmax_bin = expected.argmax(axis=-1)        # (H,W)
    gt = res.ground_truth
    gt_bin = meter_to_bin(gt.true_distance)      # continuous true bin
    box = gt.object_id == 1                       # HR box pixels
    mixed = gt.is_mixed_pixel                     # geometric edge pixels (sub-ray clips box)

    rows = np.where(box.any(axis=1))[0]
    cols = np.where(box.any(axis=0))[0]
    r0, r1, c0, c1 = rows.min(), rows.max(), cols.min(), cols.max()
    cy, cx = (r0 + r1) // 2, (c0 + c1) // 2
    print(f"[inspect_blooming]")
    print(f"  box rows [{r0},{r1}] cols [{c0},{c1}] center ({cy},{cx}), mixed-px={int(mixed.sum())}")

    # ---- Q1: rings = geometry (1/cos) + bin quantization? ----
    # pure background = not box, not mixed edge, not the box's own row band (horizontal bloom lives there)
    pure_bg = (~box) & (~mixed)
    pure_bg[r0:r1 + 1, :] = False
    diff = argmax_bin[pure_bg] - gt_bin[pure_bg]
    adiff = np.abs(diff)
    n_outlier = int((adiff > 2).sum())
    p999 = np.percentile(adiff, 99.9)
    print(f"\n  [Q1] pure-bg argmax_bin vs geometric gt_bin:")
    print(f"       mean={diff.mean():+.2f} std={diff.std():.2f} max|diff|={adiff.max():.2f} bin")
    print(f"       |diff|>2 outliers = {n_outlier} / {diff.size} ({100*n_outlier/diff.size:.3f}%), "
          f"99.9th pct = {p999:.2f} bin")
    print(f"       -> bulk near 0 (+-1 quantization) => rings are geometry (1/cos), not blooming")
    mid = H // 2
    x_profile = argmax_bin[mid, cx + 20:cx + 60]
    y_profile = argmax_bin[cy + 20:cy + 60, cx]
    print(f"       radial: +x bins {x_profile[::10]} | +y bins {y_profile[::10]} (similar => radially symmetric)")

    # ---- Q2: blooming directionality, EXCLUDING geometric mixed pixels ----
    # true bloom ghost = background pixel (not box, not mixed) pulled to near distance by HR PSF
    ghost = (argmax_bin < 25) & (~box) & (~mixed)
    horiz = ghost[r0:r1 + 1, :c0].sum() + ghost[r0:r1 + 1, c1 + 1:].sum()
    vert = ghost[:r0, c0:c1 + 1].sum() + ghost[r1 + 1:, c0:c1 + 1].sum()
    print(f"\n  [Q2] HR bloom ghost (argmax<25bin), mixed-pixels EXCLUDED:")
    print(f"       HORIZONTAL ghost px = {horiz}  (expect > 0: line-scan x-bloom)")
    print(f"       VERTICAL   ghost px = {vert}  (expect 0: no y-bloom)")

    # also report including mixed (for contrast)
    ghost_inc = (argmax_bin < 25) & (~box)
    v_inc = ghost_inc[:r0, c0:c1 + 1].sum() + ghost_inc[r1 + 1:, c0:c1 + 1].sum()
    print(f"       (vertical incl. mixed edge = {v_inc} px -> the diff is geometric edge, not bloom)")

    # horizontal extent along box center row (excluding mixed)
    row = argmax_bin[cy, :]
    rcols = np.where((np.arange(W) > c1) & (row < 25) & (~mixed[cy]))[0]
    lcols = np.where((np.arange(W) < c0) & (row < 25) & (~mixed[cy]))[0]
    ext_r = (rcols.max() - c1) if len(rcols) else 0
    ext_l = (c0 - lcols.min()) if len(lcols) else 0
    print(f"       horizontal bloom extent (pure bg): left {ext_l}px right {ext_r}px from box edge")

    print(f"\n  CONCLUSION:")
    geom_ok = p999 <= 2  # use the 99.9th percentile, ignoring a few edge outliers
    print(f"   - concentric rings: {'geometry 1/cos + bin quantization (NORMAL)' if geom_ok else 'ANOMALY, check'}")
    print(f"   - y-bloom (mixed excluded): {'NONE (correct, line-scan)' if vert == 0 else f'{vert}px (ANOMALY!)'}")
    print(f"   - x-bloom: {horiz}px present (correct, line-scan horizontal crosstalk)")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    main()
