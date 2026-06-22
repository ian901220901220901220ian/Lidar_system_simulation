"""Paper figures for the LiDAR glare-detection benchmark.

Two families of figures (CLAUDE.md §8):
  1. Metric figures from results/benchmark.csv (grouped bars + latency/accuracy
     trade-off scatter).
  2. Per-scene depth-map comparison images (GT vs every algorithm), which re-run
     the forward model so they do not depend on the CSV.

Every plotting function is standalone, callable on its own, and writes a PNG to
results/figures/. Use a non-interactive backend so it works headless.
"""
from __future__ import annotations

import argparse
import csv
import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def set_paper_style():
    """Apply a consistent publication-quality matplotlib style (call once on import).

    Larger fonts, crisp 200-dpi export, light grid behind the data, top/right spines
    removed (re-enable per-axis for image/heatmap plots). Shared by plots.py, sweeps.py
    and the report-figure tools so every report figure has the same look.
    """
    matplotlib.rcParams.update({
        "figure.dpi": 120,
        "savefig.dpi": 200,
        "savefig.bbox": "tight",
        "font.family": "DejaVu Sans",
        "font.size": 12,
        "axes.titlesize": 14,
        "axes.titleweight": "bold",
        "axes.labelsize": 12.5,
        "axes.labelweight": "medium",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.axisbelow": True,
        "axes.grid": True,
        "grid.color": "#b0b0b0",
        "grid.alpha": 0.35,
        "grid.linewidth": 0.6,
        "legend.fontsize": 10,
        "legend.frameon": True,
        "legend.framealpha": 0.92,
        "legend.edgecolor": "#cccccc",
        "xtick.labelsize": 10.5,
        "ytick.labelsize": 10.5,
        "lines.linewidth": 2.2,
        "lines.markersize": 6,
        "figure.facecolor": "white",
        "savefig.facecolor": "white",
    })


set_paper_style()

DEFAULT_CSV = "results/benchmark.csv"
DEFAULT_FIG_DIR = "results/figures"

# Consistent ordering / labels / colors across every figure.
ALGO_ORDER = ["b1", "b2", "ours", "b3", "b4"]
ALGO_LABELS = {
    "b1": "B1 Strongest",
    "b2": "B2 OS-CFAR",
    "ours": "OURS",
    "b3": "B3 UDF",
    "b4": "B4 U-Net",
}
ALGO_COLORS = {
    "b1": "#9e9e9e",
    "b2": "#5b8def",
    "ours": "#e8443b",  # highlight the protagonist
    "b3": "#46b29d",
    "b4": "#f0a830",
}

SCENE_ORDER = [
    "s1_flat",
    "s2_single_hr",
    "s3_multi_object",
    "s4_ambient_sweep",
    "s5_rot0",
    "s5_rot30",
    "s5_rot60",
    "s5_rot90",
    "s6_range_res",
]
SCENE_LABELS = {
    "s1_flat": "S1 Flat",
    "s2_single_hr": "S2 Single HR",
    "s3_multi_object": "S3 Multi-Object",
    "s4_ambient_sweep": "S4 Ambient",
    "s5_rot0": "S5 Lateral 0deg",
    "s5_rot30": "S5 Lateral 30deg",
    "s5_rot60": "S5 Lateral 60deg",
    "s5_rot90": "S5 Lateral 90deg",
    "s6_range_res": "S6 Range Res",
}

# Per-scene metrics rendered as grouped bars (vary across S1-S6).
# Trimmed to the headline set (CLAUDE.md 8): whole-image RMSE, mIoU, bloom width.
# Region-specific RMSEs (mixed/edge), background_recall, ghost, edge_mae stay in
# the CSV but are not plotted. latency/FLOPs are scene-independent -> plot_cost_bars.
METRIC_SPECS = [
    ("depth_rmse", "Depth RMSE (m)", "lower"),
    ("miou", "mIoU", "higher"),
    ("blooming_width", "Blooming Width (px)", "lower"),
]

