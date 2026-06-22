# -*- coding: utf-8 -*-
"""
eval_preview.py - Distribution-level benchmark over the 120-scene preview set.

The canonical S1-S6 benchmark (evaluation/runner.py --all) reports six HAND-TUNED
scenes. This tool instead scores the 120 randomly-sampled scenes in data_preview/
(12 structured types T0..T11 x 10, made by tools/make_preview_dataset.py) across all
five algorithms, then aggregates per type. That answers the "sim-tuning attack"
concern: the evaluation set is NOT the scenes any knob was tuned on.

For every scene we run B1/B2/OURS/B3/B4 on the SAME stored histogram (no
re-simulation), score on their common valid pixels (fairness, identical to the
runner), then mean each metric per (type, algorithm) and overall.

Outputs:
    results/preview_eval_by_type.csv   one row per (scene_type, algorithm) = mean over 10
    results/preview_eval_overall.csv   one row per algorithm = mean over all 120
    results/figures/preview_by_type.png      grouped bars, 12 types x 5 algos (4 metrics)
    results/figures/radar_performance.png    six-axis radar from the overall means

Run:
    python -m tools.eval_preview                       # uses data_preview/
    python -m tools.eval_preview --data data_preview --out results
"""
from __future__ import annotations

import argparse
import csv
import glob
import os

import numpy as np

from config import SYSTEM_CONFIG, RESULTS_DIR
from evaluation import metrics as M
from evaluation.runner import ALGORITHMS
from evaluation import plots
from training.scene_factory import SCENE_TYPES

# Metrics we aggregate / write (same family as the runner, minus wall_time noise).
METRIC_COLUMNS = ["depth_rmse", "depth_rmse_mixed", "background_recall", "miou",
                  "ghost_point_count", "blooming_width", "edge_mae",
                  "valid_fraction", "latency_us", "flops"]

# Short labels for the per-type bar chart (T0..T11 in factory order).
TYPE_ORDER = list(SCENE_TYPES.keys())
TYPE_LABELS = {
    "T0": "flat", "T1": "1HR", "T2": "1norm", "T3": "2HR ovl",
    "T4": "HR>norm*", "T5": "2norm ovl", "T6": "multi", "T7": "2HR lat",
    "T8": "2norm lat", "T9": "HR+norm lat", "T10": "road", "T11": "norm>HR*",
}


def _load_scene(npz_path):
    """Load a preview .npz -> (scene_type, histogram, gt_dict). gt_dict feeds metrics."""
    d = np.load(npz_path)
    scene_type = str(d["scene_type"]) if "scene_type" in d else "?"
    gt = {k: d[k] for k in d.files if k not in ("histogram", "scene_type")}
    return scene_type, d["histogram"], gt


def evaluate(data_dir, algos=None, verbose=True):
    """
    Score every preview scene with every algorithm; return per-type metric lists.

    Returns (by_type, overall) where:
      by_type[type][algo] = list of per-scene metric dicts
      overall[algo]       = flat list of all per-scene metric dicts
    """
    algos = algos or list(ALGORITHMS)
    paths = sorted(glob.glob(os.path.join(data_dir, "*.npz")))
    if not paths:
        raise RuntimeError(f"no .npz under {data_dir}; run "
                           f"`python -m tools.make_preview_dataset` first")

    by_type = {t: {a: [] for a in algos} for t in TYPE_ORDER}
    overall = {a: [] for a in algos}

    for i, path in enumerate(paths):
        scene_type, hist, gt = _load_scene(path)
        if scene_type not in by_type:            # unknown type -> bucket on the fly
            by_type[scene_type] = {a: [] for a in algos}
        results = {a: ALGORITHMS[a]().run(hist, SYSTEM_CONFIG) for a in algos}
        common = M.common_valid_mask(results.values(), gt)
        base = results["b1"].depth_map if "b1" in results else None
        for a in algos:
            mt = M.compute_all(results[a], gt, common_mask=common, baseline_depth=base)
            by_type[scene_type][a].append(mt)
            overall[a].append(mt)
        if verbose and (i + 1) % 20 == 0:
            print(f"  scored {i + 1}/{len(paths)}")

    if verbose:
        print(f"scored {len(paths)} scenes x {len(algos)} algorithms")
    return by_type, overall


