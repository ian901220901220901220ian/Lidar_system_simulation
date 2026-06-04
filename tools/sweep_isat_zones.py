# -*- coding: utf-8 -*-
"""
sweep_isat_zones.py - Re-tune OURS Stage-2 I_sat distance ZONES on S2.

Phase 1 (this tool): fix i_sat_shifts = [3,4,5] and sweep the zone boundaries
(zone_short_max_m, zone_mid_max_m). Objective on S2: maximize halo background-recall
while keeping over-recovery (false glare on clean background) at 0.

Findings (beam_uniform + veiling, ambient=3000):
  - zone_mid_max_m is INSENSITIVE on S2 (no peak_1 lands near it).
  - zone_short_max_m is the lever: < object depth (4.75m) -> the 5m bloom-ghost uses the
    MID i_sat (625 < near 1250) -> cond_A fires across the halo -> recall 0.80 -> 1.00.
    Stable plateau over [2, 4.5]; over-recovery stays 0. Chosen: zone_short_max_m = 4.

Run:  python -m tools.sweep_isat_zones
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import SYSTEM_CONFIG, OPTICS_CONFIG, ALGORITHM_CONFIG, get_debug_dir
from simulator.scenes import s2_single_hr
from simulator.histogram import Simulator
from algorithms.ours import OursAdaptiveGlare


def main():
    c = dict(SYSTEM_CONFIG); c['beam_uniform'] = True
    sim = Simulator(c, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(c), with_ground_truth=True)
    gt = res.ground_truth
    halo = gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel)
    clean = (gt.object_id == 0) & (~gt.is_glare_affected) & (~gt.is_veil_affected)
    obj_depth = float(np.nanmin(gt.true_distance))

    ALGORITHM_CONFIG['ours']['i_sat_shifts'] = [3, 4, 5]      # fixed (phase 1)
    ALGORITHM_CONFIG['ours']['zone_mid_max_m'] = 20.0         # insensitive on S2

    zs_grid = [2, 3, 3.5, 4, 4.5, 4.75, 5, 6, 8, 10]
    recalls, rmses, overs = [], [], []
    print(f"S2 object depth = {obj_depth:.2f} m | shifts=[3,4,5] fixed, zone_mid=20")
    print(f"{'zone_short_max_m':>16} {'recall':>8} {'halo_rmse_cm':>13} {'over_recovery':>14}")
    for zs in zs_grid:
        ALGORITHM_CONFIG['ours']['zone_short_max_m'] = zs
        fr = OursAdaptiveGlare().run(res.histogram, c)
        err = fr.depth_map[halo] - gt.true_distance[halo]
        rec = float((np.abs(err) < 1.0).mean())
        rmse = float(np.sqrt((err ** 2).mean()) * 100)
        over = int((fr.glare_flag & clean).sum())
        recalls.append(rec); rmses.append(rmse); overs.append(over)
        print(f"{zs:16} {rec:8.3f} {rmse:13.1f} {over:14d}")

    fig, ax1 = plt.subplots(figsize=(9, 5))
    ax1.plot(zs_grid, recalls, 'o-', color='tab:blue', label='halo recall')
    ax1.axvline(obj_depth, color='k', ls='--', lw=1, label=f'object depth {obj_depth:.2f}m')
    ax1.set_xlabel('zone_short_max_m (near/mid boundary)'); ax1.set_ylabel('halo recall', color='tab:blue')
    ax1.set_ylim(0, 1.05)
    ax2 = ax1.twinx()
    ax2.plot(zs_grid, rmses, 's-', color='tab:red', label='halo RMSE (cm)')
    ax2.set_ylabel('halo RMSE (cm)', color='tab:red')
    ax1.set_title('S2 I_sat zone sweep (shifts=[3,4,5]): recall jumps to 1.0 below object depth')
    ax1.legend(loc='center right')
    out = os.path.join(get_debug_dir("compare"), "sweep_isat_zones_s2.png")
    plt.tight_layout(); plt.savefig(out, dpi=110, bbox_inches="tight"); plt.close(fig)
    print(f"  saved -> {out}")
    print("  -> recommended zone_short_max_m = 4 (stable plateau, recall 1.0, over-recovery 0)")


if __name__ == "__main__":
    main()
