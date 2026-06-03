# -*- coding: utf-8 -*-
"""
sweeps.py - Parameter-sweep analyses that don't fit the single-row S1-S6 benchmark.

S4 ambient sweep (CLAUDE.md 7, S4): the canonical benchmark uses ONE representative
ambient; this sweeps the full S4_AMBIENT_KCPS range (100 -> 100000) on the S2 single-HR
geometry and plots depth RMSE + coverage vs ambient for every algorithm, so the
degradation curve (and where the wall washes out into pure noise) is visible.

RMSE here is each algorithm's OWN-valid RMSE (not the cross-algorithm common mask):
B2 OS-CFAR's coverage collapses at high ambient, and a shared mask would force every
method onto B2's few surviving pixels and hide the real trend. Coverage is shown in a
second panel instead (valid_fraction), so abstention is exposed rather than rewarded.

Run:
    python -m evaluation.sweeps --ambient
"""
from __future__ import annotations
import argparse
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from config import SYSTEM_CONFIG, RESULTS_DIR, get_figures_dir
from simulator.scenes import S4_AMBIENT_KCPS
from evaluation.runner import build_scene_data, run_algorithm, ALGORITHMS
from evaluation import metrics as M
from evaluation.plots import ALGO_ORDER, ALGO_LABELS, ALGO_COLORS

AMBIENT_CSV = os.path.join(RESULTS_DIR, "s4_ambient_sweep.csv")


def ambient_sweep(algos=None, out_csv=AMBIENT_CSV, verbose=True):
    """Run B1/B2/OURS on S2 geometry across S4_AMBIENT_KCPS; write CSV + figure."""
    algos = algos or [a for a in ALGO_ORDER if a in ALGORITHMS]
    rows = []
    for A in S4_AMBIENT_KCPS:
        cfg = dict(SYSTEM_CONFIG, ambient_kcps=float(A))   # OURS noise floor adapts via cfg
        sd = build_scene_data("s2_single_hr", config=cfg)
        results = {a: run_algorithm(a, sd) for a in algos}
        for a in algos:
            r = results[a]
            rows.append({
                "ambient_kcps": A,
                "algorithm": a,
                "depth_rmse": M.depth_rmse(r, sd.ground_truth),   # own-valid mask
                "valid_fraction": M.valid_fraction(r),
            })
        if verbose:
            line = "  ".join(f"{a}={M.depth_rmse(results[a], sd.ground_truth):.2f}" for a in algos)
            print(f"  ambient={A:>7.0f} kcps   RMSE  {line}")

    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ambient_kcps", "algorithm", "depth_rmse", "valid_fraction"])
        w.writeheader()
        w.writerows(rows)
    if verbose:
        print(f"wrote {out_csv}")

    _plot_ambient_sweep(rows, algos)
    return rows


def _plot_ambient_sweep(rows, algos):
    amb = sorted({r["ambient_kcps"] for r in rows})

    def series(a, key):
        d = {r["ambient_kcps"]: r[key] for r in rows if r["algorithm"] == a}
        return [d.get(x, float("nan")) for x in amb]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    for a in algos:
        style = dict(color=ALGO_COLORS[a], marker="*" if a == "ours" else "o",
                     lw=2, ms=9 if a == "ours" else 6, label=ALGO_LABELS[a])
        ax1.plot(amb, series(a, "depth_rmse"), **style)
        ax2.plot(amb, series(a, "valid_fraction"), **style)
    for ax in (ax1, ax2):
        ax.set_xscale("log")
        ax.set_xlabel("ambient (kcps)")
        ax.grid(True, which="both", alpha=0.3)
    ax1.set_ylabel("Depth RMSE (m, own-valid)")
    ax1.set_title("S4 ambient sweep - Depth RMSE  (down better)")
    ax1.legend()
    ax2.set_ylabel("valid fraction (coverage)")
    ax2.set_title("S4 ambient sweep - coverage  (up better)")
    fig.suptitle("S4: degradation vs ambient light (S2 single-HR geometry)", fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(get_figures_dir(), "s4_ambient_sweep.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"wrote {out}")
    return out


def main():
    p = argparse.ArgumentParser(description="Parameter-sweep analyses.")
    p.add_argument("--ambient", action="store_true", help="run the S4 ambient sweep")
    args = p.parse_args()
    if args.ambient:
        ambient_sweep()
    else:
        p.error("nothing to do: use --ambient")


if __name__ == "__main__":
    main()