def _write_csv(path, fieldnames, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        f = open(path, "w", newline="")
    except PermissionError:
        import time
        alt = path[:-4] + f".{int(time.time())}.csv"
        print(f"  [WARN] {path} locked (open in Excel?). Wrote {alt} instead.")
        f = open(alt, "w", newline="")
    with f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _fmt(v):
    if isinstance(v, float):
        return "nan" if np.isnan(v) else f"{v:.4g}"
    return str(v)


def write_tables(by_type, overall, out_dir, algos):
    """Write the per-type and overall aggregate CSVs; return the overall dict."""
    # --- per-type rows ---
    by_rows = []
    present_types = [t for t in by_type if any(by_type[t][a] for a in algos)]
    for t in [x for x in TYPE_ORDER if x in present_types] + \
             [x for x in present_types if x not in TYPE_ORDER]:
        for a in algos:
            dicts = by_type[t][a]
            agg = M.aggregate(dicts) if dicts else {k: float("nan") for k in METRIC_COLUMNS}
            by_rows.append({"scene_type": t, "type_label": TYPE_LABELS.get(t, t),
                            "algorithm": a, "n_scenes": len(dicts),
                            **{k: agg[k] for k in METRIC_COLUMNS}})
    _write_csv(os.path.join(out_dir, "preview_eval_by_type.csv"),
               ["scene_type", "type_label", "algorithm", "n_scenes"] + METRIC_COLUMNS,
               by_rows)

    # --- overall rows (one per algorithm) ---
    overall_agg = {}
    ov_rows = []
    for a in algos:
        agg = M.aggregate(overall[a])
        overall_agg[a] = agg
        ov_rows.append({"algorithm": a, "n_scenes": len(overall[a]),
                        **{k: agg[k] for k in METRIC_COLUMNS}})
    _write_csv(os.path.join(out_dir, "preview_eval_overall.csv"),
               ["algorithm", "n_scenes"] + METRIC_COLUMNS, ov_rows)

    print(f"\nwrote preview_eval_by_type.csv ({len(by_rows)} rows) + "
          f"preview_eval_overall.csv ({len(ov_rows)} rows) -> {out_dir}")
    print("\noverall means (120 scenes):")
    for a in algos:
        agg = overall_agg[a]
        print(f"  {plots.ALGO_LABELS.get(a, a):14s} "
              + "  ".join(f"{k}={_fmt(agg[k])}" for k in
                          ("depth_rmse", "miou", "background_recall", "ghost_point_count")))
    return overall_agg


def plot_by_type(by_type, out_path, algos):
    """Grouped bars: x = 12 types, hue = algorithm, one panel per headline metric."""
    import matplotlib.pyplot as plt
    panels = [("depth_rmse", "Depth RMSE (m)  (lower=good)"),
              ("miou", "mIoU  (higher=good)"),
              ("background_recall", "Background Recall  (higher=good)"),
              ("ghost_point_count", "Ghost Points  (lower=good)")]
    types = [t for t in TYPE_ORDER if t in by_type and
             any(by_type[t][a] for a in algos)]
    xlabels = [TYPE_LABELS.get(t, t) for t in types]
    x = np.arange(len(types))
    width = 0.8 / max(len(algos), 1)

    fig, axes = plt.subplots(2, 2, figsize=(15, 9))
    for ax, (key, title) in zip(axes.ravel(), panels):
        for j, a in enumerate(algos):
            vals = []
            for t in types:
                dicts = by_type[t][a]
                agg = M.aggregate(dicts) if dicts else {key: float("nan")}
                vals.append(agg.get(key, float("nan")))
            offset = (j - (len(algos) - 1) / 2) * width
            ax.bar(x + offset, np.nan_to_num(vals, nan=0.0), width,
                   label=plots.ALGO_LABELS.get(a, a),
                   color=plots.ALGO_COLORS.get(a, None),
                   edgecolor="black", linewidth=0.3)
        ax.set_title(title)
        ax.set_xticks(x)
        ax.set_xticklabels(xlabels, rotation=35, ha="right", fontsize=9)
    axes.ravel()[0].legend(ncol=5, loc="upper left", fontsize=9)
    fig.suptitle("Per-type benchmark over 120 preview scenes (12 types x 10)  "
                 "* = glare-occlusion types (T4 / T11)",
                 fontsize=14, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    print(f"wrote {out_path}")


def main():
    ap = argparse.ArgumentParser(description="120-scene preview benchmark + radar.")
    ap.add_argument("--data", default="data_preview", help="preview .npz folder")
    ap.add_argument("--out", default=RESULTS_DIR, help="results dir for CSVs")
    args = ap.parse_args()

    algos = list(ALGORITHMS)
    print(f"[eval_preview] algorithms: {algos}")
    by_type, overall = evaluate(args.data, algos=algos)
    overall_agg = write_tables(by_type, overall, args.out, algos)

    fig_dir = os.path.join(args.out, "figures")
    plot_by_type(by_type, os.path.join(fig_dir, "preview_by_type.png"), algos)
    radar_path = plots.radar_chart(
        overall_agg, out_path=os.path.join(fig_dir, "radar_performance.png"))
    print(f"wrote {radar_path}")


if __name__ == "__main__":
    main()
