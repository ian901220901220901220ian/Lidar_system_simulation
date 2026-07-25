# -*- coding: utf-8 -*-
"""Shared matplotlib style for the Chapter-5 (digital-twin) data figures.

Big-font / big-figure variant (user preference, 2026-07-24): we deliberately DROP
the IEEE single-column preset (which forces ~9pt text) and use large, readable
fonts so the raw PNG is legible and consistent with the large-font draw.io figures.
Trade-off vs simulation-plots.md: figures may need scaling when placed in the thesis.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import scienceplots  # noqa: F401

# Okabe-Ito colour-blind-safe palette (fixed semantics across the whole thesis)
C = {
    'raw':      '#0072B2',   # blue  : raw / measurement
    'filtered': '#009E73',   # green : processed / correct / truth-recovered
    'glare':    '#D55E00',   # orange: glare / ghost / error
    'truth':    '#000000',   # black : ground truth / theory
    'aux':      '#CC79A7',   # purple: auxiliary
    # three optical channels (fig5-4 / fig5-5)
    'diffuse':  '#0072B2',
    'specular': '#D55E00',
    'retro':    '#009E73',
}


def set_ch5_style():
    """Apply the large-font Chapter-5 style. Call once at the top of each figure script."""
    plt.style.use(['science', 'no-latex'])   # no 'ieee' (small); no-latex: machine has no LaTeX
    plt.rcParams.update({
        'figure.dpi': 120,
        'savefig.dpi': 300,
        'font.size': 20,
        'axes.titlesize': 22,
        'axes.labelsize': 22,
        'legend.fontsize': 18,
        'xtick.labelsize': 18,
        'ytick.labelsize': 18,
        'lines.linewidth': 2.8,
        'axes.linewidth': 1.6,
        'axes.grid': True,
        'grid.alpha': 0.30,
        'font.family': 'sans-serif',
        'font.sans-serif': ['DejaVu Sans', 'Arial', 'Helvetica'],
        'mathtext.fontset': 'dejavusans',
    })
