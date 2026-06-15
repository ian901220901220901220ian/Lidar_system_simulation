# -*- coding: utf-8 -*-
"""
runner.py - Run every algorithm over every scene and collect metrics (CLAUDE.md 8, 11 stage 4).

Two evaluation paths, sharing the same algorithm registry and metric code:

  1. Benchmark path (canonical S1-S6): re-runs the simulator forward model on the
     six predefined scenes and writes results/benchmark.csv (one row per
     scene x algorithm). This is the table the paper figures (evaluation/plots.py)
     consume, so its scene/algorithm keys match plots.py.

  2. Dataset path: loads the cached random scenes from data/ (training/dataset.py),
     runs the algorithms on the stored histograms (NO re-simulation), and writes an
     aggregated results/dataset_benchmark.csv (one row per algorithm = mean over the
     split). This is the "generate once, evaluate fast" path.

Public API (also imported by evaluation/plots.py):
    ALGORITHMS                      name -> zero-arg constructor
    build_scene_data(scene_name)    -> SceneData (simulator path, canonical scenes)
    run_algorithm(name, scene_data) -> FrameResult

CLI:
    python -m evaluation.runner --all                  # benchmark.csv (S1-S6)
    python -m evaluation.runner --dataset test         # dataset split aggregate
    python -m evaluation.runner --algo ours --scene s2_single_hr   # single debug run
"""

from __future__ import annotations
from dataclasses import dataclass
import argparse
import csv
import os
import time

import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, RESULTS_DIR
from simulator.histogram import Simulator
from simulator import scenes as scene_lib
from algorithms.b1_strongest import B1StrongestEcho
from algorithms.b2_oscfar import B2OsCfar
from algorithms.ours import OursAdaptiveGlare
from algorithms.b3_udf import B3Udf
from evaluation import metrics as M

# --------------------------------------------------------------------------- #
# Algorithm registry. Keys match evaluation/plots.py ALGO_ORDER.
# B2/B3/B4 are not implemented yet (CLAUDE.md stage 2/4) -> add here when ready.
# --------------------------------------------------------------------------- #
ALGORITHMS = {
    "b1":   lambda: B1StrongestEcho(),
    "b2":   lambda: B2OsCfar(),
    "ours": lambda: OursAdaptiveGlare(),
    "b3":   lambda: B3Udf(),
}

# B4 (DL post-processing) is optional: it needs PyTorch + a trained checkpoint. Register it
# only when both are available, so the rest of the benchmark still runs without them.
try:
    from training.train_b4 import CKPT_PATH as _B4_CKPT
    if os.path.exists(_B4_CKPT):
        from algorithms.b4_unet import B4UNet
        ALGORITHMS["b4"] = lambda: B4UNet()
except Exception:
    pass

# Metric columns written to CSV, in order (keys come from metrics.compute_all).
METRIC_COLUMNS = ["depth_rmse", "depth_rmse_mixed", "depth_rmse_edge",
                  "background_recall", "miou", "ghost_point_count",
                  "blooming_width", "edge_mae", "valid_fraction",
                  "latency_us", "flops", "wall_time_s"]


# --------------------------------------------------------------------------- #
# Canonical S1-S6 scenes (simulator path). Sweep scenes use one representative
# case here; the full sweeps are analyzed separately (run_resolution_sweeps).
# --------------------------------------------------------------------------- #
@dataclass
class SceneData:
    """A scene ready for evaluation: histogram + GT + the config it was run under."""
    name: str
    histogram: np.ndarray          # (H, W, T)
    ground_truth: object           # GroundTruth (or any GT view with the needed fields)
    config: dict