# Scene-independent cost metrics: one bar per algorithm (OURS selling point).
COST_SPECS = [
    ("latency_us", "Latency (us / frame)", "lower"),
    ("flops", "FLOPs / frame", "lower"),
]


# --------------------------------------------------------------------------- #
# CSV loading
# --------------------------------------------------------------------------- #
def load_benchmark(csv_path: str = DEFAULT_CSV) -> list:
    """Load benchmark.csv into a list of dicts with numeric fields parsed."""
    rows = []
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            parsed = {}
            for k, v in row.items():
                if k in ("scene", "algorithm"):
                    parsed[k] = v
                else:
                    parsed[k] = _to_float(v)
            rows.append(parsed)
    return rows


def _to_float(v):
    if v is None or v == "":
        return float("nan")
    try:
        return float(v)
    except ValueError:
        return float("nan")


def _lookup(rows, scene, algo, metric):
    for r in rows:
        if r["scene"] == scene and r["algorithm"] == algo:
            return r.get(metric, float("nan"))
    return float("nan")


def _present(rows, key, order):
    """Keep only the entries of `order` that actually appear in rows[key]."""
    seen = {r[key] for r in rows}
    return [x for x in order if x in seen]


def _ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


# --------------------------------------------------------------------------- #
# Five-axis radar (performance summary, advisor TODO #5)
# --------------------------------------------------------------------------- #
# One axis per headline metric. Each tuple = (metric_key, label, higher_is_better,
# log_scale). log_scale axes (latency / FLOPs span orders of magnitude) are log10'd
# before normalizing so OURS' microsecond latency does not flatten the whole chart.
# Normalization (see _radar_normalize) makes OUTER = BETTER on every axis: the
# lower-is-better axes (latency / FLOPs / RMSE) are inverted, mIoU / recall are
# higher-is-better as-is.
RADAR_AXES = [
    ("latency_us",        "Latency",    False, True),
    ("flops",             "FLOPs",      False, True),
    ("depth_rmse",        "Depth RMSE", False, False),
    ("miou",              "mIoU",       True,  False),
    ("background_recall", "BG Recall",  True,  False),
]


def _radar_normalize(algo_metrics, algos, axes):
    """
    Map each axis to [0,1] with OUTER = BETTER across the plotted algorithms.

    Normalization is RELATIVE (min-max over the algorithms shown), so the radar
    reads as ranking / trade-off, not absolute scale. lower-is-better and
    log-scale axes are inverted so the best algorithm always reaches the rim.
    nan (e.g. recall undefined on a no-glare split) maps to 0 (worst).
    """
    eps = 1e-12
    norm = {a: [] for a in algos}
    for key, _label, higher, logscale in axes:
        raw = {a: float(algo_metrics[a].get(key, float("nan"))) for a in algos}
        t = {}
        for a, v in raw.items():
            if not np.isfinite(v):
                t[a] = np.nan
            else:
                t[a] = math.log10(max(v, eps)) if logscale else v
        finite = [x for x in t.values() if np.isfinite(x)]
        lo, hi = (min(finite), max(finite)) if finite else (0.0, 1.0)
        span = hi - lo
        for a in algos:
            x = t[a]
            if not np.isfinite(x):
                norm[a].append(0.0)
            elif span < eps:
                norm[a].append(1.0)               # all equal -> all best
            else:
                frac = (x - lo) / span
                norm[a].append(frac if higher else 1.0 - frac)
    return norm


