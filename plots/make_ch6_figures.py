# -*- coding: utf-8 -*-
"""Regenerate every Chapter-6 figure into figures/ch6_pic/ as PDF + PNG.

    python plots/make_ch6_figures.py             # all 13
    python plots/make_ch6_figures.py 6.2 6.9     # just these

Figures 6.1-6.5, 6.7 and 6.12 re-run the forward model, so a full pass takes a few
minutes. Everything else reads results/*.csv, which must be current -- regenerate it with
`python -m evaluation.runner --all` and `python -m tools.eval_preview` first if in doubt.
"""
import importlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# number -> module, in chapter order
FIGURES = {
    "6.1":  "plots.fig6_01_psf_inward_leak",
    "6.2":  "plots.fig6_02_survival_limit",
    "6.3":  "plots.fig6_03_s2_depth_matrix",
    "6.4":  "plots.fig6_04_glare_pixel_histogram",
    "6.5":  "plots.fig6_05_s1_s3_s6_matrix",
    "6.6":  "plots.fig6_06_by_type_bars",
    "6.7":  "plots.fig6_07_stripe_cases",
    "6.8":  "plots.fig6_08_ambient_degradation",
    "6.9":  "plots.fig6_09_dmin_curve",
    "6.10": "plots.fig6_10_cost_tradeoff",
    "6.11": "plots.fig6_11_radar",
    "6.12": "plots.fig6_12_edge_erosion",
    "6.13": "plots.fig6_13_b4_retrain",
}


def main():
    wanted = sys.argv[1:] or list(FIGURES)
    unknown = [w for w in wanted if w not in FIGURES]
    if unknown:
        raise SystemExit(f"unknown figure(s) {unknown}; have {list(FIGURES)}")

    failed = []
    for num in wanted:
        print(f"\n=== figure {num} ===")
        t0 = time.time()
        try:
            importlib.import_module(FIGURES[num]).main()
            print(f"  ({time.time() - t0:.1f} s)")
        except Exception as e:                       # keep going; report at the end
            print(f"  FAILED: {type(e).__name__}: {e}")
            failed.append(num)

    print(f"\n{len(wanted) - len(failed)}/{len(wanted)} figures written to figures/ch6_pic/")
    if failed:
        raise SystemExit(f"failed: {failed}")


if __name__ == "__main__":
    main()
