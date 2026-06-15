# -*- coding: utf-8 -*-
"""
dataset_structure_diagram.py - Render the dataset structure (12 scene TYPES) as a chart.

Draws the T0-T11 taxonomy (grouped by family), the per-scene tunable factors, the
per-scene output schema, and the geometry features. Saves a PNG into results/figures/.
Labels are English to avoid CJK tofu in matplotlib.

Run:  python -m tools.dataset_structure_diagram
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

from config import get_figures_dir

OUT = os.path.join(get_figures_dir(), "dataset_structure.png")

TYPES = [
    ("T0  flat",             "background only - negative", "#9e9e9e"),
    ("T1  single HR",        "basic glare + recall (S2)", "#e8443b"),
    ("T2  single normal",    "negative: don't over-clean", "#9e9e9e"),
    ("T3  2HR overlap",      "double glare + range res", "#e8443b"),
    ("T4  HR front+norm back", "glare HIDES weak target *", "#d81b60"),
    ("T5  2normal overlap",  "range res (no-glare ctrl)", "#5b8def"),
    ("T6  multi (2-4)",      "cluttered (S3)", "#e8443b"),
    ("T7  2HR lateral +roll","lateral res + glare (S5)", "#e8443b"),
    ("T8  2norm lateral +roll","lateral res (no-glare ctrl)", "#5b8def"),
    ("T9  HR+norm lat +roll","mixed lateral res", "#d81b60"),
    ("T10 open road",        "no near wall - generalize *", "#fb8c00"),
    ("T11 norm front+HR back","glare BEHIND weak target *", "#d81b60"),
]

FACTORS = (
    "Per-scene tunable factors (sampled)\n"
    "-----------------------------------\n"
    "depth        : 3 - 20 m (open: bg>30m)\n"
    "shape        : square | rect | disk | cyl\n"
    "size(px)     : S 8-18 | M 18-35 | L 35-55\n"
    "overlap      : front offset, frac 0.35-1.0\n"
    "lateral gap  : 50,30,20,15,10,8,6,4,2,1 cm\n"
    "roll (T7-9)  : 0 / 30 / 45 / 60 / 90 deg\n"
    "reflectivity : HR (retro) | normal .40\n"
    "ambient      : ~4200 kcps (28m wall SNR=4)\n"
    "\n"
    "INVARIANT per type ENFORCED by build:\n"
    " overlap always overlaps in image cols;\n"
    " lateral always leaves the gap; HR types\n"
    " always contain an HR glare source."
)

OUTPUT = (
    "Per-scene .npz (histogram = SUPERSET)\n"
    "-------------------------------------\n"
    "  histogram          (H,W,T) int32\n"
    "  true_distance      (H,W)   f32\n"
    "  object_id          (H,W)   i16\n"
    "  is_hr / glare / mixed (H,W) bool\n"
    "  layer_distances    (H,W,2) f32\n"
    "\n"
    "multi-echo point cloud is DERIVED from\n"
    "the histogram (base.extract_top_k_echoes,\n"
    "top-4) at B3/B4 train/eval time - NOT\n"
    "stored (redundant + would go stale).\n"
    "\n"
    "full set: one subfolder per type +\n"
    "manifest.json (path, type, split, factors).\n"
    "preview/inference: 10 per type, FLAT in\n"
    "data_preview/ (.npz + .png each)."
)

PLANNED = ("Geometry: analytic raycaster, primitives = plane / box / cylinder / disk\n"
           "(circle+ellipse). In-plane ROLL implemented for plane/disk (used by T7-9);\n"
           "cylinder roll + out-of-plane tilt are not modelled.")


def _box(ax, x, y, w, h, text, face, fc="black", fs=9, weight="normal", ha="center"):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.05",
                                facecolor=face, edgecolor="black", linewidth=1.0))
    # left-aligned text anchors at the box's LEFT edge (+pad), not its centre, so multi-line
    # monospace blocks stay INSIDE the box instead of overflowing to the right.
    tx = x if ha != "left" else (x - w / 2 + 0.25)
    ax.text(tx, y, text, ha=ha, va="center", fontsize=fs, color=fc, weight=weight,
            family="monospace" if ha == "left" else "sans-serif", linespacing=1.35)


def render(out=OUT):
    fig, ax = plt.subplots(figsize=(16, 11))
    ax.set_xlim(0, 20); ax.set_ylim(0, 23); ax.axis("off")
    _box(ax, 10, 22, 9, 1.1, "LiDAR Glare Dataset - 12 scene types (T0-T11)", "#37474f",
         "white", 13, "bold")

    # left column: the 12 types
    top, bot = 20.3, 2.0
    ys = [top - i * (top - bot) / (len(TYPES) - 1) for i in range(len(TYPES))]
    for (label, purpose, col), y in zip(TYPES, ys):
        _box(ax, 2.7, y, 4.8, 1.18, label, col, "white", 8.5, "bold")
        _box(ax, 8.1, y, 6.0, 1.18, purpose, "#eceff1", "black", 8.2)

    # right column: factors / output / planned (left-anchored so text stays inside)
    _box(ax, 15.6, 16.8, 8.4, 7.6, FACTORS, "#e3f2fd", "#0d47a1", 8.3, ha="left")
    _box(ax, 15.6, 8.3, 8.4, 8.2, OUTPUT, "#f1f8e9", "#1b5e20", 8.3, ha="left")
    _box(ax, 15.6, 2.6, 8.4, 2.4, PLANNED, "#fff3e0", "#e65100", 7.8, ha="left")

    ax.set_title("Dataset structure (v4): 12 typed scenes + enforced invariants + roll + derived multi-echo PC",
                 fontsize=12, weight="bold")
    fig.tight_layout()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out}")
    return out


if __name__ == "__main__":
    render()