def radar_chart(algo_metrics, axes=RADAR_AXES,
                out_path=os.path.join(DEFAULT_FIG_DIR, "radar_performance.png"),
                title="Five-Axis Performance Summary (120-scene preview)"):
    """
    Overlay every algorithm as one polygon on a six-axis radar (advisor TODO #5).

    algo_metrics : dict algo_key -> {metric_key: value} (e.g. preview overall row).
    Outer rim = better on EVERY axis (see _radar_normalize). Returns out_path.
    """
    algos = [a for a in ALGO_ORDER if a in algo_metrics]
    norm = _radar_normalize(algo_metrics, algos, axes)

    labels = [lbl if hi_better else lbl + "\n(low=good)"
              for _k, lbl, hi_better, _log in axes]
    n = len(axes)
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False)
    closed = np.concatenate([angles, angles[:1]])

    fig, ax = plt.subplots(figsize=(7.2, 7.0), subplot_kw={"polar": True})
    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_xticks(angles)
    ax.set_xticklabels(labels, fontsize=10)
    ax.set_ylim(0, 1.0)
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["", "", "", ""])
    ax.grid(True, alpha=0.4)

    for a in algos:
        vals = np.array(norm[a] + norm[a][:1])
        ax.plot(closed, vals, color=ALGO_COLORS[a], linewidth=2.2,
                label=ALGO_LABELS[a])
        ax.fill(closed, vals, color=ALGO_COLORS[a], alpha=0.12)

    ax.set_title(title, fontsize=13, fontweight="bold", pad=24)
    ax.legend(loc="upper right", bbox_to_anchor=(1.28, 1.10), fontsize=9.5)
    fig.text(0.5, 0.02,
             "Each axis min-max normalized across algorithms; outer rim = better.",
             ha="center", fontsize=8.5, color="gray")
    _ensure_dir(os.path.dirname(out_path))
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


