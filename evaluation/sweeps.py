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
# variables - stripe depth R (3..25 m, every 1 m) and edge-to-edge gap d (cm). The
# canonical benchmark uses one representative (R=5 m, d=10 cm); this maps the limit.
S5_SWEEP_RANGES_M = [float(r) for r in range(3, 26)]   # 3, 4, ..., 25 m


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

    Resolving two targets means seeing BOTH targets AND the gap between them, so the
    verdict needs both halves:

      (a) the gap reads BACKGROUND  - >=50% of gap pixels beyond the R<->background midpoint
      (b) the stripes SURVIVE       - >=50% of stripe pixels still within 1 m of their depth

    Either test alone is degenerate, and both failure modes are real here. With (a) only,
    an algorithm that erases the stripes onto the background scores "resolved" at every gap
    because everything reads background -- which is exactly what B3 was doing (0-2% of the
    stripes left) and OURS partly too. With (b) only, B1 scores by painting the whole region
    at the near depth, gap included. Requiring both is the only self-consistent definition.

    d_min(R) = smallest gap meeting both.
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
            stripem = (gt.object_id != 0) & np.isfinite(gt.true_distance)
            for a in algos:
                res = algo_objs[a].run(hist, cfg)
                m = gapm & res.valid_mask & np.isfinite(res.depth_map)
                n = int(m.sum())
                # (b) did the targets survive? An erased stripe cannot count as resolved.
                sm = stripem & res.valid_mask & np.isfinite(res.depth_map)
                frac_kept = (float((np.abs(res.depth_map[sm] - gt.true_distance[sm]) < 1.0).mean())
                             if sm.any() else float("nan"))
                if n == 0:
                    resolved, gmed, frac_far = False, float("nan"), float("nan")
                else:
                    vals = res.depth_map[m]
                    gmed = float(np.median(vals))
                    frac_far = float((vals > midpoint).mean())
                    resolved = (frac_far >= 0.5) and (frac_kept >= 0.5)
                rows.append({"range_m": R, "gap_cm": d, "algorithm": a,
                             "resolved": int(resolved), "gap_median_depth_m": gmed,
                             "frac_background": frac_far, "frac_stripe_kept": frac_kept,
                             "n_gap_px": n})
        if verbose:
            line = "  ".join(f"{a}:{_dmin_for(rows, R, a)}" for a in algos)
            print(f"  R={R:>5.1f}m  d_min(cm)  {line}")

    os.makedirs(os.path.dirname(out_csv), exist_ok=True)
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["range_m", "gap_cm", "algorithm", "resolved",
                                          "gap_median_depth_m", "frac_background",
                                          "frac_stripe_kept", "n_gap_px"])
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


def _dmin_curve(rows, algos, ranges, gaps):
    """{algo: [d_min per R]} with 'never resolved' mapped to cap (above the top gap)."""
    cap = max(gaps) * 1.3
    out = {}
    for a in algos:
        ys = []
        for R in ranges:
            rg = [r["gap_cm"] for r in rows
                  if r["range_m"] == R and r["algorithm"] == a and r["resolved"]]
            ys.append(min(rg) if rg else cap)
        out[a] = ys
    return out, cap


def _plot_dmin_curve(rows, algos, ranges, gaps):
    """d_min(R) per algorithm: the depth-resolution curve (lower = finer)."""
    curves, cap = _dmin_curve(rows, algos, ranges, gaps)
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for a in algos:
        # B1 == B2 (both lock the strongest peak) -> dash B1 so it is visible under B2
        ls = (0, (6, 4)) if a == "b1" else "-"
        ax.plot(ranges, curves[a], color=ALGO_COLORS[a], marker="*" if a == "ours" else "o",
                lw=2.6 if a == "ours" else 2.0, ls=ls,
                ms=10 if a == "ours" else 5.5, label=ALGO_LABELS[a])
    ax.axhline(cap, ls=":", color="grey", lw=1)
    ax.text(ranges[0], cap, " never resolved", va="bottom", fontsize=8, color="grey")
    ax.set_xlabel("HR stripe depth R (m)")
    ax.set_ylabel("d_min  (cm, smallest resolvable gap)")
    ax.set_title("Depth-resolution: lateral d_min(R) per algorithm  (lower = better)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=9)
    fig.tight_layout()
    out = os.path.join(get_figures_dir(), "s5_dmin_curve.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"wrote {out}")
    return out


def _plot_resolved_grids(rows, algos, ranges, gaps):
    """Per-algorithm resolved/merged heatmap (R x gap), as small multiples."""
    n = len(algos)
    fig, axes = plt.subplots(1, n, figsize=(3.2 * n, 4.6), sharey=True)
    if n == 1:
        axes = [axes]
    im = None
    for ax, a in zip(axes, algos):
        grid = np.full((len(gaps), len(ranges)), np.nan)
        for ri, R in enumerate(ranges):
            for gi, d in enumerate(gaps):
                hit = [r["resolved"] for r in rows
                       if r["range_m"] == R and r["gap_cm"] == d and r["algorithm"] == a]
                if hit:
                    grid[gi, ri] = hit[0]
        im = ax.imshow(grid, aspect="auto", cmap="RdYlGn", vmin=0, vmax=1, origin="upper")
        ax.grid(False)                                 # no grid over the heatmap
        for sp in ax.spines.values():                  # full box border (global style drops top/right)
            sp.set_visible(True)
        # label ~every 2nd range tick to avoid clutter at 1 m spacing
        xt = list(range(0, len(ranges), 2))
        ax.set_xticks(xt)
        ax.set_xticklabels([f"{ranges[i]:g}" for i in xt], fontsize=9)
        ax.set_xlabel("R (m)")
        ax.set_title(ALGO_LABELS[a], fontsize=11)
    axes[0].set_yticks(range(len(gaps)))
    axes[0].set_yticklabels([f"{d}" for d in gaps], fontsize=8)
    axes[0].set_ylabel("gap d (cm)")
    fig.colorbar(im, ax=axes, ticks=[0, 1], label="resolved (green) / merged (red)",
                 fraction=0.025, pad=0.01)
    fig.suptitle("S5 lateral resolution per algorithm: resolved across depth x gap", fontsize=13)
    out = os.path.join(get_figures_dir(), "s5_resolved_grids.png")
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"wrote {out}")
    return out


def _plot_lateral_sweep(rows, algos, ranges, gaps):
    """Depth-resolution curve + per-algorithm resolved heatmaps."""
    _plot_dmin_curve(rows, algos, ranges, gaps)
    _plot_resolved_grids(rows, algos, ranges, gaps)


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
