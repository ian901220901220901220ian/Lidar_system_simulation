# -*- coding: utf-8 -*-
"""Build an 11-panel montage of the dataset scene types (T00-T10).

One representative GT-depth map per type, labelled.  Used by the report deck
(slide "Structured dataset: 11 scene types").

    python -m tools.make_scene_montage
Out: results/report/scene_types_montage.png
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "results", "report", "scene_types_montage.png")

TYPES = [
    ("T00_flat",            "T0  Flat background"),
    ("T01_single_hr",       "T1  Single HR"),
    ("T02_single_normal",   "T2  Single normal"),
    ("T03_2hr_overlap",     "T3  2x HR overlap"),
    ("T04_hr_front_normal", "T4  HR front + normal"),
    ("T05_2normal_overlap", "T5  2x normal overlap"),
    ("T06_multi",           "T6  Multi-object"),
    ("T07_2hr_lateral",     "T7  2x HR lateral"),
    ("T08_2normal_lateral", "T8  2x normal lateral"),
    ("T09_hr_normal_lateral", "T9  HR + normal lateral"),
    ("T10_open_road",       "T10  Open road"),
]


def _load_depth(folder):
    for i in range(8):
        p = os.path.join(DATA, folder, f"scene_{i:05d}.npz")
        if os.path.exists(p):
            return np.load(p, allow_pickle=True)["true_distance"]
    raise FileNotFoundError(folder)


def main():
    fig, axes = plt.subplots(3, 4, figsize=(13, 8.4))
    axes = axes.ravel()
    im = None
    for ax, (folder, label) in zip(axes, TYPES):
        depth = _load_depth(folder)
        im = ax.imshow(depth, cmap="viridis_r", vmin=0, vmax=30)
        ax.set_title(label, fontsize=12, fontweight="bold")
        ax.set_xticks([]); ax.set_yticks([])
    for ax in axes[len(TYPES):]:
        ax.axis("off")
    fig.suptitle("Dataset scene types (T0-T10): one GT-depth example each",
                 fontsize=15, fontweight="bold")
    cbar = fig.colorbar(im, ax=axes.tolist(), fraction=0.025, pad=0.02)
    cbar.set_label("Depth (m)", fontsize=11)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print("wrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