def _build_canonical_scene(scene_name, config):
    """Return (Scene, config_override) for a canonical scene key."""
    if scene_name == "s1_flat":
        return scene_lib.s1_flat_background(config), {}
    if scene_name == "s2_single_hr":
        return scene_lib.s2_single_hr(config), {}
    if scene_name == "s3_multi_object":
        return scene_lib.s3_multi_object(config), {}
    if scene_name == "s4_ambient_sweep":
        # representative case: S2 geometry at ambient 20000 kcps - a heavy-degradation
        # point just past the knee (wall SNR drops toward ~0; wall fully washes out into
        # noise at >=30000). The full degradation curve (100 -> 100000 kcps) is the proper
        # S4 analysis: evaluation/sweeps.py --ambient.
        return scene_lib.s2_single_hr(config), {"ambient_kcps": 20000.0}
    if scene_name.startswith("s5_rot"):
        # S5 lateral resolution scored at 4 in-plane rotation angles (0/30/60/90 deg) of the
        # whole two-stripe pattern; representative 5 m range, 10 cm gap. Blooming is x-only, so
        # resolvability is angle-dependent -> four figures, four scores.
        roll = float(scene_name[len("s5_rot"):])
        return scene_lib.s5_lateral_resolution(config, 5.0, 10, roll_deg=roll), {}
    if scene_name == "s6_range_res":
        # representative: 1 m depth gap
        return scene_lib.s6_range_resolution(config, 1.0), {}
    raise ValueError(f"unknown canonical scene '{scene_name}'")


S5_ROT_ANGLES = [0, 30, 60, 90]
CANONICAL_SCENES = (["s1_flat", "s2_single_hr", "s3_multi_object", "s4_ambient_sweep"]
                    + [f"s5_rot{a}" for a in S5_ROT_ANGLES]
                    + ["s6_range_res"])


def build_scene_data(scene_name, config=SYSTEM_CONFIG, optics_config=OPTICS_CONFIG) -> SceneData:
    """
    Run the forward model for a canonical scene and package histogram + GT.

    Re-simulates the scene once (used by single-scene debug and by plots.py
    depth-map figures). config_override (e.g. S4 ambient) is applied to a copy.
    """
    scene, override = _build_canonical_scene(scene_name, config)
    run_config = {**config, **override}
    sim = Simulator(run_config, optics_config)
    rng = np.random.RandomState(run_config["random_seed"])
    res = sim.run(scene, rng=rng, with_ground_truth=True, return_clean=False)
    return SceneData(name=scene_name, histogram=res.histogram,
                     ground_truth=res.ground_truth, config=run_config)


def run_algorithm(algo_name, scene_data: SceneData):
    """Instantiate an algorithm and run it on a SceneData histogram -> FrameResult."""
    if algo_name not in ALGORITHMS:
        raise ValueError(f"unknown algorithm '{algo_name}' (have {list(ALGORITHMS)})")
    algo = ALGORITHMS[algo_name]()
    return algo.run(scene_data.histogram, scene_data.config)


