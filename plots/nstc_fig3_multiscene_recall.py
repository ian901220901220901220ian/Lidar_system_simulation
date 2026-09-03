# -*- coding: utf-8 -*-
"""
nstc_fig3_multiscene_recall.py - Figure 3 of the NSTC proposal, rebuilt from the real benchmark.

The version in v4 of the proposal carried placeholder numbers (CoM 8-12%, proposed 24-31%).
The measured result is much sharper: the strongest-echo CoM baseline recovers ZERO background
in every glare scene -- not a tuning shortfall but a structural property of a single-target
output frame -- while the proposed in-histogram pipeline recovers 71-95%, close to the two
post-processing ceilings that cost four orders of magnitude more latency.

Every bar is read from the committed result CSVs; nothing here is typed in by hand.

Run:  .venv-figs/Scripts/python.exe -m plots.nstc_fig3_multiscene_recall
Out:  figures/nstc/fig3_multiscene_recall.png  (300 DPI)
"""

import csv
import io
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BENCH = os.path.join(ROOT, "results", "benchmark.csv")
PREVIEW = os.path.join(ROOT, "results", "preview_eval_overall.csv")
OUT = os.path.join(ROOT, "figures", "nstc", "fig3_multiscene_recall.png")

# algorithm -> (legend label, face colour, hatch)
ALGOS = [
    ("b1",   "Baseline CoM (strongest echo, 0.88 $\\mu$s)",       "#8c8c8c", None),
    ("b2",   "OS-CFAR (13 $\\mu$s)",                              "#cfcfcf", None),
    ("ours", "Proposed: adaptive glare + multi-echo (1.31 $\\mu$s)", "#2e6db4", None),
    ("b3",   "UDF point-cloud post-proc. (69 ms)",                "#a9c6e4", "//"),
    ("b4",   "U-Net post-proc. (30 ms)",                          "#dbe5f1", "\\\\"),
]

GROUPS = [
    ("S2\nSingle HR Target",                      ["s2_single_hr"]),
    ("S3\nMulti-Object",                          ["s3_multi_object"]),
    ("S5\nLateral Stripes\n(mean of 4 roll angles)",
     ["s5_rot0", "s5_rot30", "s5_rot60", "s5_rot90"]),
    ("S6\nStacked Fore/Back",                     ["s6_range_res"]),
    ("120-Scene Set\n(distribution mean)",        ["__preview__"]),
]

EDGE = "#1f3864"


def _load():
    """recall[group][algo] in percent, averaged over the scenes of the group."""
    bench = {}
    with io.open(BENCH, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            bench[(r["scene"], r["algorithm"])] = float(r["background_recall"])
    preview = {}
    with io.open(PREVIEW, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            preview[r["algorithm"]] = float(r["background_recall"])

    table = {}
    for label, scenes in GROUPS:
        table[label] = {}
        for algo, _, _, _ in ALGOS:
            if scenes == ["__preview__"]:
                table[label][algo] = 100.0 * preview[algo]
            else:
                table[label][algo] = 100.0 * np.mean([bench[(s, algo)] for s in scenes])
    return table


def build():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif"],
        "mathtext.fontset": "dejavuserif",
        "hatch.linewidth": 0.7,
    })
    table = _load()

    n_g, n_a = len(GROUPS), len(ALGOS)
    bar_w = 0.15
    x = np.arange(n_g)

    fig, ax = plt.subplots(figsize=(12, 5.6), facecolor="white")
    fig.subplots_adjust(left=0.075, right=0.985, top=0.80, bottom=0.20)

    for i, (algo, label, colour, hatch) in enumerate(ALGOS):
        vals = [table[g][algo] for g, _ in GROUPS]
        pos = x + (i - (n_a - 1) / 2) * bar_w
        ax.bar(pos, vals, bar_w, label=label, facecolor=colour, edgecolor=EDGE,
               linewidth=0.9, hatch=hatch, zorder=3)
        for px, v in zip(pos, vals):
            txt = f"{v:.0f}" if v >= 10 else f"{v:.1f}"
            ax.text(px, v + 1.6, txt, ha="center", va="bottom", fontsize=8.5, zorder=4)

    ax.set_ylabel("Background Point Recall Rate (%)", fontsize=13)
    ax.set_ylim(0, 112)
    ax.set_yticks(np.arange(0, 101, 20))
    ax.set_xticks(x)
    ax.set_xticklabels([g for g, _ in GROUPS], fontsize=11.5)
    ax.tick_params(axis="y", labelsize=11)
    ax.set_axisbelow(True)
    ax.grid(axis="y", linestyle="--", linewidth=0.6, color="#c0c0c0", zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

    ax.set_title("Multi-Scene Benchmark of Background Recovery\n"
                 "(5 algorithms, known ground truth, digital-twin platform)",
                 fontsize=15, fontweight="bold", pad=44)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.145), ncol=3,
              fontsize=10, frameon=False, handlelength=1.6, columnspacing=1.4)

    # The CoM bars are exactly zero, so they draw as nothing -- say so rather than
    # letting the reader read the blank as a missing series.
    fig.text(0.5, 0.035,
             "The baseline CoM bars are exactly zero in every glare scene: a single-target "
             "output frame reports only the strongest echo,\nso the occluded background is "
             "absent from its output by construction. Post-processing methods reach a higher "
             "ceiling at $10^4\\times$ the latency.",
             ha="center", va="bottom", fontsize=9.5, color="#333333", linespacing=1.5)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=300, facecolor="white")
    plt.close(fig)

    print("wrote", OUT)
    for g, _ in GROUPS:
        print(g.replace("\n", " "), {a: round(table[g][a], 2) for a, _, _, _ in ALGOS})


if __name__ == "__main__":
    build()
