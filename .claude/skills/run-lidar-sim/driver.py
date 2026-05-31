# -*- coding: utf-8 -*-
"""
driver.py - End-to-end smoke driver for the LiDAR glare-simulation project.

This is the agent-facing harness: it builds scenes, runs the full forward model
(Simulator), runs the B1 and OURS algorithms, prints key numbers, asserts a few
invariants, and saves a comparison figure (the "screenshot" of this headless app)
to results/debug/verify/driver_smoke.png.

Run from the repo root:
    python .claude/skills/run-lidar-sim/driver.py

Exit code 0 = all checks passed; 1 = a check failed.
"""

import os
import sys

# repo root = three levels up from this file (.claude/skills/run-lidar-sim/driver.py)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, ROOT)

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
from simulator.histogram import Simulator
from simulator.scenes import s2_single_hr, s3_multi_object, random_scene
from simulator.geometry import horizontal_beam_profile
from algorithms.b1_strongest import B1StrongestEcho
from algorithms.ours import OursAdaptiveGlare

checks = []


def check(name, ok, detail=""):
    checks.append(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")


def central_rmse(fr, gt, mask):
    err = fr.depth_map - gt.true_distance
    m = fr.valid_mask & np.isfinite(gt.true_distance) & np.isfinite(err) & mask
    return float(np.sqrt((err[m] ** 2).mean())) if m.any() else float("nan")


def main():
    cfg, ocfg = SYSTEM_CONFIG, OPTICS_CONFIG
    H, W, T = cfg["H"], cfg["W"], cfg["T"]
    print(f"[driver] forward model: {H}x{W}x{T}, FOV {cfg['fov_x_deg']}deg, "
          f"background {cfg['background_z_m']}m")
    sim = Simulator(cfg, ocfg)

    # 1) full forward model on S2 (single HR) with ground truth
    res = sim.run(s2_single_hr(cfg), with_ground_truth=True)
    gt = res.ground_truth
    check("forward model output shape", res.histogram.shape == (H, W, T),
          f"histogram {res.histogram.shape}")
    check("Geiger saturation cap", res.histogram.max() <= cfg["laser_pulses"],
          f"max count {res.histogram.max()} <= {cfg['laser_pulses']}")
    check("GT has glare-affected + mixed pixels",
          gt.is_glare_affected.sum() > 0 and gt.is_mixed_pixel.sum() > 0,
          f"glare={int(gt.is_glare_affected.sum())} mixed={int(gt.is_mixed_pixel.sum())}")

    # 2) run B1 and OURS, compare in the central illuminated region
    fr_b1 = B1StrongestEcho().run(res.histogram, cfg)
    fr_ours = OursAdaptiveGlare().run(res.histogram, cfg)
    beam = horizontal_beam_profile(cfg)
    central = (beam > 0.1)[None, :] & np.ones((H, 1), bool)
    halo = gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel) & central

    b1_halo = central_rmse(fr_b1, gt, halo)
    ours_halo = central_rmse(fr_ours, gt, halo)
    print(f"  S2 glare-halo RMSE: OURS={ours_halo*100:.0f}cm  B1={b1_halo*100:.0f}cm")
    check("OURS recovers background better than B1 in glare halo",
          ours_halo < b1_halo, f"{ours_halo*100:.0f}cm < {b1_halo*100:.0f}cm")
    check("OURS flags glare pixels", fr_ours.glare_flag.sum() > 0,
          f"glare_flag={int(fr_ours.glare_flag.sum())}")

    # 3) S3 multi-object + a random scene run cleanly
    sim.run(s3_multi_object(cfg), with_ground_truth=True)
    sim.run(random_scene(np.random.RandomState(0), cfg), with_ground_truth=True)
    check("S3 + random scene run without error", True, "ok")

    # 4) save the comparison figure (the headless "screenshot")
    out_dir = get_debug_dir("verify")
    out = os.path.join(out_dir, "driver_smoke.png")
    fig, ax = plt.subplots(1, 4, figsize=(20, 5))
    for a, (data, title, cmap) in zip(ax, [
        (np.log1p(res.histogram.sum(-1)), "S2 sensor intensity (log)", "inferno"),
        (fr_b1.depth_map, "B1 depth (ghosts in halo)", "viridis"),
        (fr_ours.depth_map, "OURS depth (bg recovered)", "viridis"),
        (gt.true_distance, "GT true_distance (m)", "viridis"),
    ]):
        im = a.imshow(data, cmap=cmap); a.set_title(title)
        fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)
    fig.suptitle(f"driver smoke: OURS halo {ours_halo*100:.0f}cm vs B1 {b1_halo*100:.0f}cm")
    plt.tight_layout(); plt.savefig(out, dpi=120, bbox_inches="tight"); plt.close(fig)
    print(f"  saved screenshot -> {out}")
    check("screenshot written", os.path.exists(out), out)

    ok = all(checks)
    print(f"\n[driver] {'ALL PASS' if ok else 'FAILURES PRESENT'} ({sum(checks)}/{len(checks)})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