# --------------------------------------------------------------------------- #
# CSV helpers
# --------------------------------------------------------------------------- #
def _write_csv(path, fieldnames, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        f = open(path, "w", newline="")
    except PermissionError:
        # the target is locked (commonly: open in Excel). Don't crash and leave a
        # STALE file silently - write a fallback and warn loudly.
        alt = path[:-4] + f".{int(time.time())}.csv"
        print(f"  [WARN] {path} is locked (open in Excel?). "
              f"Wrote fresh results to {alt} instead. Close the file and re-run "
              f"to update the canonical CSV.")
        f = open(alt, "w", newline="")
    with f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _fmt(v):
    """Format a metric value for console output."""
    if isinstance(v, float):
        return "nan" if np.isnan(v) else f"{v:.4g}"
    return str(v)


# --------------------------------------------------------------------------- #
# Benchmark path (canonical S1-S6, simulator)
# --------------------------------------------------------------------------- #
def run_benchmark(algos=None, scenes=None, out_csv=None, verbose=True):
    """
    Run the canonical S1-S6 benchmark for the given algorithms; write benchmark.csv.

    Each scene is simulated once; every algorithm runs on that same histogram, so
    the comparison is fair. Returns the list of result rows.
    """
    algos = algos or list(ALGORITHMS)
    scenes = scenes or CANONICAL_SCENES
    out_csv = out_csv or os.path.join(RESULTS_DIR, "benchmark.csv")
    rows = []
    for scene_name in scenes:
        sd = build_scene_data(scene_name)
        if verbose:
            print(f"\n[{scene_name}]")
        # run every algorithm first, then score on their common valid pixels (fairness)
        results = {a: run_algorithm(a, sd) for a in algos}
        common = M.common_valid_mask(results.values(), sd.ground_truth)
        base = results["b1"].depth_map if "b1" in results else None   # naive baseline for recall
        for algo_name in algos:
            res = results[algo_name]
            mt = M.compute_all(res, sd.ground_truth, common_mask=common, baseline_depth=base)
            row = {"scene": scene_name, "algorithm": algo_name,
                   **{k: mt[k] for k in METRIC_COLUMNS}}
            rows.append(row)
            if verbose:
                print(f"  {algo_name:5s} "
                      + "  ".join(f"{k}={_fmt(mt[k])}" for k in
                                  ("depth_rmse", "depth_rmse_mixed",
                                   "background_recall", "valid_fraction",
                                   "ghost_point_count")))
    _write_csv(out_csv, ["scene", "algorithm"] + METRIC_COLUMNS, rows)
    if verbose:
        print(f"\nwrote {len(rows)} rows -> {out_csv}")
    return rows


# --------------------------------------------------------------------------- #
# Dataset path (cached random scenes, no re-simulation)
# --------------------------------------------------------------------------- #
def run_dataset(split="test", algos=None, data_dir=None, out_csv=None, verbose=True):
    """
    Evaluate the algorithms on a cached dataset split (data/) and aggregate.

    Loads each scene's stored histogram + GT (no forward-model re-run), computes
    per-frame metrics, then means them per algorithm over the split. Writes
    results/dataset_benchmark.csv (one row per algorithm).
    """
    from training.dataset import iter_split, DEFAULT_OUT
    data_dir = data_dir or DEFAULT_OUT
    algos = algos or list(ALGORITHMS)
    out_csv = out_csv or os.path.join(RESULTS_DIR, "dataset_benchmark.csv")

    scenes = list(iter_split(data_dir, split))
    if not scenes:
        raise RuntimeError(f"no '{split}' scenes under {data_dir}; "
                           f"run `python -m training.dataset --num_scenes N` first")
    if verbose:
        print(f"[dataset:{split}] {len(scenes)} scenes from {data_dir}")

    per_algo = {a: [] for a in algos}
    for idx, scene in scenes:
        hist = scene["histogram"]
        # run all algorithms on this scene, then score on their common valid pixels
        results = {a: ALGORITHMS[a]().run(hist, SYSTEM_CONFIG) for a in algos}
        common = M.common_valid_mask(results.values(), scene)
        base = results["b1"].depth_map if "b1" in results else None
        for algo_name in algos:
            per_algo[algo_name].append(
                M.compute_all(results[algo_name], scene, common_mask=common, baseline_depth=base))

    rows = []
    for algo_name in algos:
        agg = M.aggregate(per_algo[algo_name])
        rows.append({"algorithm": algo_name, "n_scenes": len(scenes),
                     **{k: agg[k] for k in METRIC_COLUMNS}})
        if verbose:
            print(f"  {algo_name:5s} "
                  + "  ".join(f"{k}={_fmt(agg[k])}" for k in
                              ("depth_rmse", "depth_rmse_mixed",
                               "background_recall", "valid_fraction",
                               "ghost_point_count")))
    _write_csv(out_csv, ["algorithm", "n_scenes"] + METRIC_COLUMNS, rows)
    if verbose:
        print(f"\nwrote {len(rows)} rows -> {out_csv}")
    return rows


# --------------------------------------------------------------------------- #
# Single-scene debug run
# --------------------------------------------------------------------------- #
def run_single(algo_name, scene_name, verbose=True):
    """Run one algorithm on one canonical scene and print every metric (debug)."""
    sd = build_scene_data(scene_name)
    res = run_algorithm(algo_name, sd)
    mt = M.compute_all(res, sd.ground_truth)
    if verbose:
        print(f"[{algo_name} on {scene_name}]")
        for k, v in mt.items():
            print(f"  {k:18s} {_fmt(v)}")
    return mt


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main():
    p = argparse.ArgumentParser(description="Run algorithms x scenes, collect metrics.")
    p.add_argument("--all", action="store_true",
                   help="run the canonical S1-S6 benchmark -> results/benchmark.csv")
    p.add_argument("--dataset", nargs="?", const="test", default=None,
                   metavar="SPLIT", help="evaluate a cached dataset split (default test)")
    p.add_argument("--algo", default=None, help="single run: algorithm name")
    p.add_argument("--scene", default=None, help="single run: canonical scene name")
    args = p.parse_args()

    if args.all:
        run_benchmark()
    elif args.dataset is not None:
        run_dataset(split=args.dataset)
    elif args.algo and args.scene:
        run_single(args.algo, args.scene)
    else:
        p.error("nothing to do: use --all, --dataset [split], or --algo X --scene Y")


if __name__ == "__main__":
    main()
