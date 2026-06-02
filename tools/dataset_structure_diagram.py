# -*- coding: utf-8 -*-
"""
dataset_structure_diagram.py - Render the proposed dataset structure as a tree.

Draws the generation factors (two families A/B) + per-scene output schema as a
labeled tree and saves a PNG into data/ (so the structure lives next to the
dataset). Re-run after editing the structure. Labels are English to avoid CJK
font tofu in matplotlib.

Run:
    python -m tools.dataset_structure_diagram
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

from config import PROJECT_ROOT

OUT = os.path.join(PROJECT_ROOT, "data", "dataset_structure.png")

# (label, list-of-leaf-strings) for the two scene families.
FAMILY_A = ("(A) Factor-sampled scenes\ngeneral glare + training variety", [
    "n_objects : 1-4",
    "n_hr : 1 .. n_objects",
    "role x overlap : front/back , 0.2-0.8\n[overlap TRIGGERS glare/recovery]",
    "orientation : roll th {0,30,45,60,90}\ntilt phi [0,45] deg (lean back)",
    "depth d : 3 - 28 m",
    "shape : square | rect | circle | ellipse",
    "size(px) : S 8-18 | M 18-35 | L 35-55",
    "reflectivity : HR .95 | mid .4 | low .25",
    "background : wall 24-28m | open(>30m)",
    "ambient : ~3000 kcps (fixed)",
])
FAMILY_B = ("(B) Resolution sweep\npairs at SAME depth -> d_min(R)", [
    "range R : 3 , 5 , 7.5 , 10 , 15 m",
    "gap g : 50,30,20,15,10,8,6,4,2,1 cm",
    "shape : 4 types",
    "roll th : {0,30,45,60,90} deg",
    "tilt phi : same on both stripes",
    "=> 5 x 10 x 4 x 5 = 1000 pairs",
])

OUTPUT_TEXT = (
    "Per-scene output (every sample)\n"
    "---------------------------------\n"
    ".npz arrays:\n"
    "  histogram          (H,W,T) int32\n"
    "  true_distance      (H,W)   float32\n"
    "  object_id          (H,W)   int16\n"
    "  is_hr              (H,W)   bool\n"
    "  is_glare_affected  (H,W)   bool\n"
    "  is_mixed_pixel     (H,W)   bool\n"
    "  layer_distances    (H,W,2) float32\n"
    "  gap_region         (H,W)   bool   <- NEW (d_min)\n"
    "\n"
    "manifest.json entry:\n"
    "  objects:[{shape, depth, roll_deg, tilt_deg,\n"
    "            size_px:[w,h], rho, is_hr, role,\n"
    "            overlap_frac}, ...]\n"
    "  kind(factor|pair), gap_cm, resolvable_gt,\n"
    "  n_objects, n_hr, background_z, ambient, split"
)

C_ROOT = "#37474f"
C_A = "#5b8def"
C_B = "#e8443b"
C_LEAF = "#eceff1"
C_OUT = "#2e7d32"


def _box(ax, x, y, w, h, text, face, fontcolor="black", fontsize=9, weight="normal"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.06",
                                facecolor=face, edgecolor="black", linewidth=1.0))
    ax.text(x, y, text, ha="center", va="center", fontsize=fontsize,
            color=fontcolor, weight=weight, linespacing=1.25)


def _connect(ax, x0, y0, x1, y1, color="#607d8b"):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), arrowstyle="-",
                                 connectionstyle="arc3,rad=0.0",
                                 color=color, linewidth=1.0, alpha=0.8))


def render(out=OUT):
    fig, ax = plt.subplots(figsize=(17, 11))
    ax.set_xlim(0, 20)
    ax.set_ylim(0, 22)
    ax.axis("off")

    # --- root ---
    rx, ry = 1.7, 11.0
    _box(ax, rx, ry, 3.0, 1.3, "LiDAR Glare\nDataset", C_ROOT, "white", 12, "bold")

    # --- family A (upper) ---
    ax_x, ax_y = 5.6, 16.5
    _box(ax, ax_x, ax_y, 4.2, 1.5, FAMILY_A[0], C_A, "white", 10, "bold")
    _connect(ax, rx + 1.5, ry, ax_x - 2.1, ax_y, C_A)
    leaves = FAMILY_A[1]
    top, bot = 21.0, 7.5
    ys = [top - i * (top - bot) / (len(leaves) - 1) for i in range(len(leaves))]
    for txt, y in zip(leaves, ys):
        lx = 11.2
        _box(ax, lx, y, 5.6, 1.15, txt, C_LEAF, "black", 8.5)
        _connect(ax, ax_x + 2.1, ax_y, lx - 2.8, y, C_A)

    # --- family B (lower) ---
    bx_x, bx_y = 5.6, 4.0
    _box(ax, bx_x, bx_y, 4.2, 1.5, FAMILY_B[0], C_B, "white", 10, "bold")
    _connect(ax, rx + 1.5, ry, bx_x - 2.1, bx_y, C_B)
    leavesB = FAMILY_B[1]
    topB, botB = 6.8, 0.8
    ysB = [topB - i * (topB - botB) / (len(leavesB) - 1) for i in range(len(leavesB))]
    for txt, y in zip(leavesB, ysB):
        lx = 11.2
        _box(ax, lx, y, 5.6, 1.0, txt, C_LEAF, "black", 8.5)
        _connect(ax, bx_x + 2.1, bx_y, lx - 2.8, y, C_B)

    # --- per-scene output schema (right panel) ---
    ox, oy = 17.4, 11.0
    ax.add_patch(FancyBboxPatch((ox - 2.5, oy - 6.2), 5.0, 12.4,
                                boxstyle="round,pad=0.05,rounding_size=0.1",
                                facecolor="#f1f8e9", edgecolor=C_OUT, linewidth=1.6))
    ax.text(ox, oy, OUTPUT_TEXT, ha="center", va="center", fontsize=8.0,
            family="monospace", color="#1b3a1b", linespacing=1.4)
    # both families feed the output schema
    _connect(ax, 14.0, ys[len(ys) // 2], ox - 2.5, oy + 2.0, C_OUT)
    _connect(ax, 14.0, ysB[len(ysB) // 2], ox - 2.5, oy - 2.0, C_OUT)

    ax.set_title("Dataset structure (proposal v2) - basic shapes, rotation + tilt, "
                 "resolution focus", fontsize=13, weight="bold")
    fig.tight_layout()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")
    return out


if __name__ == "__main__":
    render()
