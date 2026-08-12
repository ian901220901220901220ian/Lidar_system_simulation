# -*- coding: utf-8 -*-
"""ablation_ours.py - Section 6.8 ablation study of the OURS pipeline.

Answers the question an oral defence always asks: what does each part actually buy?
Every variant is the shipped algorithm with ONE piece removed, run on the same
histograms as the main benchmark, and scored with the same metrics.

Variants
    full            the shipped algorithm (reference row)
    single_layer    Stage 3 as ONE per-channel test (two_layer=False), i.e. detection and
                    extent share a threshold -- the design this thesis replaced
    no_condA        drop the saturation test (peak_1 > I_sat)
    no_condB        drop the Stage-3 re-test of the 2nd peak (see ours.py caveat)
    no_condC        drop the neighbour-continuity test
    no_peak2_order  let peak_2 sit in front of peak_1 (the pre-2026-08-11 behaviour)
    isat_fix<n>     replace the 3-zone distance LUT with a single shift N>>n everywhere

Aggregation is SCENARIO-EQUAL (locked decision 12): the four S5 rolls are averaged into
one S5 score first, so a scenario does not gain weight just by being swept more finely.

    python -m tools.ablation_ours              # run + write CSV + figure
    python -m tools.ablation_ours --no-plot
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from algorithms.ours import OursAdaptiveGlare
from config import RESULTS_DIR
from evaluation import metrics as M
from evaluation.runner import CANONICAL_SCENES, build_scene_data, run_algorithm

OUT_CSV = os.path.join(RESULTS_DIR, "ablation_ours.csv")
OUT_FIG = os.path.join(RESULTS_DIR, "figures", "ablation_ours.png")

# name -> (constructor kwargs, one-line description for the CSV/figure)
VARIANTS = {
    "full":           ({}, "shipped algorithm"),
    "single_layer":   ({"two_layer": False}, "Stage 3 as one per-channel test"),
    "no_condA":       ({"disable_conds": "A"}, "no saturation test"),
    "no_condB":       ({"disable_conds": "B"}, "no Stage-3 2nd-peak re-test"),
    "no_condC":       ({"disable_conds": "C"}, "no neighbour continuity"),
    "no_peak2_order": ({"farther_peak2_only": False}, "peak_2 may sit in front"),
    "isat_fix2":      ({"fixed_isat_shift": 2}, "fixed I_sat = N>>2"),
    "isat_fix3":      ({"fixed_isat_shift": 3}, "fixed I_sat = N>>3"),
    "isat_fix4":      ({"fixed_isat_shift": 4}, "fixed I_sat = N>>4"),
    "isat_fix5":      ({"fixed_isat_shift": 5}, "fixed I_sat = N>>5"),
    "isat_fix6":      ({"fixed_isat_shift": 6}, "fixed I_sat = N>>6"),
}

METRICS = ["depth_rmse", "background_recall", "miou", "ghost_point_count"]


def _scenario(scene_name):
    """Map a benchmark scene to its scenario key (the four S5 rolls collapse to one)."""
    return "s5" if scene_name.startswith("s5_rot") else scene_name


def run_ablation(verbose=True):
    """Run every variant on every canonical scene. Returns a list of per-scene rows."""
    rows = []
    for scene_name in CANONICAL_SCENES:
        sd = build_scene_data(scene_name)
        # B1 is the naive baseline background_recall is measured against, and it also
        # defines the common valid mask together with the variants (all-valid in practice,
        # since OURS always emits a depth -- kept so the scoring path matches runner.py).
        b1 = run_algorithm("b1", sd)
        results = {}
        for vname, (kwargs, _) in VARIANTS.items():
            results[vname] = OursAdaptiveGlare(**kwargs).run(sd.histogram, sd.config)
        common = M.common_valid_mask(list(results.values()) + [b1], sd.ground_truth)
        if verbose:
            print(f"\n[{scene_name}]")
        for vname, res in results.items():
            mt = M.compute_all(res, sd.ground_truth, common_mask=common,
                               baseline_depth=b1.depth_map)
            row = {"scene": scene_name, "scenario": _scenario(scene_name),
                   "variant": vname, "description": VARIANTS[vname][1],
                   "glare_pixels": int(res.glare_flag.sum()),
                   "latency_us": res.latency_us,
                   **{k: mt[k] for k in METRICS}}
            rows.append(row)
            if verbose:
                print(f"  {vname:15s} rmse={row['depth_rmse']:7.3f}  "
                      f"recall={row['background_recall']:.3f}  "
                      f"mIoU={row['miou']:.3f}  ghost={row['ghost_point_count']:5d}  "
                      f"flag={row['glare_pixels']:6d}")
    return rows


def aggregate(rows, scenarios=None):
    """Scenario-equal aggregation: mean within a scenario first, then across scenarios."""
    variants = list(VARIANTS)
    scen_all = sorted({r["scenario"] for r in rows})
    scenarios = scenarios or scen_all
    out = {}
    for v in variants:
        per_scen = []
        for s in scenarios:
            vals = {m: [r[m] for r in rows if r["variant"] == v and r["scenario"] == s]
                    for m in METRICS}
            per_scen.append({m: np.nanmean(vals[m]) if vals[m] else np.nan
                             for m in METRICS})
        out[v] = {m: float(np.nanmean([p[m] for p in per_scen])) for m in METRICS}
    return out


def write_csv(rows, agg_all, agg_glare, path=OUT_CSV):
    import csv
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = ["scene", "scenario", "variant", "description", "depth_rmse",
              "background_recall", "miou", "ghost_point_count", "glare_pixels",
              "latency_us"]
    all_rows = list(rows)
    # aggregate rows are appended with scene='MEAN_*' so the CSV is self-contained
    for tag, agg in (("MEAN_all_scenarios", agg_all), ("MEAN_glare_scenarios", agg_glare)):
        for v, mt in agg.items():
            all_rows.append({"scene": tag, "scenario": tag, "variant": v,
                             "description": VARIANTS[v][1], "glare_pixels": "",
                             "latency_us": "", **mt})
    try:
        f = open(path, "w", newline="")
    except PermissionError:
        print(f"  [WARN] {path} is locked (open in Excel?) - not written.")
        return None
    with f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in all_rows:
            w.writerow({k: r.get(k, "") for k in fields})
    return path


def plot(agg_glare, path=OUT_FIG):
    """Bar chart of the glare-scenario means, deltas relative to the full pipeline."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from plots.ch5_style import set_ch5_style, C

    set_ch5_style()
    variants = list(VARIANTS)
    short = {"full": "full\n(shipped)", "single_layer": "single-layer\nStage 3",
             "no_condA": "no cond_A", "no_condB": "no cond_B", "no_condC": "no cond_C",
             "no_peak2_order": "no peak$_2$\nordering"}
    labels = [short.get(v, v.replace("isat_fix", "I$_{sat}$ = N>>")) for v in variants]
    fig, axes = plt.subplots(1, 3, figsize=(22, 7))
    panels = [("depth_rmse", "Depth RMSE (m)", False),
              ("background_recall", "Background recall", True),
              ("miou", "mIoU", True)]
    for ax, (metric, ylabel, higher_better) in zip(axes, panels):
        vals = [agg_glare[v][metric] for v in variants]
        ref = agg_glare["full"][metric]
        # colour: green where the ablation is no worse than the full pipeline, orange where it hurts
        worse = [(x > ref if not higher_better else x < ref) for x in vals]
        colors = [C['truth'] if v == "full" else (C['glare'] if w else C['filtered'])
                  for v, w in zip(variants, worse)]
        ax.bar(range(len(variants)), vals, color=colors)
        ax.axhline(ref, color=C['truth'], ls="--", lw=2.0, alpha=0.7)
        ax.set_xticks(range(len(variants)))
        ax.set_xticklabels(labels, rotation=60, ha="right", fontsize=13)
        ax.set_ylabel(ylabel)
        ax.grid(axis="x", visible=False)
    fig.suptitle("OURS ablation - scenario-equal mean over the glare scenarios "
                 "(S2, S3, S5, S6);  dashed = full pipeline", fontsize=20)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-plot", action="store_true")
    args = ap.parse_args()

    rows = run_ablation()
    agg_all = aggregate(rows)
    # S1 has no glare and S4 is the heavy-ambient point where OURS collapses to B1, so a
    # glare-only mean is what actually separates the variants; both are reported.
    agg_glare = aggregate(rows, scenarios=["s2_single_hr", "s3_multi_object", "s5",
                                           "s6_range_res"])

    print("\n=== scenario-equal mean, glare scenarios (S2/S3/S5/S6) ===")
    print(f"{'variant':16s} {'rmse':>8s} {'recall':>8s} {'mIoU':>8s} {'ghost':>8s}")
    for v in VARIANTS:
        m = agg_glare[v]
        print(f"{v:16s} {m['depth_rmse']:8.3f} {m['background_recall']:8.3f} "
              f"{m['miou']:8.3f} {m['ghost_point_count']:8.0f}")

    p = write_csv(rows, agg_all, agg_glare)
    if p:
        print(f"\nwrote {len(rows)} scene rows + aggregates -> {p}")
    if not args.no_plot:
        print(f"figure -> {plot(agg_glare)}")


if __name__ == "__main__":
    main()
