# -*- coding: utf-8 -*-
"""fig5-12: histogram degradation under an ambient-light sweep.

Same background-wall pixel (S1 flat), forward-modelled at several ambient rates. As
ambient rises the noise floor climbs across every bin until the wall echo is buried --
the SNR-driven failure mode the digital twin must reproduce. Inset: peak/floor SNR vs
ambient (falls below ~1 => echo submerged).

Run:  .venv-figs/Scripts/python.exe plots/fig5_12_ambient_degradation.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter
from simulator.histogram import Simulator
from simulator import scenes as S
from plots.ch5_style import set_ch5_style

AMBIENTS = [1000.0, 4200.0, 20000.0, 80000.0]     # kcps
COLORS = ['#56B4E9', '#0072B2', '#E69F00', '#D55E00']
LSTYLES = ['-', '--', '-.', ':']


def _wall_hist(ambient):
    cfg = dict(SYSTEM_CONFIG); cfg['ambient_kcps'] = ambient
    sim = Simulator(cfg, OPTICS_CONFIG)
    res = sim.run(S.s1_flat_background(cfg),
                  rng=np.random.RandomState(cfg['random_seed']),
                  with_ground_truth=False)
    y, x = cfg['H'] // 2, cfg['W'] // 2
    return res.histogram[y, x].astype(float)


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    T = SYSTEM_CONFIG['T']
    bins = np.arange(T)
    echo_bin = int(round(SYSTEM_CONFIG['background_z_m'] /
                         (bin_to_meter(1))))            # wall echo bin (~28 m)

    hists = [_wall_hist(a) for a in AMBIENTS]
    floors = [np.median(h[:echo_bin - 6]) for h in hists]   # floor from pre-echo bins
    peaks = [h[echo_bin - 3:echo_bin + 4].max() for h in hists]
    snr = [p / max(f, 1e-9) for p, f in zip(peaks, floors)]

    fig, ax = plt.subplots(figsize=(8.2, 5.8))
    for h, f, a, c, ls in zip(hists, floors, AMBIENTS, COLORS, LSTYLES):
        ax.step(bins, h, where='mid', color=c, ls=ls, lw=2.8,
                label=f'{a/1000:.0f}k kcps')
        ax.axhline(f, color=c, ls=':', lw=1.6, alpha=0.7)

    ax.annotate('noise floor rises', xy=(9, floors[2]), xytext=(27, 205), ha='center',
                fontsize=18, color='0.15',
                arrowprops=dict(arrowstyle='->', color='0.35', lw=2.2))
    ax.annotate('echo submerged\n(high ambient)', xy=(echo_bin, peaks[3]),
                xytext=(56, 560), ha='center',
                fontsize=18, color=COLORS[3], fontweight='bold',
                arrowprops=dict(arrowstyle='->', color=COLORS[3], lw=2.4))

    ax.set_xlabel('Time bin  (→ distance)')
    ax.set_ylabel('Photon count')
    ax.set_xlim(0, T - 1)
    ax.set_ylim(0, 680)      # clip the bin-0 pile-up spike so the floor/echo detail shows
    ax.grid(True, ls='--', alpha=0.3)
    ax.legend(loc='upper left', title='ambient', framealpha=0.95,
              ncol=2, columnspacing=1.0)

    # SNR (peak/floor) vs ambient is reported in stdout for the caption:
    #   1k->18.3, 4k->5.3, 20k->1.8, 80k->1.2  (falls to ~1 = echo lost)
    fig.tight_layout()
    out_png = os.path.normpath(os.path.join(
        os.path.dirname(__file__), '..', 'figures', 'fig5-12_ambient_degradation.png'))
    fig.savefig(out_png, bbox_inches='tight')
    fig.savefig(out_png[:-4] + '.pdf', bbox_inches='tight')
    plt.close(fig)
    print(f'saved -> {out_png}')
    for a, f, p, s in zip(AMBIENTS, floors, peaks, snr):
        print(f'  ambient={a:>8.0f}  floor={f:6.1f}  peak={p:6.1f}  SNR={s:5.2f}')


if __name__ == '__main__':
    main()
