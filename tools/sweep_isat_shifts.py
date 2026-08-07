# -*- coding: utf-8 -*-
"""
sweep_isat_shifts.py - Re-tune OURS Stage-2 I_sat shift per distance zone.

The forward model was recalibrated against the 2026-08 bench capture
(docs/CALIBRATION_LOG.md), which moved every count level, so the shifts that set
cond_A's threshold no longer sit where they used to. Zone boundaries are fixed at the
values drawn in fig4-6 -- 4.1 m (bin 11) and 11.6 m (bin 31) -- and only the three
shifts are swept.

The zones are independent by construction: a pixel's zone follows from its peak_1
distance, which does not depend on any shift, and each pixel consults exactly one
zone's threshold. So each shift can be swept on its own and scored only on the pixels
that actually land in its zone.

Objective, per zone: maximise recovery of the glare halo while over-recovery (glare
fired on clean background) stays at zero.

Run:  python -m tools.sweep_isat_shifts
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from algorithms.ours import OursAdaptiveGlare
from config import (ALGORITHM_CONFIG, OPTICS_CONFIG, SYSTEM_CONFIG, get_debug_dir)
from simulator.histogram import Simulator
from simulator.scenes import (s2_single_hr, s3_multi_object, s5_lateral_resolution,
                              s6_range_resolution)

SHIFT_GRID = list(range(1, 11))
RECOVERED_TOL_M = 1.0     # depth within this of truth counts as recovered


def _scenes(cfg):
    return [("S2", s2_single_hr(cfg)),
            ("S3", s3_multi_object(cfg)),
            ("S5", s5_lateral_resolution(cfg, 5.0, 10)),
            ("S6", s6_range_resolution(cfg, 1.0))]


def _render(cfg):
    """Simulate each scene once; the histograms do not depend on any shift."""
    sim = Simulator(cfg, OPTICS_CONFIG)
    out = []
    for name, sc in _scenes(cfg):
        res = sim.run(sc, rng=np.random.RandomState(cfg['random_seed']))
        gt = res.ground_truth
        out.append({
            "name": name, "hist": res.histogram, "gt": gt,
            "halo": gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel),
            "clean": (gt.object_id == 0) & (~gt.is_glare_affected),
        })
    return out


def _zone_masks(p1_bin_m, bounds):
    lo, hi = bounds
    return [p1_bin_m < lo, (p1_bin_m >= lo) & (p1_bin_m < hi), p1_bin_m >= hi]


def sweep(cfg, frames, bounds):
    """For each zone and shift, recovery / error / over-recovery on that zone's pixels."""
    base = list(ALGORITHM_CONFIG['ours']['i_sat_shifts'])
    results = {z: {"recall": [], "rmse": [], "over": [], "n": []} for z in range(3)}
    for z in range(3):
        for s in SHIFT_GRID:
            shifts = list(base); shifts[z] = s
            ALGORITHM_CONFIG['ours']['i_sat_shifts'] = shifts
            errs, hits, over, npix = [], [], 0, 0
            for f in frames:
                fr = OursAdaptiveGlare().run(f["hist"], cfg)
                p1_m = fr.extra["peak1_bin"] * (cfg['bin_width_ns'] * 1e-9 * 3e8 / 2)
                zm = _zone_masks(p1_m, bounds)[z]
                m = f["halo"] & zm
                if m.any():
                    e = fr.depth_map[m] - f["gt"].true_distance[m]
                    errs.append(e); hits.append(np.abs(e) < RECOVERED_TOL_M)
                    npix += int(m.sum())
                over += int((fr.glare_flag & f["clean"] & zm).sum())
            e = np.concatenate(errs) if errs else np.array([np.nan])
            h = np.concatenate(hits) if hits else np.array([np.nan])
            results[z]["recall"].append(float(np.mean(h)))
            results[z]["rmse"].append(float(np.sqrt(np.mean(e ** 2))))
            results[z]["over"].append(over)
            results[z]["n"].append(npix)
    ALGORITHM_CONFIG['ours']['i_sat_shifts'] = base
    return results


def pick(results, z):
    """Best shift: highest halo recovery among the options with zero over-recovery."""
    rec, over = results[z]["recall"], results[z]["over"]
    ok = [i for i in range(len(SHIFT_GRID)) if over[i] == 0 and np.isfinite(rec[i])]
    if not ok:
        ok = [i for i in range(len(SHIFT_GRID)) if np.isfinite(rec[i])]
    if not ok:
        return None
    best = max(ok, key=lambda i: (rec[i], -results[z]["rmse"][i]))
    return SHIFT_GRID[best]


def main():
    cfg = dict(SYSTEM_CONFIG)
    bounds = (ALGORITHM_CONFIG['ours']['zone_short_max_m'],
              ALGORITHM_CONFIG['ours']['zone_mid_max_m'])
    names = [f"near (< {bounds[0]:.1f} m)",
             f"mid ({bounds[0]:.1f}-{bounds[1]:.1f} m)",
             f"far (> {bounds[1]:.1f} m)"]

    frames = _render(cfg)
    results = sweep(cfg, frames, bounds)

    chosen = []
    for z in range(3):
        print(f"\n=== zone {z}: {names[z]}   halo pixels = {results[z]['n'][0]}")
        print(f"{'shift':>6} {'I_sat=N>>s':>12} {'recall':>8} {'rmse_m':>8} {'over':>7}")
        for i, s in enumerate(SHIFT_GRID):
            print(f"{s:>6} {cfg['laser_pulses'] >> s:>12} "
                  f"{results[z]['recall'][i]:>8.3f} {results[z]['rmse'][i]:>8.3f} "
                  f"{results[z]['over'][i]:>7d}")
        chosen.append(pick(results, z))
    print(f"\nrecommended i_sat_shifts = {chosen}   (was {ALGORITHM_CONFIG['ours']['i_sat_shifts']})")

    fig, axes = plt.subplots(1, 3, figsize=(16.5, 5.2), sharey=True)
    for z, ax in enumerate(axes):
        ax.plot(SHIFT_GRID, results[z]["recall"], 'o-', color='tab:blue', lw=2.4,
                label='halo recovery')
        ax.set_title(f"{names[z]}\n{results[z]['n'][0]} halo px", fontsize=12)
        ax.set_xlabel('i_sat shift  s   (I_sat = N>>s + noise)')
        ax.set_ylim(-0.03, 1.05); ax.grid(alpha=0.3)
        bad = [s for s, o in zip(SHIFT_GRID, results[z]["over"]) if o > 0]
        if bad:
            ax.axvspan(min(bad) - 0.5, max(SHIFT_GRID) + 0.5, color='tab:red', alpha=0.10)
            ax.text(min(bad) - 0.4, 0.06, 'over-recovery', color='tab:red', fontsize=11)
        if chosen[z] is not None:
            ax.axvline(chosen[z], color='tab:green', ls='--', lw=2.2,
                       label=f'chosen s={chosen[z]}')
        ax.legend(fontsize=10, loc='lower left')
    axes[0].set_ylabel('halo pixels recovered')
    fig.suptitle('OURS Stage-2: best I_sat shift per distance zone '
                 '(recalibrated forward model, two-layer Stage 3)', fontsize=13)
    fig.tight_layout()
    out = os.path.join(get_debug_dir("compare"), "sweep_isat_shifts.png")
    fig.savefig(out, dpi=130, bbox_inches='tight'); plt.close(fig)
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
