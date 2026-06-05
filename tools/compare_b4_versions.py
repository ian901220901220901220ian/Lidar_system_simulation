# -*- coding: utf-8 -*-
"""
compare_b4_versions.py - Benchmark two B4 checkpoints side by side to pick the
one that goes into results/benchmark.csv.

Runs the canonical S1-S6 benchmark once per checkpoint (same simulator scenes,
same 5-algorithm common-valid masking as evaluation/runner.run_benchmark, so the
B4 numbers are directly comparable to the published table) and prints the B4 row
for each version plus a per-scene delta. Decision metrics (b4-training-decisions):
background_recall (higher = better, target >0.70 to beat OURS), depth_rmse and
ghost_point_count (lower = better).

Usage:
    python -m tools.compare_b4_versions
    python -m tools.compare_b4_versions --ckpts training/checkpoints/b4_unet.pt training/checkpoints/b4_unet_v2.pt
"""
from __future__ import annotations
import argparse
import os

from evaluation import runner as R
from algorithms.b4_unet import B4UNet

KEY_METRICS = ["depth_rmse", "background_recall", "ghost_point_count",
               "depth_rmse_mixed", "miou"]


def bench_one(ckpt, scenes=None):
    """Run the full S1-S6 benchmark with B4 pointed at `ckpt`; return {scene: row}."""
    # all algorithms participate so the common-valid mask matches the real benchmark
    R.ALGORITHMS["b4"] = lambda c=ckpt: B4UNet(ckpt=c)
    rows = R.run_benchmark(out_csv=os.path.join("results", "_b4cmp_tmp.csv"),
                           scenes=scenes, verbose=False)
    return {r["scene"]: r for r in rows if r["algorithm"] == "b4"}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ckpts", nargs=2,
                   default=["training/checkpoints/b4_unet.pt",
                            "training/checkpoints/b4_unet_v2.pt"])
    args = p.parse_args()
    a_ckpt, b_ckpt = args.ckpts
    a_name, b_name = os.path.basename(a_ckpt), os.path.basename(b_ckpt)

    print(f"Benchmarking A = {a_name}")
    A = bench_one(a_ckpt)
    print(f"Benchmarking B = {b_name}")
    B = bench_one(b_ckpt)

    scenes = R.CANONICAL_SCENES
    for m in KEY_METRICS:
        print(f"\n=== {m} ===")
        print(f"{'scene':18s} {a_name:>22s} {b_name:>22s}   winner")
        sa = sb = 0.0
        for s in scenes:
            va, vb = float(A[s][m]), float(B[s][m])
            sa += va
            sb += vb
            higher_better = (m in ("background_recall", "miou"))
            if higher_better:
                win = "A" if va > vb else ("B" if vb > va else "=")
            else:
                win = "A" if va < vb else ("B" if vb < va else "=")
            print(f"{s:18s} {va:22.4g} {vb:22.4g}   {win}")
        print(f"{'MEAN':18s} {sa/len(scenes):22.4g} {sb/len(scenes):22.4g}")


if __name__ == "__main__":
    main()
