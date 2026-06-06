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

from config import SYSTEM_CONFIG, OPTICS_CONFIG, RESULTS_DIR, get_figures_dir
from simulator.histogram import Simulator
from simulator import scenes as scene_lib
from simulator.scenes import S4_AMBIENT_KCPS, S5_GAPS_CM
from evaluation.runner import build_scene_data, run_algorithm, ALGORITHMS
from evaluation import metrics as M
from evaluation.plots import ALGO_ORDER, ALGO_LABELS, ALGO_COLORS

AMBIENT_CSV = os.path.join(RESULTS_DIR, "s4_ambient_sweep.csv")
LATERAL_CSV = os.path.join(RESULTS_DIR, "s5_lateral_resolution_sweep.csv")
LATERAL_DMIN_CSV = os.path.join(RESULTS_DIR, "s5_dmin_table.csv")

# Professor deliverable: full d_min(R) lateral-resolution sweep over the two free
# variables - stripe depth R (3..25 m) and edge-to-edge gap d (cm). The canonical
# benchmark uses one representative (R=5 m, d=10 cm); this maps the resolution limit.
S5_SWEEP_RANGES_M = [3.0, 5.0, 7.5, 10.0, 15.0, 20.0, 25.0]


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


# =============================================================================
# S5 lateral-resolution sweep: d_min(R) over stripe depth x gap (professor ask)
# =============================================================================
def _simulate_s5(config, R, gap_cm):
    """Forward-model one S5 scene (two HR stripes at depth R, edge gap gap_cm)."""
    scene = scene_lib.s5_lateral_resolution(config, R, gap_cm)
    sim = Simulator(config, OPTICS_CONFIG)
    rng = np.random.RandomState(config["random_seed"])
    res = sim.run(scene, rng=rng, with_ground_truth=True, return_clean=False)
    return res.histogram, res.ground_truth


def _gap_mask(gt):
    """Background pixels showing through the gap BETWEEN the two stripes.

    = background (object_id==0) inside the stripes' bounding box (their row span x the
    columns spanned by the two stripes). Empty when the gap is sub-pixel at this range
    (no background pixel survives between the stripes -> physically unresolvable).
    """
    oid = gt.object_id
    stripe = oid > 0
    if not stripe.any():
        return np.zeros_like(stripe)
    rows = np.where(stripe.any(axis=1))[0]
    cols = np.where(stripe.any(axis=0))[0]
    gap = np.zeros_like(stripe)
    gap[rows.min():rows.max() + 1, cols.min():cols.max() + 1] = True
    gap &= (oid == 0)                                  # only the background seen through the gap
    return gap


def lateral_resolution_sweep(algos=None, ranges=None, gaps=None,
                             out_csv=LATERAL_CSV, verbose=True):
    """Sweep stripe depth R x gap d; per algorithm decide if the gap is RESOLVED.

    Resolved = the algorithm reports the BACKGROUND distance through the gap (>=50% of
    gap pixels read beyond the R<->background midpoint), i.e. it sees between the stripes
    instead of merging them into one glare blob. d_min(R) = smallest resolved gap.
    """
    algos = algos or [a for a in ALGO_ORDER if a in ALGORITHMS]
    ranges = ranges or S5_SWEEP_RANGES_M
    gaps = gaps or S5_GAPS_CM
    algo_objs = {a: ALGORITHMS[a]() for a in algos}   # instantiate once (B4 loads ckpt once)
    rows = []
    for R in ranges:
        cfg = dict(SYSTEM_CONFIG)
        for d in gaps:
            hist, gt = _simulate_s5(cfg, R, d)
            gapm = _gap_mask(gt)
            bg = float(np.median(gt.true_distance[gt.object_id == 0]))
            midpoint = 0.5 * (R + bg)                   # gap must read beyond this to count as background
            for a in algos:
                res = algo_objs[a].run(hist, cfg)
                m = gapm & res.valid_mask & np.isfinite(res.depth_map)
                n = int(m.sum())
                if n == 0:
                    resolved, gmed, frac_far = False, float("nan"), float("nan")
                else:
                    vals = res.depth_map[m]
                    gmed = float(np.median(vals))
                    frac_far = float((vals > midpoint).mean())
                    resolved = frac_far >= 0.5
                rows.append({"range_m": R, "gap_cm": d, "algorithm": a,
                             "resolved": int(resolved), "gap_median_depth_m": gmed,
                             "frac_background": frac_far, "n_gap_px": n})
        if verbose:
            line = "  ".join(f"{a}:{_dmin_for(rows, R, a)}" for a in algos)
            print(f"  R={R:>5.1f}m  d_min(cm)  {line}")

    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["range_m", "gap_cm", "algorithm", "resolved",
                                          "gap_median_depth_m", "frac_background", "n_gap_px"])
        w.writeheader()
        w.writerows(rows)
    if verbose:
        print(f"wrote {out_csv}")

    _write_dmin_table(rows, algos, ranges)
    _plot_lateral_sweep(rows, algos, ranges, gaps)
    return rows


