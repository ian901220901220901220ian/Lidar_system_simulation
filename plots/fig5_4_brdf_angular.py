# -*- coding: utf-8 -*-
"""fig5-4: three-channel BRDF angular sweep (diffuse / specular / retro).

Uses the SAME optics as the forward model (`simulator.optics`), so the curves are
the simulator's real reflectance model, not a hand-drawn cartoon. Each channel is
normalised to its normal-incidence (theta=0) value so the SHAPES are comparable on
one log axis:
  * Diffuse (Lambertian)     : gentle ~cos(theta) roll-off.
  * Specular (Cook-Torrance) : tall narrow needle at theta->0, collapses orders of
                               magnitude within ~10-15 deg; faint curves show the
                               lobe widening with roughness m.
  * Retro-reflection         : follows ~cos(theta) out to the ~40 deg cutoff, then
                               drops to zero (wide-cone return a pure specular model
                               cannot produce).
The theta=10 deg guide line marks the key fact (validate_optics HEADLINE): the
specular lobe is already dead there while the retro channel is still strong.

Run:  .venv-figs/Scripts/python.exe plots/fig5_4_brdf_angular.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from config import OPTICS_CONFIG, get_figures_dir
from simulator.optics import _cook_torrance_reflectance, _retro_term_curve
from plots.ch5_style import set_ch5_style, C

FLOOR = 1e-3          # log-axis floor so the retro cutoff shows as a cliff
F0 = 0.04             # dielectric Fresnel (retro-sign material)
RHO_DIFF = 0.35
M_MAIN = 0.08         # representative HR material for the labelled specular curve


def _spec_norm(cos_th, m):
    _, spec = _cook_torrance_reflectance(
        cos_th, np.full_like(cos_th, F0), np.full_like(cos_th, RHO_DIFF),
        np.full_like(cos_th, m))
    return np.clip(spec / spec[0], FLOOR, None)


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    theta = np.linspace(0.0, 60.0, 500)
    cos_th = np.cos(np.deg2rad(theta))

    diff, _ = _cook_torrance_reflectance(
        cos_th, np.full_like(cos_th, F0), np.full_like(cos_th, RHO_DIFF),
        np.full_like(cos_th, M_MAIN))
    retro = _retro_term_curve(cos_th, OPTICS_CONFIG, rho_retro=8.0)

    dn = np.clip(diff / diff[0], FLOOR, None)
    rn = np.clip(retro / retro[0], FLOOR, None)
    sn = _spec_norm(cos_th, M_MAIN)

    fig, ax = plt.subplots(figsize=(7.6, 5.6))

    # faint specular lobes at other roughness -> lobe width grows with m
    for m in (0.04, 0.30):
        ax.semilogy(theta, _spec_norm(cos_th, m), color=C['specular'],
                    lw=1.6, alpha=0.35, ls=':')
    ax.text(6.2, 0.30, "m=0.04", color=C['specular'], alpha=0.75, fontsize=15)
    ax.text(25.0, 0.055, "m=0.30", color=C['specular'], alpha=0.75, fontsize=15)

    # three main channels
    ax.semilogy(theta, dn, color=C['diffuse'], ls='-',
                label='Diffuse (Lambertian)')
    ax.semilogy(theta, sn, color=C['specular'], ls='--',
                label=f'Specular (Cook-Torrance, m={M_MAIN})')
    ax.semilogy(theta, rn, color=C['retro'], ls='-.', lw=3.4,
                label='Retro-reflection')

    # theta = 10 deg guide + annotation
    ax.axvline(10.0, color='0.4', ls=':', lw=2.4)
    ax.annotate('θ = 10°:\nspecular collapsed,\nretro still strong',
                xy=(10.0, 0.985), xytext=(15.5, 0.20),
                fontsize=16, color='0.15', va='center',
                arrowprops=dict(arrowstyle='->', color='0.4', lw=1.8))

    ax.set_xlabel('Incidence angle  θ (deg)')
    ax.set_ylabel('Normalised reflectance (log)')
    ax.set_xlim(0.0, 60.0)
    ax.set_ylim(FLOOR, 2.0)
    ax.grid(True, which='both', ls='--', alpha=0.3)
    ax.legend(loc='lower left', framealpha=0.95)

    fig.tight_layout()
    out_png = os.path.normpath(os.path.join(os.path.dirname(__file__), '..', 'figures', 'fig5-4_brdf_angular.png'))
    out_pdf = out_png[:-4] + '.pdf'
    fig.savefig(out_png, bbox_inches='tight')
    fig.savefig(out_pdf, bbox_inches='tight')
    plt.close(fig)
    print(f'saved -> {out_png}')
    print(f'saved -> {out_pdf}')


if __name__ == '__main__':
    main()
