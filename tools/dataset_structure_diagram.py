# -*- coding: utf-8 -*-
"""
dataset_structure_diagram.py - Render the dataset structure (11 scene TYPES) as a chart.

Draws the T0-T10 taxonomy (grouped by family), the per-scene tunable factors, the
per-scene output schema, and the planned geometry extensions (rotation, circle/ellipse).
Saves a PNG into data/. Labels are English to avoid CJK tofu in matplotlib.

Run:  python -m tools.dataset_structure_diagram
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from config import PROJECT_ROOT

OUT = os.path.join(PROJECT_ROOT, "data", "dataset_structure.png")

TYPES = [
    ("T0  flat",            "background only - negative", "#9e9e9e"),
    ("T1  single HR",       "basic glare + recall (S2)", "#e8443b"),
    ("T2  single normal",   "negative: don't over-clean", "#9e9e9e"),
    ("T3  2HR overlap",     "double glare + range res (S6)", "#e8443b"),
    ("T4  HR front+norm back", "glare HIDES weak target *", "#d81b60"),
    ("T5  2normal overlap", "range res (no-glare ctrl)", "#5b8def"),
    ("T6  multi (2-4)",     "cluttered (S3)", "#e8443b"),
    ("T7  2HR lateral d",   "lateral res + glare (S5)", "#e8443b"),
    ("T8  2normal lateral d","lateral res (no-glare ctrl)", "#5b8def"),
    ("T9  HR+norm lateral d","mixed lateral res", "#d81b60"),
    ("T10 open road",       "no near wall - generalize *", "#fb8c00"),
]

FACTORS = (
    "Per-scene tunable factors (sampled)\n"
    "-----------------------------------\n"
    "depth        : 3 - 20 m (open: bg>30m)\n"
    "shape        : square | rect | box | cyl*\n"
    "size(px)     : S 8-18 | M 18-35 | L 35-55\n"
    "overlap      : front nested, frac 0.4-0.75\n"
    "lateral gap  : 50,30,20,15,10,8,6,4,2,1 cm\n"
    "reflectivity : HR .95 | normal .40\n"
    "ambient      : 2000 - 5000 kcps (varied)\n"
    "\n"
    "INVARIANT per type is ENFORCED by build\n"
    "(overlap always overlaps in image cols;\n"
    " lateral always leaves the gap; HR types\n"
    " always contain an HR glare source)."
)

OUTPUT = (
    "Per-scene .npz (histogram = SUPERSET)\n"
    "-------------------------------------\n"
    "  histogram          (H,W,T) int32\n"
    "  true_distance      (H,W)   f32\n"
    "  object_id          (H,W)   i16\n"
    "  is_hr/glare/veil/mixed (H,W) bool\n"
    "  layer_distances    (H,W,2) f32\n"
    "\n"
    "multi-echo point cloud is DERIVED from\n"
    "the histogram (base.extract_top_k_echoes,\n"
    "top-4) at B3/B4 train/eval time - NOT\n"
    "stored (would be redundant + go stale).\n"
    "\n"
    "layout: one subfolder per type +\n"
    "_montage_gtdepth.png / _montage_topdown.png\n"
    "manifest.json: path, type, split, factors"
)

PLANNED = ("Planned geometry extension (before full 5000-gen):\n"
           "  * rotation (roll th / tilt phi) and circle/ellipse shapes need a raycaster\n"
           "    upgrade (current primitives: axis-aligned plane / box / cylinder only).")


def _box(ax, x, y, w, h, text, face, fc="black", fs=9, weight="normal", ha="center"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.05",
                                facecolor=face, edgecolor="black", linewidth=1.0))
    ax.text(x, y, text, ha=ha, va="center", fontsize=fs, color=fc, weight=weight,
            family="monospace" if ha == "left" else "sans-serif", linespacing=1.35)


def render(out=OUT):
    fig, ax = plt.subplots(figsize=(16, 10))
    ax.set_xlim(0, 20); ax.set_ylim(0, 22); ax.axis("off")
    _box(ax, 10, 21, 9, 1.1, "LiDAR Glare Dataset - 11 scene types (T0-T10)", "#37474f",
         "white", 13, "bold")

    # left column: the 11 types
    top, bot = 19.3, 2.0
    ys = [top - i * (top - bot) / (len(TYPES) - 1) for i in range(len(TYPES))]
    for (label, purpose, col), y in zip(TYPES, ys):
        _box(ax, 2.6, y, 4.6, 1.25, label, col, "white", 9, "bold")
        _box(ax, 8.0, y, 6.0, 1.25, purpose, "#eceff1", "black", 8.5)

    # right column: factors / output / planned
    _box(ax, 15.6, 16.2, 8.0, 7.2, FACTORS, "#e3f2fd", "#0d47a1", 8.5, ha="left")
    _box(ax, 15.6, 8.0, 8.0, 8.0, OUTPUT, "#f1f8e9", "#1b5e20", 8.5, ha="left")
    _box(ax, 15.6, 2.4, 8.0, 2.0, PLANNED, "#fff3e0", "#e65100", 8.0, ha="left")

    ax.set_title("Dataset structure (v3): typed scenes + enforced invariants + derived multi-echo PC",
                 fontsize=12, weight="bold")
    fig.tight_layout()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")
    return out


if __name__ == "__main__":
    render()
