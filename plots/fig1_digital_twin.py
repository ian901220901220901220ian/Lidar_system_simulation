# -*- coding: utf-8 -*-
"""
fig1_digital_twin.py - Horizontal flow diagram of the high-fidelity LiDAR digital-twin pipeline.

Five stages left to right (photon budget -> scene/PSF -> SPAD+TDC -> histogram -> algorithm),
plus a red dashed closed-loop arrow running back from the algorithm to the scene model: the
ground truth produced alongside every render is what closes the validation loop.

Run:  .venv-figs/Scripts/python.exe -m plots.fig1_digital_twin
Out:  figures/fig1_digital_twin.png  (300 DPI)
"""

import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "figures", "fig1_digital_twin.png")

FILL = "#dbe5f1"      # light steel blue
EDGE = "#1f4e79"      # dark blue
LOOP = "#c00000"      # feedback red

STAGES = [
    "Laser Photon\nBudget\n(Poisson)",
    "Scene + PSF Model\n(Blooming /\nMulti-Echo)",
    "SPAD + TDC\nBit-True Model",
    "ToF Histogram\nGeneration",
    "Adaptive Glare /\nMulti-Echo\nAlgorithm",
]

# --- layout in data coordinates (figure is 12 x 4) ---
BOX_W, BOX_H = 1.85, 1.30
Y_MID = 2.35                      # vertical centre of the box row
MARGIN = 0.25
SPAN = 12.0 - 2 * MARGIN
PITCH = (SPAN - BOX_W) / (len(STAGES) - 1)
CENTRES = [MARGIN + BOX_W / 2 + i * PITCH for i in range(len(STAGES))]

Y_TOP = Y_MID + BOX_H / 2
Y_BOT = Y_MID - BOX_H / 2
Y_LOOP = 0.80                     # height of the horizontal feedback run


def build():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif"],
    })

    fig = plt.figure(figsize=(12, 4), facecolor="white")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 4)
    ax.set_facecolor("white")
    ax.axis("off")

    # --- stage boxes ---
    for cx, label in zip(CENTRES, STAGES):
        ax.add_patch(FancyBboxPatch(
            (cx - BOX_W / 2, Y_BOT), BOX_W, BOX_H,
            boxstyle="round,pad=0,rounding_size=0.14",
            facecolor=FILL, edgecolor=EDGE, linewidth=1.8, zorder=2,
        ))
        ax.text(cx, Y_MID, label, ha="center", va="center",
                fontsize=11.5, color="black", linespacing=1.45, zorder=3)

    # --- forward arrows between consecutive stages ---
    for left, right in zip(CENTRES[:-1], CENTRES[1:]):
        ax.annotate(
            "", xy=(right - BOX_W / 2, Y_MID), xytext=(left + BOX_W / 2, Y_MID),
            arrowprops=dict(arrowstyle="-|>", color="black", linewidth=1.6,
                            shrinkA=1.5, shrinkB=1.5, mutation_scale=16),
            zorder=1,
        )

    # --- closed-loop feedback: stage 5 down, back left, up into stage 2 ---
    x_from, x_to = CENTRES[4], CENTRES[1]
    loop_kw = dict(color=LOOP, linewidth=1.6, linestyle=(0, (6, 4)),
                   solid_capstyle="butt", zorder=1)
    ax.plot([x_from, x_from], [Y_BOT, Y_LOOP], **loop_kw)
    ax.plot([x_from, x_to], [Y_LOOP, Y_LOOP], **loop_kw)
    ax.annotate(
        "", xy=(x_to, Y_BOT), xytext=(x_to, Y_LOOP),
        arrowprops=dict(arrowstyle="-|>", color=LOOP, linewidth=1.6,
                        linestyle=(0, (6, 4)), shrinkA=0, shrinkB=1.5,
                        mutation_scale=16),
        zorder=1,
    )
    ax.text((x_from + x_to) / 2, Y_LOOP + 0.16,
            "Closed-Loop Validation (Ground Truth)",
            ha="center", va="bottom", fontsize=11.5, color=LOOP, style="italic")

    # --- title ---
    ax.text(6.0, 3.62, "High-Fidelity LiDAR Digital Twin Pipeline",
            ha="center", va="center", fontsize=16, fontweight="bold", color="black")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=300, facecolor="white")
    plt.close(fig)
    print("wrote", OUT)


if __name__ == "__main__":
    build()
