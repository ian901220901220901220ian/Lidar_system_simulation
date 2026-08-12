# -*- coding: utf-8 -*-
"""Shared helpers for the Chapter-6 (results) data figures.

Style is inherited from plots/ch5_style.py on purpose: the brief asks for the
SciencePlots 'ieee' preset, but Chapter 5's data figures deliberately dropped it
(it forces ~9 pt text) in favour of the large-font variant the user asked for on
2026-07-24. Consistency with Chapter 5 wins, so Chapter 6 uses the same style; if
the thesis ever moves to the small-font preset, both chapters must move together.

Every figure lands in figures/ch6_pic/ as PDF (version-controlled) + PNG (preview).
"""
import os

import numpy as np

from plots.ch5_style import set_ch5_style, C  # noqa: F401  (re-exported)

# Shared depth colour scale: identical to fig5-9 / fig5-11 / fig5-14.
DEPTH_VMIN, DEPTH_VMAX = 0.0, 30.0
DEPTH_CMAP = "viridis"

OUT_DIR = os.path.normpath(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "figures", "ch6_pic"))

# Fixed algorithm order and colours for the whole chapter. Okabe-Ito; OURS takes the
# most salient hue (vermillion) because it is the subject of the comparison.
ALGO_ORDER = ["b1", "b2", "ours", "b3", "b4"]
ALGO_LABELS = {"b1": "B1", "b2": "B2", "ours": "OURS", "b3": "B3", "b4": "B4"}
ALGO_COLORS = {
    "b1":   "#999999",   # grey     : naive baseline
    "b2":   "#56B4E9",   # sky blue : classic detection
    "ours": "#D55E00",   # vermillion (the star)
    "b3":   "#0072B2",   # blue     : geometric post-processing
    "b4":   "#009E73",   # green    : learned post-processing
}
# Hatches so the grouped bars survive greyscale printing.
ALGO_HATCH = {"b1": "", "b2": "//", "ours": "", "b3": "\\\\", "b4": "xx"}


def save(fig, stem, verbose=True):
    """Save a figure as figures/ch6_pic/<stem>.{pdf,png}. Returns the PNG path."""
    os.makedirs(OUT_DIR, exist_ok=True)
    png = os.path.join(OUT_DIR, stem + ".png")
    fig.savefig(png, bbox_inches="tight")
    fig.savefig(png[:-4] + ".pdf", bbox_inches="tight")
    if verbose:
        print(f"saved -> {png}  (+ .pdf)")
    return png


def benchmark_rows(csv_name="benchmark.csv"):
    """Read a results CSV into a list of dicts (floats where possible)."""
    import csv as _csv

    from config import RESULTS_DIR
    path = os.path.join(RESULTS_DIR, csv_name)
    out = []
    with open(path) as f:
        for r in _csv.DictReader(f):
            for k, v in list(r.items()):
                try:
                    r[k] = float(v)
                except (TypeError, ValueError):
                    pass
            out.append(r)
    return out


def scene_depth_panels(scene_name, algos=None):
    """Run the forward model once and every algorithm on it.

    Returns (panel_titles, panel_depths) with ground truth first, so a montage row is
    always GT followed by the algorithms in the chapter's fixed order.
    """
    from evaluation.runner import ALGORITHMS, build_scene_data, run_algorithm
    algos = algos or [a for a in ALGO_ORDER if a in ALGORITHMS]
    sd = build_scene_data(scene_name)
    titles = ["Ground truth"]
    depths = [sd.ground_truth.true_distance]
    for a in algos:
        res = run_algorithm(a, sd)
        titles.append(ALGO_LABELS[a])
        depths.append(np.where(res.valid_mask, res.depth_map, np.nan))
    return titles, depths, algos, sd


def depth_montage(fig, axes, depths, titles, sublabels=None, title_size=21):
    """Draw depth maps on a grid of axes with one shared 0-30 m viridis scale."""
    im = None
    for ax, d, t in zip(np.ravel(axes), depths, titles):
        im = ax.imshow(d, cmap=DEPTH_CMAP, vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)
        ax.set_title(t, fontsize=title_size, pad=8)
        ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
    if sublabels:
        for ax, s in zip(np.ravel(axes), sublabels):
            if s:
                ax.set_xlabel(s, fontsize=19, labelpad=6)
    for ax in np.ravel(axes)[len(depths):]:
        ax.axis("off")
    return im


def s2_scene_data():
    """Forward-model S2 (single HR box) once; returns the runner's SceneData."""
    from evaluation.runner import build_scene_data
    return build_scene_data("s2_single_hr")


def wall_bin(scene_data):
    """Histogram bin index of the background wall for a scene."""
    from config import SYSTEM_CONFIG
    gt = scene_data.ground_truth
    z = float(np.nanmax(gt.true_distance))          # the wall is the farthest surface
    c = 3e8
    return int(round(z / (SYSTEM_CONFIG["bin_width_ns"] * 1e-9 * c / 2))), z


def wall_echo_strength(scene_data):
    """Per-pixel strength of the echo AT THE WALL's time bin, in the CoM (S) domain.

    This is the quantity every recovery method ultimately tests: 'is there still a
    background echo here?'. Measuring it at the KNOWN wall bin (rather than at
    whatever peak an algorithm picks) makes the curve algorithm-independent, which
    is the whole point of the physical-limit figure.
    """
    from algorithms.base import sliding_window_sum
    from config import ALGORITHM_CONFIG
    cm = ALGORITHM_CONFIG["ours"]["cm_size"]
    S = sliding_window_sum(scene_data.histogram.astype(np.float64), cm)   # (H,W,nb)
    wb, _ = wall_bin(scene_data)
    # the CoM window that CONTAINS the wall bin starts cm//2 bins earlier
    b = int(np.clip(wb - cm // 2, 0, S.shape[-1] - 1))
    return S[..., b]


def object_column_mask(scene_data):
    """(H,W) bool: pixels whose GT surface is the foreground object, not the wall."""
    return scene_data.ground_truth.object_id > 0


def signed_distance_from_edge(obj_mask, row_slice=None):
    """Per-pixel signed horizontal distance (px) to the nearest object edge.

    Negative = inside the object, positive = outside on the wall. Computed per row
    along the scan axis, which is the axis the lens PSF is wide in (sigma_x 6.97 px).
    Rows with no object are skipped (returned as nan).
    """
    H, W = obj_mask.shape
    d = np.full((H, W), np.nan)
    cols = np.arange(W)
    rows = range(H) if row_slice is None else range(*row_slice.indices(H))
    for r in rows:
        m = obj_mask[r]
        if not m.any():
            continue
        left, right = cols[m].min(), cols[m].max()
        inside = m
        # distance to the nearest edge column
        out = np.minimum(np.abs(cols - left), np.abs(cols - right))
        d[r] = np.where(inside, -np.minimum(cols - left, right - cols), out)
    return d
