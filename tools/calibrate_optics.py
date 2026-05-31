# -*- coding: utf-8 -*-
"""
calibrate_optics.py - Calibrate OPTICS_CONFIG['optics_constant'] (CLAUDE.md 6.2).

Goal: make the "single-target Lambertian" walk error land in the literature 1-3cm
range (Tontini).
Method: fix the geometry (a Lambertian wall), sweep optics_constant, measure the
center pixel's clean-expected CoM depth vs geometric truth (walk error), pick the
value closest to ~2cm.

Usage: python -m tools.calibrate_optics
This is a one-off calibration tool; copy the result into OPTICS_CONFIG['optics_constant'].
"""

import copy
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter, meter_to_bin
from simulator.scene import Scene, Background, make_plane
from simulator.geometry import raycast_scene, make_intrinsics
from simulator.optics import compute_received_photons
from simulator.spad_model import simulate_histogram


def _com_walk_cm(expected_1d, true_dist_m, half=3):
    """CoM over clean-expected peak +-half bins; return walk error (cm)."""
    peak = int(np.argmax(expected_1d))
    a, b = max(0, peak - half), min(len(expected_1d), peak + half + 1)
    w = expected_1d[a:b]
    idx = np.arange(a, b)
    com = (idx * w).sum() / (w.sum() + 1e-9)
    return (bin_to_meter(com) - true_dist_m) * 100.0


def calibrate(target_distance_m=10.0, target_rho_diff=0.5,
              sweep=None, target_walk_cm=2.0):
    """
    Place a Lambertian wall filling the FOV at target_distance_m (pure diffuse),
    sweep optics_constant, return (best_constant, table).
    """
    if sweep is None:
        sweep = [1e-3, 2e-3, 5e-3, 1e-2, 2e-2, 5e-2, 1e-1, 2e-1, 5e-1]

    config = copy.deepcopy(SYSTEM_CONFIG)
    intr = make_intrinsics(config)
    H, W = config['H'], config['W']

    # single-target Lambertian: a wall large enough to fill the FOV (rho_spec=0 -> pure diffuse)
    scene = Scene(name="calib_lambertian",
                  background=Background(z_m=config['max_range_m'] - 1.0, rho_diffuse=0.5, roughness=0.5))
    big = 4.0 * target_distance_m  # ensure it fills the FOV
    scene.add(make_plane(1, center=[0.0, 0.0, target_distance_m],
                         width_x=big, height_y=big,
                         rho_specular=0.0, rho_diffuse=target_rho_diff, roughness=0.5,
                         name="lambertian_wall"))

    rc = raycast_scene(scene, config, intr)
    cy, cx = H // 2, W // 2
    true_dist = rc.nearest_depth_map()[cy, cx]

    print(f"[calibrate_optics] Lambertian wall @ {target_distance_m}m (rho_diff={target_rho_diff}), "
          f"center true_dist={true_dist:.3f}m (bin {meter_to_bin(true_dist):.2f})")
    print(f"  {'optics_const':>14} {'peak_count':>11} {'walk_cm':>9}")

    rows = []
    for oc in sweep:
        opt = dict(OPTICS_CONFIG)
        opt['optics_constant'] = oc
        received = compute_received_photons(rc, scene, config, opt)
        _, expected = simulate_histogram(rc, received, config, return_clean=True)
        e = expected[cy, cx]
        walk = _com_walk_cm(e, true_dist)
        peak = e.max()
        rows.append((oc, peak, walk))
        print(f"  {oc:>14.4g} {peak:>11.1f} {walk:>+9.2f}")

    # pick |walk| closest to target (and peak high enough > 50 to count as detectable)
    valid = [(oc, pk, wk) for (oc, pk, wk) in rows if pk > 50]
    best = min(valid, key=lambda r: abs(abs(r[2]) - target_walk_cm)) if valid else rows[-1]
    print(f"  -> recommended optics_constant = {best[0]:.4g} "
          f"(walk={best[2]:+.2f}cm, peak={best[1]:.0f})")
    return best[0], rows


def walk_at(distance_m, optics_constant, rho_diff=0.5):
    """Place a Lambertian wall at a distance; return center pixel walk error (cm) and peak count."""
    config = copy.deepcopy(SYSTEM_CONFIG)
    intr = make_intrinsics(config)
    H, W = config['H'], config['W']
    scene = Scene(name="calib",
                  background=Background(z_m=config['max_range_m'] - 1.0, rho_diffuse=0.5, roughness=0.5))
    scene.add(make_plane(1, center=[0.0, 0.0, distance_m],
                         width_x=4.0 * distance_m, height_y=4.0 * distance_m,
                         rho_specular=0.0, rho_diffuse=rho_diff, roughness=0.5, name="wall"))
    rc = raycast_scene(scene, config, intr)
    cy, cx = H // 2, W // 2
    true_dist = rc.nearest_depth_map()[cy, cx]
    opt = dict(OPTICS_CONFIG); opt['optics_constant'] = optics_constant
    received = compute_received_photons(rc, scene, config, opt)
    _, expected = simulate_histogram(rc, received, config, return_clean=True)
    return _com_walk_cm(expected[cy, cx], true_dist), expected[cy, cx].max()


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    # background is now at 28m (uses the full histogram) and is the main Lambertian
    # reference -> calibrate walk ~2cm there
    best, _ = calibrate(target_distance_m=28.0)
    print(f"\n[distance characterization @ optics_constant={best:.4g}] (Lambertian rho=0.5)")
    print(f"  {'dist_m':>8} {'walk_cm':>9} {'peak':>9}")
    for d in [3.0, 5.0, 7.5, 10.0, 15.0]:
        wk, pk = walk_at(d, best)
        print(f"  {d:>8.1f} {wk:>+9.2f} {pk:>9.0f}")
