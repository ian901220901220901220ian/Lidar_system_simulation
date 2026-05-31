# -*- coding: utf-8 -*-
"""inspect_ours.py - Inspect OURS stage intermediates on S2 to locate glare-recall failures."""
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter, meter_to_bin
from simulator.scenes import s2_single_hr
from simulator.histogram import Simulator
from simulator.geometry import horizontal_beam_profile
from algorithms.ours import OursAdaptiveGlare


def sweep_ksig():
    """Sweep K_sig: find a value that detects background AND recovers glare."""
    cfg = SYSTEM_CONFIG
    sim = Simulator(cfg, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(cfg), with_ground_truth=True)
    gt = res.ground_truth
    H, W = cfg['H'], cfg['W']
    beam = horizontal_beam_profile(cfg)
    central = (beam > 0.1)[None, :] & np.ones((H, 1), bool)
    pure_bg = (gt.object_id == 0) & (~gt.is_glare_affected) & central
    halo = gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel) & central

    def rmse(fr, mask):
        err = fr.depth_map - gt.true_distance
        m = fr.valid_mask & np.isfinite(gt.true_distance) & np.isfinite(err) & mask
        return float(np.sqrt((err[m] ** 2).mean())) if m.any() else float('nan')

    print(f"  {'K_sig':>6} {'bg_valid%':>10} {'bg_rmse_cm':>11} {'glare_px':>9} {'halo_rmse_cm':>13}")
    for ks in [1.0, 1.5, 2.0, 2.5, 3.0, 4.0]:
        algo = OursAdaptiveGlare()
        algo.K_sig = ks
        fr = algo.run(res.histogram, cfg)
        bgv = 100 * fr.valid_mask[pure_bg].mean()
        print(f"  {ks:>6.1f} {bgv:>10.1f} {rmse(fr, pure_bg)*100:>11.1f} "
              f"{int(fr.glare_flag.sum()):>9} {rmse(fr, halo)*100:>13.1f}")


def main():
    cfg = SYSTEM_CONFIG
    sim = Simulator(cfg, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(cfg), with_ground_truth=True)
    gt = res.ground_truth
    algo = OursAdaptiveGlare()
    fr = algo.run(res.histogram, cfg)
    ex = fr.extra
    H, W = cfg['H'], cfg['W']

    print("[inspect_ours] S2 single-HR")
    print(f"  noise_floor: mean={ex['echo_valid_thr'].mean()/(algo.K_sig*algo.cm_size):.1f} "
          f"-> echo_valid_thr mean={ex['echo_valid_thr'].mean():.0f}")
    print(f"  valid(has_peak1)={int(fr.valid_mask.sum())}  glare_flag={int(fr.glare_flag.sum())}")
    print(f"  cond_A={int(ex['cond_A'].sum())} cond_B={int(ex['cond_B'].sum())} cond_C={int(ex['cond_C'].sum())}")

    # a pure background center pixel
    by, bx = 64, 30
    print(f"\n  pure-bg pixel ({by},{bx}): GT={gt.true_distance[by,bx]:.2f}m (bin{meter_to_bin(gt.true_distance[by,bx]):.1f})")
    print(f"    peak1 bin={ex['peak1_bin'][by,bx]} val={ex['peak1_val'][by,bx]:.0f} -> {bin_to_meter(ex['peak1_bin'][by,bx]):.2f}m")
    print(f"    peak2 bin={ex['peak2_bin'][by,bx]} val={ex['peak2_val'][by,bx]:.0f}")
    print(f"    thr={ex['echo_valid_thr'][by,bx]:.0f}  OURS depth={fr.depth_map[by,bx]:.2f}m valid={fr.valid_mask[by,bx]}")

    # a glare-halo pixel (right of the box, center row)
    hy, hx = 63, 79
    print(f"\n  glare-halo pixel ({hy},{hx}): GT={gt.true_distance[hy,hx]:.2f}m, mixed={gt.is_mixed_pixel[hy,hx]}")
    print(f"    peak1 bin={ex['peak1_bin'][hy,hx]} val={ex['peak1_val'][hy,hx]:.0f} -> {bin_to_meter(ex['peak1_bin'][hy,hx]):.2f}m")
    print(f"    peak2 bin={ex['peak2_bin'][hy,hx]} val={ex['peak2_val'][hy,hx]:.0f} -> {bin_to_meter(ex['peak2_bin'][hy,hx]):.2f}m")
    print(f"    i_sat={ex['i_sat'][hy,hx]:.0f} thr={ex['echo_valid_thr'][hy,hx]:.0f}")
    print(f"    cond_A={ex['cond_A'][hy,hx]} cond_B={ex['cond_B'][hy,hx]} cond_C={ex['cond_C'][hy,hx]} -> glare={fr.glare_flag[hy,hx]}")

    # background CoM-sum distribution (pure background), to check if the threshold is too high
    beam = horizontal_beam_profile(cfg)
    central = (beam > 0.1)[None, :] & np.ones((H, 1), bool)
    pure_bg = (gt.object_id == 0) & (~gt.is_glare_affected) & central
    print(f"\n  pure-bg peak1_val: median={np.median(ex['peak1_val'][pure_bg]):.0f} "
          f"p10={np.percentile(ex['peak1_val'][pure_bg],10):.0f}  (thr~{ex['echo_valid_thr'][pure_bg].mean():.0f})")
    print(f"  pure-bg valid rate = {100*fr.valid_mask[pure_bg].mean():.1f}%")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    main()
    print("\n[K_sig sweep]")
    sweep_ksig()
