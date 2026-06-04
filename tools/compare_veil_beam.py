# -*- coding: utf-8 -*-
"""
compare_veil_beam.py - Answer two questions on S2, with a comparison figure:

  Q1: does the veiling layer actually change the depth map / point cloud?
      -> compare veil OFF vs veil ON at the SAME beam.
  Q2: is OURS under-recovering the HR halo because the laser is non-uniform?
      -> compare gaussian beam vs uniform beam.

2x2 experiment (beam: gaussian/uniform  x  veil: off/on) on S2. For B1 and OURS we
report halo background-recall + glare pixel count, and we render OURS depth maps and a
veil-induced depth difference (veil_on - veil_off) so the change is visible, not asserted.

Run:  python -m tools.compare_veil_beam
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
from simulator.scenes import s2_single_hr
from simulator.histogram import Simulator
from algorithms.b1_strongest import B1StrongestEcho
from algorithms.ours import OursAdaptiveGlare


def _cfg(beam_uniform, veil_on):
    c = dict(SYSTEM_CONFIG)
    c['beam_uniform'] = beam_uniform
    c['veil_fraction'] = SYSTEM_CONFIG['veil_fraction'] if veil_on else 0.0
    return c


def _run(c):
    sim = Simulator(c, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(c), with_ground_truth=True)
    b1 = B1StrongestEcho().run(res.histogram, c)
    ours = OursAdaptiveGlare().run(res.histogram, c)
    return res, b1, ours


def _halo_mask(gt):
    """Background pixels inside the HR blooming/glare region (where recovery matters)."""
    return gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel)


def _recall(fr, gt, halo, tol_m=1.0):
    """Fraction of halo pixels recovered to the (background) truth within tol."""
    m = halo & np.isfinite(gt.true_distance) & np.isfinite(fr.depth_map)
    if not m.any():
        return float('nan')
    return float((np.abs(fr.depth_map[m] - gt.true_distance[m]) < tol_m).mean())


def main():
    combos = [(False, 'gaussian'), (True, 'uniform')]
    veils = [(False, 'veil OFF'), (True, 'veil ON')]

    # collect results keyed by (beam_label, veil_label)
    R = {}
    print("S2 single-HR | OURS halo background-recall + glare pixels")
    print(f"{'beam':10s} {'veil':9s} {'recall_OURS':>12s} {'recall_B1':>10s} "
          f"{'glare_px':>9s} {'halo_px':>8s}")
    for bu, blabel in combos:
        for vo, vlabel in veils:
            res, b1, ours = _run(_cfg(bu, vo))
            gt = res.ground_truth
            halo = _halo_mask(gt)
            R[(blabel, vlabel)] = dict(res=res, b1=b1, ours=ours, gt=gt, halo=halo)
            print(f"{blabel:10s} {vlabel:9s} {_recall(ours, gt, halo):12.3f} "
                  f"{_recall(b1, gt, halo):10.3f} {int(ours.glare_flag.sum()):9d} "
                  f"{int(halo.sum()):8d}")

    # ---- Q1: veil-induced depth change (uniform beam, OURS) ----
    on = R[('uniform', 'veil ON')]
    off = R[('uniform', 'veil OFF')]
    d_on = on['ours'].depth_map
    d_off = off['ours'].depth_map
    finite = np.isfinite(d_on) & np.isfinite(d_off)
    diff = np.where(finite, d_on - d_off, np.nan)
    n_changed = int((np.abs(diff[finite]) > 0.5).sum())
    print(f"\n[Q1] veil ON vs OFF (uniform beam, OURS): "
          f"{n_changed} pixels changed depth by >0.5 m "
          f"(max |diff|={np.nanmax(np.abs(diff)):.2f} m)")

    # ---- figure: OURS depth for the 4 combos + veil-diff + B1 baseline ----
    debug_dir = get_debug_dir("compare")
    fig, ax = plt.subplots(2, 3, figsize=(16, 9))
    panels = [
        (R[('gaussian', 'veil OFF')]['ours'].depth_map, "OURS depth | gaussian, veil OFF"),
        (R[('gaussian', 'veil ON')]['ours'].depth_map, "OURS depth | gaussian, veil ON"),
        (R[('gaussian', 'veil ON')]['ours'].glare_flag.astype(float),
         "OURS glare_flag | gaussian (note dim-edge dropout)"),
        (R[('uniform', 'veil OFF')]['ours'].depth_map, "OURS depth | UNIFORM, veil OFF"),
        (R[('uniform', 'veil ON')]['ours'].depth_map, "OURS depth | UNIFORM, veil ON"),
        (R[('uniform', 'veil ON')]['ours'].glare_flag.astype(float),
         "OURS glare_flag | UNIFORM (full halo)"),
    ]
    for a, (data, title) in zip(ax.ravel(), panels):
        cmap = "hot" if "glare_flag" in title else "viridis"
        im = a.imshow(data, cmap=cmap)
        a.set_title(title, fontsize=10)
        fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)
    out = os.path.join(debug_dir, "compare_veil_beam_ours.png")
    plt.tight_layout(); plt.savefig(out, dpi=110, bbox_inches="tight"); plt.close(fig)
    print(f"  saved -> {out}")

    # ---- figure: veil-induced depth difference (the direct Q1 answer) ----
    fig, a = plt.subplots(1, 1, figsize=(7, 6))
    im = a.imshow(diff, cmap="RdBu_r", vmin=-25, vmax=25)
    a.set_title(f"OURS depth diff (veil ON - OFF), uniform beam\n"
                f"{n_changed} px changed >0.5 m")
    fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)
    out2 = os.path.join(debug_dir, "compare_veil_depth_diff.png")
    plt.tight_layout(); plt.savefig(out2, dpi=110, bbox_inches="tight"); plt.close(fig)
    print(f"  saved -> {out2}")


if __name__ == "__main__":
    main()
