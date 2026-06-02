# -*- coding: utf-8 -*-
"""
sweep_specular_isat.py - Tune OPTICS specular_scale so OURS can use a genuinely
distance-adaptive cond_A threshold i_sat_shifts = [3, 4, 5] (instead of the flat
[5, 5, 5], which neutered Stage-2 and made cond_A behave like a fixed CFAR gate).

Why this sweep:
  cond_A fires when the peak-bin count > I_sat = (N >> n) + noise_floor.
  Going [5,5,5] -> [3,4,5] raises the NEAR-zone (<10 m) threshold from N>>5 (~312)
  to N>>3 (~1250). A near HR-object blooming-halo GHOST must clear that higher
  threshold for cond_A to fire and the background 2nd-peak to be recovered. At the
  current specular_scale=0.3 the halo is too dim, so [3,4,5] would miss it. Raising
  specular_scale brightens ONLY the specular (HR/halo) return - the diffuse
  background wall (rho_spec=0) is untouched, so wall SNR is preserved - until the
  near halo ghost clears N>>3 again.

Metrics per (scale, scene):
  recall        background_recall vs B1 baseline (halo ghosts recovered; higher=better)
  over          over-recovery = glare_flag & is_hr (wrongful flips onto the HR body; want 0)
  rmse          whole-image depth RMSE on the common-valid mask (lower=better)
  bloom         blooming_width (px; lower=better)
  condA_halo    fraction of halo pixels where cond_A fires (the binding condition here)

Pick the SMALLEST scale that restores recall to ~the [5,5,5] baseline while keeping
over == 0. Run:
    python -m tools.sweep_specular_isat
"""
from __future__ import annotations

import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, ALGORITHM_CONFIG
from evaluation.runner import build_scene_data, run_algorithm
from evaluation import metrics as M
from simulator.scene import Scene, Background, make_box
from simulator.scenes import HR_SIGN, WALL, _size_for_px, _grid_break_offset_m
from simulator.histogram import Simulator
from algorithms.ours import OursAdaptiveGlare
from algorithms.b1_strongest import B1StrongestEcho

GLARE_SCENES = ["s2_single_hr", "s3_multi_object", "s5_lateral_res", "s6_range_res"]
SCALE_GRID = [0.7, 0.8, 0.85, 0.9, 0.95, 1.0, 1.05]
TARGET_SHIFTS = [3, 4, 5]

# S2-distance sweep: single HR box (S2 geometry) pulled back through the I_sat
# zone boundaries (10 m, 20 m) so [3,4,5]'s near/mid/far zones are ALL exercised.
S2_DISTANCES = [3.0, 5.0, 7.5, 10.0, 12.5, 15.0, 17.5, 20.0, 22.5, 25.0]
SCALE_GRID2 = [0.3, 0.5, 0.7, 0.9, 1.0, 1.2, 1.5]


def _s2_at(config, d):
    """S2 scene (28 m wall + ~30px HR box) with the box at distance d (m)."""
    bg = Background(z_m=config['background_z_m'], rho_specular=WALL['rho_specular'],
                    rho_diffuse=WALL['rho_diffuse'], roughness=WALL['roughness'])
    sc = Scene(name=f"s2_d{d}", background=bg)
    w = _size_for_px(config, 30, d)
    ox = _grid_break_offset_m(config, d)
    sc.add(make_box(1, center=[ox, 0.0, d], size_xyz=[w, w, 0.5], name="HR_cube", **HR_SIGN))
    return sc


def s2_distance_sweep():
    """Controlled sweep (user-specified method): ONE scene type (S2 single HR),
    object distance varied; record OURS whole-image depth_rmse at each distance for
    each specular_scale; pick the scale minimizing the SUM of depth_rmse over distances.

    Single geometry = no confound from S3/S5/S6; the distance axis is what actually
    exercises the distance-adaptive [3,4,5] zones."""
    ALGORITHM_CONFIG["ours"]["i_sat_shifts"] = TARGET_SHIFTS
    C = SYSTEM_CONFIG
    print(f"S2 single-HR distance sweep, i_sat_shifts={TARGET_SHIFTS}  "
          f"(zones: <10m near n0=3, 10-20m mid n1=4, >20m far n2=5)\n")
    hdr = "  scale  " + " ".join(f"{d:6.1f}" for d in S2_DISTANCES) + "    SUM   (B1 SUM)"
    print(hdr)
    sums = {}
    for scale in SCALE_GRID2:
        optics = {**OPTICS_CONFIG, "specular_scale": scale}
        sim = Simulator(C, optics)
        rmses, b1_rmses = [], []
        for d in S2_DISTANCES:
            scene = _s2_at(C, d)
            rng = np.random.RandomState(C["random_seed"])
            res = sim.run(scene, rng=rng, with_ground_truth=True, return_clean=False)
            gt = res.ground_truth
            ours = OursAdaptiveGlare().run(res.histogram, C)
            b1 = B1StrongestEcho().run(res.histogram, C)
            rmses.append(M.depth_rmse(ours, gt))
            b1_rmses.append(M.depth_rmse(b1, gt))
        total = float(np.nansum(rmses))
        sums[scale] = total
        cells = " ".join(f"{r:6.3f}" for r in rmses)
        print(f"  {scale:5.2f}  {cells}  {total:6.3f}  ({np.nansum(b1_rmses):6.3f})")
    best = min(sums, key=sums.get)
    print(f"\n  -> min SUM(depth_rmse) at specular_scale = {best} (sum={sums[best]:.3f})")
    return best


