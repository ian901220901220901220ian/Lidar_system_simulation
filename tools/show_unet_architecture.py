# -*- coding: utf-8 -*-
"""
show_unet_architecture.py - B4 MiniUNet architecture schematic (advisor TODO #7).

Draws the 3-level U-Net as a U-shape: encoder (down), bottleneck, decoder (up), with skip
connections, channel counts and spatial sizes per stage, the multi-echo input stack and the
residual (tanh) output head. Replaces the text-heavy B4 slide with one visual anchor.

Output -> results/figures/unet_architecture.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

from config import SYSTEM_CONFIG, PROJECT_ROOT
from training.b4_data import K_ECHO
from training.models import MiniUNet, count_params
from evaluation.plots import set_paper_style

set_paper_style()

BASE = 24
N_PARAMS = count_params(MiniUNet(in_ch=2 * K_ECHO, base=BASE, out_ch=1, residual=True))
MAXR = SYSTEM_CONFIG["max_range_m"]

# grayscale palette (paper figure: no colour; stage role shown by position + labels)
C_ENC = "white"     # encoder
C_BOT = "white"     # bottleneck
C_DEC = "white"     # decoder
C_IN = "#e8e8e8"    # input (light gray)
C_OUT = "white"     # output head
EDGE = "black"
TXT = "black"

# level y-centres (the "U": deeper = lower) and box heights (taller = larger spatial map)
LY = {0: 5.0, 1: 3.5, 2: 2.15}
LH = {0: 1.9, 1: 1.25, 2: 0.8}      # 128 / 64 / 32


def _w(ch):
    """box width grows with channel count."""
    return 0.42 + ch / 96.0 * 0.62


def _box(ax, x, level, ch, spatial, color, label):
    """Draw one feature-map block centred at (x, LY[level]); return (left, right, cy, half_h)."""
    h = LH[level]
    w = _w(ch)
    cy = LY[level]
    ax.add_patch(FancyBboxPatch((x - w / 2, cy - h / 2), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.05",
                                linewidth=1.4, edgecolor=EDGE,
                                facecolor=color, zorder=3))
    ax.text(x, cy, label, ha="center", va="center", fontsize=8.4,
            color=TXT, fontweight="bold", zorder=4)
    ax.text(x, cy + h / 2 + 0.16, f"{spatial}", ha="center", va="bottom",
            fontsize=8.2, color=TXT, zorder=4)
    return x - w / 2, x + w / 2, cy, h / 2


def _arrow(ax, x0, y0, x1, y1, color="#333333", style="-", lw=1.8, ls="-"):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1),
                                 arrowstyle=style, mutation_scale=14,
                                 linewidth=lw, color=color, linestyle=ls, zorder=2))


def main():
    fig, ax = plt.subplots(figsize=(13.5, 6.4))

    # x positions per stage
    X = {"in": 0.7, "e1": 2.2, "e2": 3.7, "bott": 5.2, "d2": 6.7, "d1": 8.2, "out": 9.7}

    # --- input multi-echo stack (drawn as offset cards) ---
    for i in range(3):
        off = 0.07 * (2 - i)
        ax.add_patch(FancyBboxPatch((X["in"] - 0.33 + off, LY[0] - 0.95 + off), 0.66, 1.9,
                                    boxstyle="round,pad=0.02,rounding_size=0.05",
                                    linewidth=1.2, edgecolor=EDGE,
                                    facecolor=C_IN, zorder=3 + i))
    ax.text(X["in"], LY[0], "input\n6 ch", ha="center", va="center",
            fontsize=8.6, color=TXT, fontweight="bold", zorder=8)
    ax.text(X["in"], LY[0] + 1.15, "128×128", ha="center", va="bottom",
            fontsize=8.2, color=TXT, zorder=8)
    ax.text(X["in"], LY[0] - 1.25,
            f"top-{K_ECHO} echoes\n× (depth, intensity)\nch0 = B1 strongest",
            ha="center", va="top", fontsize=7.8, color=TXT, style="italic")

    # --- encoder / bottleneck / decoder blocks ---
    e1 = _box(ax, X["e1"], 0, BASE, "128²", C_ENC, f"e1\n{BASE} ch")
    e2 = _box(ax, X["e2"], 1, BASE * 2, "64²", C_ENC, f"e2\n{BASE*2} ch")
    bo = _box(ax, X["bott"], 2, BASE * 4, "32²", C_BOT, f"bottleneck\n{BASE*4} ch")
    d2 = _box(ax, X["d2"], 1, BASE * 2, "64²", C_DEC, f"d2\n{BASE*2} ch")
    d1 = _box(ax, X["d1"], 0, BASE, "128²", C_DEC, f"d1\n{BASE} ch")

    # --- output head ---
    ax.add_patch(FancyBboxPatch((X["out"] - 0.3, LY[0] - 0.7), 0.6, 1.4,
                                boxstyle="round,pad=0.02,rounding_size=0.05",
                                linewidth=1.4, edgecolor=EDGE,
                                facecolor=C_OUT, zorder=3))
    ax.text(X["out"], LY[0], "1×1\nconv\n→ tanh", ha="center", va="center",
            fontsize=7.8, color=TXT, fontweight="bold", zorder=4)
    ax.text(X["out"], LY[0] + 0.85, "128²", ha="center", va="bottom",
            fontsize=8.2, color=TXT)

    # --- forward-flow arrows ---
    _arrow(ax, X["in"] + 0.35, LY[0], e1[0], LY[0])                       # input -> e1
    _arrow(ax, e1[1], LY[0] - 0.4, e2[0], LY[1] + 0.3)                    # e1 -pool-> e2
    _arrow(ax, e2[1], LY[1] - 0.35, bo[0], LY[2] + 0.25)                  # e2 -pool-> bott
    _arrow(ax, bo[1], LY[2] + 0.25, d2[0], LY[1] - 0.35)                  # bott -up-> d2
    _arrow(ax, d2[1], LY[1] + 0.3, d1[0], LY[0] - 0.4)                    # d2 -up-> d1
    _arrow(ax, d1[1], LY[0], X["out"] - 0.32, LY[0])                      # d1 -> out

    # pool / upconv annotations
    ax.text((e1[1] + e2[0]) / 2 + 0.15, (LY[0] + LY[1]) / 2 + 0.05, "maxpool ↓2",
            fontsize=7.6, color=TXT, rotation=-32, ha="center")
    ax.text((e2[1] + bo[0]) / 2 + 0.15, (LY[1] + LY[2]) / 2, "maxpool ↓2",
            fontsize=7.6, color=TXT, rotation=-32, ha="center")
    ax.text((bo[1] + d2[0]) / 2 - 0.15, (LY[2] + LY[1]) / 2, "up-conv ↑2",
            fontsize=7.6, color=TXT, rotation=32, ha="center")
    ax.text((d2[1] + d1[0]) / 2 - 0.15, (LY[1] + LY[0]) / 2 + 0.05, "up-conv ↑2",
            fontsize=7.6, color=TXT, rotation=32, ha="center")

    # --- skip connections (dashed) ---
    for (src, dst, ly) in [(e1, d1, LY[0]), (e2, d2, LY[1])]:
        y = ly + (LH[0 if ly == LY[0] else 1] / 2) + 0.42
        _arrow(ax, src[0] + (src[1] - src[0]) / 2, src[2] + (src[3]),
               dst[0] + (dst[1] - dst[0]) / 2, dst[2] + dst[3],
               color=TXT, lw=1.3, ls=(0, (5, 3)))
    ax.text((X["e1"] + X["d1"]) / 2, LY[0] + 1.45, "skip-connections (concat)",
            ha="center", fontsize=8, color=TXT, style="italic")
    ax.text((X["e2"] + X["d2"]) / 2, LY[1] + 1.05, "concat",
            ha="center", fontsize=7.6, color=TXT, style="italic")

    # --- residual reconstruction note ---
    ax.text(X["out"], LY[0] - 1.15,
            "residual\n(× max_range)", ha="center", va="top",
            fontsize=7.8, color=TXT, fontweight="bold")
    ax.annotate(
        r"$\mathrm{depth} = \mathrm{B1}_{\mathrm{depth}} + \tanh(\cdot)\times %.0f\,\mathrm{m}$" % MAXR,
        xy=(0.5, 0.045), xycoords="figure fraction", ha="center", fontsize=11.5,
        bbox=dict(boxstyle="round,pad=0.4", fc="#f3f3f3", ec="#cccccc"))

    # --- region labels (replace colour legend: role shown by position) ---
    ax.text((X["e1"] + X["e2"]) / 2, 1.05, "Encoder", ha="center", fontsize=10,
            fontweight="bold", color=TXT)
    ax.text(X["bott"], 1.05, "Bottleneck", ha="center", fontsize=10,
            fontweight="bold", color=TXT)
    ax.text((X["d2"] + X["d1"]) / 2, 1.05, "Decoder", ha="center", fontsize=10,
            fontweight="bold", color=TXT)
    ax.text((X["e1"] + X["d1"]) / 2, 0.5,
            "each block:  Conv 3×3 (×2) + BatchNorm + ReLU",
            ha="center", fontsize=8.6, color=TXT, style="italic")

    ax.set_title(f"B4 MiniUNet — 3-level grid U-Net  (base={BASE}, {N_PARAMS:,} params, "
                 f"residual depth correction)", fontsize=13)
    ax.set_xlim(-0.1, 10.4)
    ax.set_ylim(-0.1, 7.2)
    ax.axis("off")

    out_dir = os.path.join(PROJECT_ROOT, "results", "figures")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "unet_architecture.png")
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("wrote", out, f"| {N_PARAMS:,} params")


if __name__ == "__main__":
    main()
