# -*- coding: utf-8 -*-
"""
show_ours_two_layer.py - What the two-layer Stage 3 and the I_sat re-sweep bought.

Three configurations on the recalibrated forward model:
  before   per-channel cond_A & cond_B & cond_C, old shifts [3,4,5] / old zone bounds
  2-layer  two-layer Stage 3, old shifts
  tuned    two-layer Stage 3, re-swept shifts and the fig4-6 zone bounds (current config)

The depth maps show where the difference lives: the dim outer halo that cond_A alone
cannot clear, which continuity now carries.

Run:  python -m tools.show_ours_two_layer
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from algorithms.b1_strongest import B1StrongestEcho
from algorithms.ours import OursAdaptiveGlare
from config import ALGORITHM_CONFIG, OPTICS_CONFIG, SYSTEM_CONFIG, get_debug_dir
from evaluation.metrics import compute_all
from simulator.histogram import Simulator
from simulator.scenes import (s2_single_hr, s3_multi_object, s5_lateral_resolution,
                              s6_range_resolution)

# (label, two_layer, shifts, zone bounds)
VARIANTS = [
    ("before\n(1-layer, old I_sat)", False, [3, 4, 5], (4.0, 20.0)),
    ("2-layer\n(old I_sat)", True, [3, 4, 5], (4.0, 20.0)),
    ("2-layer + re-swept I_sat\n(current)", True, None, None),
]


def _variant(label, two_layer, shifts, bounds, hist, gt, cfg):
    p = ALGORITHM_CONFIG['ours']
    keep = (list(p['i_sat_shifts']), p['zone_short_max_m'], p['zone_mid_max_m'])
    if shifts is not None:
        p['i_sat_shifts'] = list(shifts)
    if bounds is not None:
        p['zone_short_max_m'], p['zone_mid_max_m'] = bounds
    try:
        fr = OursAdaptiveGlare(two_layer=two_layer).run(hist, cfg)
        return fr, compute_all(fr, gt)
    finally:
        p['i_sat_shifts'], p['zone_short_max_m'], p['zone_mid_max_m'] = keep


def main():
    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    scenes = [("S2", s2_single_hr(cfg)), ("S3", s3_multi_object(cfg)),
              ("S5", s5_lateral_resolution(cfg, 5.0, 10)), ("S6", s6_range_resolution(cfg, 1.0))]

    rows, panels = [], None
    print(f"{'scene':>6} {'variant':>34} {'rmse':>8} {'recall':>8} {'mIoU':>7} {'ghost':>7} {'lat_us':>7}")
    for name, sc in scenes:
        res = sim.run(sc, rng=np.random.RandomState(cfg['random_seed']))
        gt = res.ground_truth
        b1 = B1StrongestEcho().run(res.histogram, cfg)
        m_b1 = compute_all(b1, gt)
        print(f"{name:>6} {'B1 (no glare suppression)':>34} {m_b1['depth_rmse']:>8.3f} "
              f"{m_b1['background_recall']:>8.3f} {m_b1['miou']:>7.3f} "
              f"{m_b1['ghost_point_count']:>7d} {b1.latency_us:>7.2f}")
        row = {"scene": name, "B1": (b1, m_b1)}
        for label, tl, sh, bd in VARIANTS:
            fr, m = _variant(label, tl, sh, bd, res.histogram, gt, cfg)
            row[label] = (fr, m)
            print(f"{'':>6} {label.replace(chr(10), ' '):>34} {m['depth_rmse']:>8.3f} "
                  f"{m['background_recall']:>8.3f} {m['miou']:>7.3f} "
                  f"{m['ghost_point_count']:>7d} {fr.latency_us:>7.2f}")
        rows.append(row)
        if name == "S2":
            panels = (gt, row)

    # --- depth maps on S2, where the halo is a single clean structure ---
    gt, row = panels
    keys = ["B1"] + [v[0] for v in VARIANTS]
    titles = ["B1 (no suppression)"] + [v[0] for v in VARIANTS]
    fig, axes = plt.subplots(1, 5, figsize=(22, 4.8))
    im = axes[0].imshow(gt.true_distance, cmap='viridis', vmin=0, vmax=30)
    axes[0].set_title("ground truth", fontsize=12)
    for ax, k, t in zip(axes[1:], keys, titles):
        fr, m = row[k]
        im = ax.imshow(fr.depth_map, cmap='viridis', vmin=0, vmax=30)
        ax.set_title(f"{t}\nrmse {m['depth_rmse']:.2f} m   recall {m['background_recall']:.2f}",
                     fontsize=11)
    for ax in axes:
        ax.set_xticks([]); ax.set_yticks([])
    fig.colorbar(im, ax=axes.ravel().tolist(), fraction=0.015, pad=0.01, label='depth (m)')
    fig.suptitle("S2: two-layer Stage 3 recovers the dim outer halo that cond_A alone misses",
                 fontsize=14)
    out = os.path.join(get_debug_dir("compare"), "ours_two_layer_depth_s2.png")
    fig.savefig(out, dpi=130, bbox_inches='tight'); plt.close(fig)
    print(f"\nsaved -> {out}")

    # --- metric bars across scenes ---
    fig, axes = plt.subplots(1, 3, figsize=(17, 5.0))
    metrics = [("background_recall", "background recall (higher better)", False),
               ("depth_rmse", "depth RMSE, m (lower better)", True),
               ("ghost_point_count", "ghost points (lower better)", True)]
    colours = ['#999999', '#D55E00', '#0072B2', '#009E73']
    labels = ["B1"] + [v[0] for v in VARIANTS]
    x = np.arange(len(rows)); w = 0.2
    for ax, (key, title, _lower) in zip(axes, metrics):
        for k, lab in enumerate(labels):
            vals = [r[lab][1][key] for r in rows]
            ax.bar(x + (k - 1.5) * w, vals, w, label=lab.replace('\n', ' '),
                   color=colours[k], edgecolor='black', linewidth=0.9)
        ax.set_xticks(x); ax.set_xticklabels([r["scene"] for r in rows])
        ax.set_title(title, fontsize=12); ax.grid(axis='y', alpha=0.3)
    axes[0].legend(fontsize=9, loc='upper right')
    fig.suptitle("OURS: two-layer Stage 3 + re-swept I_sat, on the recalibrated forward model",
                 fontsize=13)
    fig.tight_layout()
    out = os.path.join(get_debug_dir("compare"), "ours_two_layer_metrics.png")
    fig.savefig(out, dpi=130, bbox_inches='tight'); plt.close(fig)
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