def _eval_scene(scene_name, optics_cfg):
    """Build a scene under the given optics, run B1+OURS, return a metric dict."""
    sd = build_scene_data(scene_name, optics_config=optics_cfg)
    gt = sd.ground_truth
    b1 = run_algorithm("b1", sd)
    ours = run_algorithm("ours", sd)
    common = M.common_valid_mask([b1, ours], gt)

    recall = M.background_recall(ours, gt, baseline_depth=b1.depth_map, common_mask=common)
    rmse = M.depth_rmse(ours, gt, common_mask=common)
    bloom = M.blooming_width(ours, gt, common_mask=common)
    over = int((ours.glare_flag & gt.is_hr).sum())

    # cond_A firing rate over the blooming halo (is_glare_affected & ~is_hr): the
    # binding condition once the threshold is raised.
    halo = M.blooming_region(gt)
    condA = ours.extra["cond_A"]
    condA_halo = float(condA[halo].mean()) if halo.any() else float("nan")
    return {"recall": recall, "over": over, "rmse": rmse,
            "bloom": bloom, "condA_halo": condA_halo}


def compare_shifts():
    """Tradeoff map: a few shift configs (uniform -> distance-adaptive) at two scales.

    Shows what raising the NEAR threshold costs in recall / depth_rmse, so the
    [5,5,5] vs [3,4,5] decision is data-driven (not just 'looks like CFAR')."""
    N = SYSTEM_CONFIG["laser_pulses"]
    shift_opts = [[5, 5, 5], [4, 5, 5], [4, 4, 5], [3, 4, 5]]
    scales = [0.3, 0.6]
    print("=== SHIFT TRADEOFF MAP (mean over glare scenes S2/S3/S5/S6) ===")
    print(f"  N={N}: near thr = N>>n0. [5,5,5]=flat (CFAR-like); raising distinctness raises near thr.\n")
    print(f"  {'shifts':12s} {'scale':>6s} {'meanRecall':>11s} {'S2_rmse':>8s} {'S3_rmse':>8s} "
          f"{'S5_rmse':>8s} {'S6_rmse':>8s} {'totOver':>8s}")
    for shifts in shift_opts:
        ALGORITHM_CONFIG["ours"]["i_sat_shifts"] = shifts
        for scale in scales:
            optics = {**OPTICS_CONFIG, "specular_scale": scale}
            recalls, overs, rmses = [], [], {}
            for scene in GLARE_SCENES:
                r = _eval_scene(scene, optics)
                recalls.append(r["recall"])
                overs.append(r["over"])
                rmses[scene] = r["rmse"]
            print(f"  {str(shifts):12s} {scale:>6.2f} {np.nanmean(recalls):>11.3f} "
                  f"{rmses['s2_single_hr']:>8.3f} {rmses['s3_multi_object']:>8.3f} "
                  f"{rmses['s5_lateral_res']:>8.3f} {rmses['s6_range_res']:>8.3f} {sum(overs):>8d}")
        print()


def main():
    # Fix the target distance-adaptive shifts for the whole sweep.
    ALGORITHM_CONFIG["ours"]["i_sat_shifts"] = TARGET_SHIFTS
    N = SYSTEM_CONFIG["laser_pulses"]
    print(f"i_sat_shifts={TARGET_SHIFTS}  ->  near I_sat=N>>{TARGET_SHIFTS[0]}={N >> TARGET_SHIFTS[0]}, "
          f"mid=N>>{TARGET_SHIFTS[1]}={N >> TARGET_SHIFTS[1]}, far=N>>{TARGET_SHIFTS[2]}={N >> TARGET_SHIFTS[2]} (+noise)\n")

    for scale in SCALE_GRID:
        optics = {**OPTICS_CONFIG, "specular_scale": scale}
        print(f"=== specular_scale = {scale:.2f} ===")
        print(f"  {'scene':16s} {'recall':>7s} {'over':>5s} {'rmse(m)':>8s} {'bloom':>7s} {'condA_halo':>10s}")
        recalls = []
        overs = []
        for scene in GLARE_SCENES:
            r = _eval_scene(scene, optics)
            recalls.append(r["recall"])
            overs.append(r["over"])
            rec = "nan" if (r["recall"] != r["recall"]) else f"{r['recall']:.3f}"
            ch = "nan" if (r["condA_halo"] != r["condA_halo"]) else f"{r['condA_halo']:.3f}"
            print(f"  {scene:16s} {rec:>7s} {r['over']:>5d} {r['rmse']:>8.3f} "
                  f"{r['bloom']:>7.2f} {ch:>10s}")
        mean_recall = np.nanmean(recalls)
        print(f"  {'MEAN recall':16s} {mean_recall:>7.3f}   total over-recovery = {sum(overs)}\n")


if __name__ == "__main__":
    import sys
    if "--s2-distance" in sys.argv:
        s2_distance_sweep()
    elif "--compare-shifts" in sys.argv:
        compare_shifts()
    else:
        main()