# --------------------------------------------------------------------------- #
# Metric figures
# --------------------------------------------------------------------------- #
def plot_metric_grouped_bars(rows, metric, ylabel, out_dir=DEFAULT_FIG_DIR,
                             direction="lower"):
    """One metric across all scenes: grouped bars, hue = algorithm."""
    scenes = _present(rows, "scene", SCENE_ORDER)
    algos = _present(rows, "algorithm", ALGO_ORDER)
    if not scenes or not algos:
        return None

    n_algo = len(algos)
    x = np.arange(len(scenes))
    width = 0.8 / n_algo

    fig, ax = plt.subplots(figsize=(max(7, 1.6 * len(scenes)), 4.5))
    for i, algo in enumerate(algos):
        vals = [_lookup(rows, s, algo, metric) for s in scenes]
        offset = (i - (n_algo - 1) / 2) * width
        ax.bar(x + offset, vals, width, label=ALGO_LABELS[algo],
               color=ALGO_COLORS[algo], edgecolor="black", linewidth=0.4)

    arrow = "↓ better" if direction == "lower" else "↑ better"
    ax.set_xticks(x)
    ax.set_xticklabels([SCENE_LABELS.get(s, s) for s in scenes], rotation=15)
    ax.set_ylabel(ylabel)
    ax.set_title(f"{ylabel}  ({arrow})")
    ax.legend(ncol=min(n_algo, 5), fontsize=8, framealpha=0.9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()

    out = os.path.join(out_dir, f"metric_{metric}.png")
    _ensure_dir(out_dir)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def plot_latency_accuracy_tradeoff(rows, out_dir=DEFAULT_FIG_DIR,
                                   scene="s2_single_hr"):
    """The core selling point: latency (log-x) vs depth RMSE per algorithm.

    OURS should sit near the naive-baseline latency while reaching accuracy
    closer to the post-processing methods (CLAUDE.md §1).
    """
    algos = _present(rows, "algorithm", ALGO_ORDER)
    if not algos:
        return None

    fig, ax = plt.subplots(figsize=(6.5, 5))
    for algo in algos:
        lat = _lookup(rows, scene, algo, "latency_us")
        rmse = _lookup(rows, scene, algo, "depth_rmse")
        if math.isnan(lat) or math.isnan(rmse):
            continue
        ax.scatter(lat, rmse, s=160, color=ALGO_COLORS[algo],
                   edgecolor="black", zorder=3,
                   marker="*" if algo == "ours" else "o")
        ax.annotate(ALGO_LABELS[algo], (lat, rmse),
                    textcoords="offset points", xytext=(8, 6), fontsize=9)

    ax.set_xscale("log")
    ax.set_xlabel("Latency (µs / frame, log scale)")
    ax.set_ylabel("Depth RMSE (m)")
    ax.set_title(f"Latency vs Accuracy trade-off  ({SCENE_LABELS.get(scene, scene)})")
    ax.grid(True, which="both", alpha=0.3)
    # "best" corner annotation
    ax.text(0.02, 0.02, "← faster & more accurate is better",
            transform=ax.transAxes, fontsize=8, color="gray")
    fig.tight_layout()

    out = os.path.join(out_dir, f"tradeoff_latency_accuracy_{scene}.png")
    _ensure_dir(out_dir)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def plot_cost_bars(rows, out_dir=DEFAULT_FIG_DIR):
    """Latency & FLOPs: one bar per algorithm each (scene-independent).

    These are fixed operation counts (CLAUDE.md §8), so a per-scene grouping would
    be flat repeated bars. Distinct single-bar figures read cleanly and carry
    OURS's core selling point: latency near the naive baseline (CLAUDE.md §1).
    """
    algos = _present(rows, "algorithm", ALGO_ORDER)
    scenes = _present(rows, "scene", SCENE_ORDER)
    if not algos or not scenes:
        return []
    ref_scene = scenes[0]  # cost metrics are constant across scenes
    written = []
    for metric, ylabel, direction in COST_SPECS:
        vals = [_lookup(rows, ref_scene, a, metric) for a in algos]
        fig, ax = plt.subplots(figsize=(6, 4.2))
        x = np.arange(len(algos))
        bars = ax.bar(x, vals, color=[ALGO_COLORS[a] for a in algos],
                      edgecolor="black", linewidth=0.4)
        # log y: streaming pre-processors (us) vs batch post-processors (ms) span ~5 orders
        # of magnitude, so a linear axis would flatten the us bars to invisible.
        ax.set_yscale("log")
        ax.bar_label(bars, fmt="%.3g", fontsize=8, padding=2)
        arrow = "↓ better" if direction == "lower" else "↑ better"
        ax.set_xticks(x)
        ax.set_xticklabels([ALGO_LABELS[a] for a in algos], rotation=15)
        ax.set_ylabel(ylabel + "  (log scale)")
        ax.set_title(f"{ylabel}  ({arrow})")
        ax.grid(axis="y", alpha=0.3, which="both")
        fig.tight_layout()

        out = os.path.join(out_dir, f"metric_{metric}.png")
        _ensure_dir(out_dir)
        fig.savefig(out, dpi=150)
        plt.close(fig)
        written.append(out)
    return written


def plot_per_scene_summary(rows, scene, out_dir=DEFAULT_FIG_DIR):
    """Multi-panel bar grid: every metric for one scene across algorithms."""
    algos = _present(rows, "algorithm", ALGO_ORDER)
    if not algos:
        return None

    specs = METRIC_SPECS
    ncol = 3
    nrow = math.ceil(len(specs) / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(4.2 * ncol, 3.2 * nrow))
    axes = np.array(axes).reshape(-1)

    x = np.arange(len(algos))
    colors = [ALGO_COLORS[a] for a in algos]
    labels = [ALGO_LABELS[a] for a in algos]
    for ax, (metric, ylabel, direction) in zip(axes, specs):
        vals = [_lookup(rows, scene, a, metric) for a in algos]
        ax.bar(x, vals, color=colors, edgecolor="black", linewidth=0.4)
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=30, fontsize=7, ha="right")
        arrow = "↓" if direction == "lower" else "↑"
        ax.set_title(f"{ylabel} ({arrow})", fontsize=9)
        ax.grid(axis="y", alpha=0.3)
    for ax in axes[len(specs):]:
        ax.axis("off")

    fig.suptitle(f"Per-scene summary — {SCENE_LABELS.get(scene, scene)}",
                 fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.97])

    out = os.path.join(out_dir, f"summary_{scene}.png")
    _ensure_dir(out_dir)
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


