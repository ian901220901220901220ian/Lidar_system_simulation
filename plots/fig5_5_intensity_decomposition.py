# -*- coding: utf-8 -*-
"""fig5-5: intensity decomposition of an HR target vs the background wall.

Runs the real forward-model optics on scene S2 and splits the returned photons of
each region into the three channels (diffuse / specular / retro). The message: an HR
(retro) target returns almost all of its light through the retro + specular channels,
whereas the Lambertian wall returns only diffuse -- i.e. glare is a MATERIAL effect.

Run:  .venv-figs/Scripts/python.exe plots/fig5_5_intensity_decomposition.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.histogram import Simulator
from simulator.geometry import raycast_scene
from simulator.optics import compute_received_photons
from simulator import scenes as S
from plots.ch5_style import set_ch5_style, C


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    scene = S.s2_single_hr(cfg)
    res = sim.run(scene, with_ground_truth=True)
    gt = res.ground_truth

    rc = raycast_scene(scene, cfg, sim.intr)
    _tot, diff, spec, retro = compute_received_photons(
        rc, scene, cfg, OPTICS_CONFIG, return_components=True)
    diff, spec, retro = diff.sum(-1), spec.sum(-1), retro.sum(-1)

    hr = np.asarray(gt.is_hr, bool)
    glare = np.asarray(getattr(gt, 'is_glare_affected', np.zeros_like(hr)), bool)
    wall = (np.asarray(gt.object_id, int) == 0) & ~glare   # clean wall, away from HR edges/halo

    def means(mask):
        return np.array([diff[mask].mean(), spec[mask].mean(), retro[mask].mean()])

    hr_v = means(hr)          # [diffuse, specular, retro] mean photons/pixel on the HR target
    wall_v = means(wall)      # ... on the clean background wall (retro/spec ~ 0)
    ratio = hr_v.sum() / max(wall_v.sum(), 1e-9)
    hr_f = hr_v / hr_v.sum()          # composition (fractions)
    wall_f = wall_v / wall_v.sum()

    fig, ax = plt.subplots(figsize=(6.6, 5.8))
    x = np.array([0.0, 1.0])
    labels = ['HR target\n(face-on)', 'Background\nwall']
    segs = [
        ('Diffuse',  np.array([hr_f[0], wall_f[0]]), C['diffuse'],  '//'),
        ('Specular', np.array([hr_f[1], wall_f[1]]), C['specular'], '..'),
        ('Retro',    np.array([hr_f[2], wall_f[2]]), C['retro'],    'xx'),
    ]
    bottom = np.zeros(2)
    for name, vals, col, hatch in segs:
        ax.bar(x, vals * 100, width=0.62, bottom=bottom * 100, color=col,
               edgecolor='black', linewidth=1.2, hatch=hatch, label=name)
        # % labels centred in each visible segment
        for xi, v, b in zip(x, vals, bottom):
            if v > 0.06:
                ax.text(xi, (b + v / 2) * 100, f'{v*100:.0f}%', ha='center',
                        va='center', fontsize=16, fontweight='bold', color='white')
        bottom += vals

    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel('Channel share (%)')
    ax.set_xlim(-0.6, 1.6)
    ax.set_ylim(0, 118)
    ax.grid(True, axis='y', ls='--', alpha=0.3)
    ax.legend(loc='upper center', ncol=3, framealpha=0.95, columnspacing=1.0,
              handletextpad=0.4, bbox_to_anchor=(0.5, 1.14))

    # absolute-magnitude note (composition normalises it away)
    ax.text(0.5, 104, f'HR returns ≈ {ratio:.0f}× more photons than the wall',
            ha='center', fontsize=15, style='italic', color='0.2')

    fig.tight_layout()
    out_png = os.path.normpath(os.path.join(
        os.path.dirname(__file__), '..', 'figures', 'fig5-5_intensity_decomposition.png'))
    fig.savefig(out_png, bbox_inches='tight')
    fig.savefig(out_png[:-4] + '.pdf', bbox_inches='tight')
    plt.close(fig)
    print(f'saved -> {out_png}')
    print(f'  HR   [diff, spec, retro] = {hr_v}')
    print(f'  wall [diff, spec, retro] = {wall_v}')
    print(f'  ratio HR/wall = {ratio:.2f}')


if __name__ == '__main__':
    main()