def _dmin_for(rows, R, a):
    """Smallest resolved gap (cm) for algorithm a at range R; '>max' if never resolved."""
    res_gaps = [r["gap_cm"] for r in rows
                if r["range_m"] == R and r["algorithm"] == a and r["resolved"]]
    return f"{min(res_gaps)}" if res_gaps else ">max"


def _write_dmin_table(rows, algos, ranges):
    """CSV table: rows = R, cols = algorithm, cell = d_min (cm), 'inf' if never resolved."""
    os.makedirs(os.path.dirname(LATERAL_DMIN_CSV), exist_ok=True)
    with open(LATERAL_DMIN_CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["range_m"] + algos)
        for R in ranges:
            row = [R]
            for a in algos:
                rg = [r["gap_cm"] for r in rows
                      if r["range_m"] == R and r["algorithm"] == a and r["resolved"]]
                row.append(min(rg) if rg else "inf")
            w.writerow(row)
    print(f"wrote {LATERAL_DMIN_CSV}")


def _plot_lateral_sweep(rows, algos, ranges, gaps):
    """Two panels: d_min(R) curve per algorithm + a resolved/merged heatmap grid."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.2),
                                   gridspec_kw={"width_ratios": [1, 1.1]})
    # --- panel 1: d_min vs R (lower = finer resolution) ---
    cap = max(gaps) * 1.3                                # plot "never resolved" above the top gap
    for a in algos:
        ys = []
        for R in ranges:
            rg = [r["gap_cm"] for r in rows
                  if r["range_m"] == R and r["algorithm"] == a and r["resolved"]]
            ys.append(min(rg) if rg else cap)
        ax1.plot(ranges, ys, color=ALGO_COLORS[a], marker="*" if a == "ours" else "o",
                 lw=2, ms=10 if a == "ours" else 6, label=ALGO_LABELS[a])
    ax1.axhline(cap, ls=":", color="grey", lw=1)
    ax1.text(ranges[0], cap, " never resolved", va="bottom", fontsize=8, color="grey")
    ax1.set_xlabel("stripe depth R (m)")
    ax1.set_ylabel("d_min  (cm, smallest resolved gap)")
    ax1.set_title("Lateral resolution limit d_min(R)  (lower = better)")
    ax1.grid(True, alpha=0.3)
    ax1.legend(fontsize=8)

    # --- panel 2: resolved heatmap (OURS) R x gap ---
    a = "ours" if "ours" in algos else algos[0]
    grid = np.full((len(gaps), len(ranges)), np.nan)
    for ri, R in enumerate(ranges):
        for gi, d in enumerate(gaps):
            hit = [r["resolved"] for r in rows
                   if r["range_m"] == R and r["gap_cm"] == d and r["algorithm"] == a]
            if hit:
                grid[gi, ri] = hit[0]
    im = ax2.imshow(grid, aspect="auto", cmap="RdYlGn", vmin=0, vmax=1, origin="upper")
    ax2.set_xticks(range(len(ranges)))
    ax2.set_xticklabels([f"{R:g}" for R in ranges])
    ax2.set_yticks(range(len(gaps)))
    ax2.set_yticklabels([f"{d}" for d in gaps])
    ax2.set_xlabel("stripe depth R (m)")
    ax2.set_ylabel("gap d (cm)")
    ax2.set_title(f"{ALGO_LABELS[a]}: resolved (green) vs merged (red)")
    fig.colorbar(im, ax=ax2, ticks=[0, 1], label="resolved")
    fig.suptitle("S5 lateral resolution sweep: depth x gap", fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(get_figures_dir(), "s5_lateral_resolution_sweep.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"wrote {out}")
    return out


def main():
    p = argparse.ArgumentParser(description="Parameter-sweep analyses.")
    p.add_argument("--ambient", action="store_true", help="run the S4 ambient sweep")
    p.add_argument("--lateral", action="store_true",
                   help="run the S5 lateral-resolution sweep d_min(R) (depth x gap)")
    args = p.parse_args()
    if args.ambient:
        ambient_sweep()
    elif args.lateral:
        lateral_resolution_sweep()
    else:
        p.error("nothing to do: use --ambient or --lateral")


if __name__ == "__main__":
    main()