# --------------------------------------------------------------------------- #
# Depth-map comparison figures (re-run the forward model)
# --------------------------------------------------------------------------- #
def plot_depth_map_comparison(scene_name, out_dir=DEFAULT_FIG_DIR, algos=None):
    """GT depth map vs each algorithm's depth map, side by side.

    Re-runs the forward model once and every algorithm on that scene, so this
    figure is independent of benchmark.csv.
    """
    from config import SYSTEM_CONFIG
    from evaluation.runner import build_scene_data, run_algorithm, ALGORITHMS

    algos = algos or [a for a in ALGO_ORDER if a in ALGORITHMS]
    scene_data = build_scene_data(scene_name)
    gt = scene_data.ground_truth

    vmax = SYSTEM_CONFIG.get("max_range_m", 30.0)
    panels = [("GT", gt.true_distance, None)]
    for algo in algos:
        res = run_algorithm(algo, scene_data)
        depth = np.where(res.valid_mask, res.depth_map, np.nan)
        panels.append((ALGO_LABELS.get(algo, algo), depth, res))

    n = len(panels)
    ncol = min(n, 3)
    nrow = math.ceil(n / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(4.0 * ncol, 3.6 * nrow))
    axes = np.array(axes).reshape(-1)

    im = None
    for ax, (title, depth, res) in zip(axes, panels):
        im = ax.imshow(depth, cmap="viridis", vmin=0, vmax=vmax)
        ax.set_title(title, fontsize=10)
        ax.set_xticks([])
        ax.set_yticks([])
        # Overlay OURS glare flags as red contour-ish markers.
        if res is not None and res.glare_flag is not None and res.glare_flag.any():
            ys, xs = np.where(res.glare_flag)
            ax.scatter(xs, ys, s=1.5, color="red", alpha=0.5)
    for ax in axes[len(panels):]:
        ax.axis("off")

    if im is not None:
        cbar = fig.colorbar(im, ax=axes[:len(panels)].tolist(),
                            shrink=0.8, label="Depth (m)")
    fig.suptitle(f"Depth maps — {SCENE_LABELS.get(scene_name, scene_name)}"
                 "  (red = OURS glare flag)", fontsize=12)

    out = os.path.join(out_dir, f"depthmap_{scene_name}.png")
    _ensure_dir(out_dir)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return out


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
def generate_all(csv_path=DEFAULT_CSV, out_dir=DEFAULT_FIG_DIR,
                 depth_maps=False):
    """Generate the full figure set from a benchmark CSV."""
    rows = load_benchmark(csv_path)
    written = []

    for metric, ylabel, direction in METRIC_SPECS:
        out = plot_metric_grouped_bars(rows, metric, ylabel, out_dir, direction)
        if out:
            written.append(out)

    written.extend(plot_cost_bars(rows, out_dir))

    out = plot_latency_accuracy_tradeoff(rows, out_dir)
    if out:
        written.append(out)

    for scene in _present(rows, "scene", SCENE_ORDER):
        out = plot_per_scene_summary(rows, scene, out_dir)
        if out:
            written.append(out)

    if depth_maps:
        for scene in _present(rows, "scene", SCENE_ORDER):
            try:
                written.append(plot_depth_map_comparison(scene, out_dir))
            except Exception as e:  # depth-map render is best-effort
                print(f"  depth-map for {scene} failed: {e}")

    for w in written:
        print(f"  wrote {w}")
    print(f"\n{len(written)} figures → {out_dir}")
    return written


def main():
    parser = argparse.ArgumentParser(description="Generate paper figures.")
    parser.add_argument("--from", dest="csv", default=DEFAULT_CSV,
                        help="benchmark CSV path")
    parser.add_argument("--out", default=DEFAULT_FIG_DIR, help="figure output dir")
    parser.add_argument("--depth-maps", action="store_true",
                        help="also render per-scene depth-map comparisons")
    args = parser.parse_args()
    generate_all(args.csv, args.out, depth_maps=args.depth_maps)


if __name__ == "__main__":
    main()
