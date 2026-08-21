# -*- coding: utf-8 -*-
"""fig5-12: histogram degradation under an ambient-light sweep.

Same background-wall pixel (S1 flat), forward-modelled at several ambient rates. As
ambient rises the noise floor climbs across every bin until the wall echo is buried --
the SNR-driven failure mode the digital twin must reproduce. Peak/floor SNR and the
acceptance checks (floor rising, SNR falling, echo overtaken) are computed by the run
and printed; the caption quotes the best and worst SNR.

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

# The operating point comes from the live config so the middle trace can never drift away
# from the level the rest of the thesis is calibrated at.
OPERATING = float(SYSTEM_CONFIG['ambient_kcps'])
AMBIENTS = [1000.0, OPERATING, 20000.0, 80000.0]     # kcps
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

    # Is the wall echo still the tallest thing in the histogram? Bins 0-1 always carry a
    # start-of-frame artefact, so they are excluded; what matters is whether some OTHER
    # bin overtakes the echo, which is how the failure actually presents.
    tallest = []
    for h in hists:
        h2 = h.copy(); h2[:2] = 0
        tallest.append((int(np.argmax(h2)), float(h2.max())))
    echo_is_tallest = [abs(b - echo_bin) <= 3 for b, _ in tallest]

    fig, ax = plt.subplots(figsize=(8.2, 6.4))
    for h, f, a, c, ls in zip(hists, floors, AMBIENTS, COLORS, LSTYLES):
        ax.step(bins, h, where='mid', color=c, ls=ls, lw=2.8,
                label=f'{a/1000:.0f}k kcps')
        ax.axhline(f, color=c, ls=':', lw=1.6, alpha=0.7)

    ax.annotate('noise floor rises\nwith ambient', xy=(22, floors[3]), xytext=(30, 215),
                ha='center', fontsize=18, color='0.15',
                arrowprops=dict(arrowstyle='->', color='0.35', lw=2.2))

    # The highest-ambient trace is the one that matters: if some other bin has overtaken
    # the wall echo, say so and point at it, otherwise the clipped y-axis hides the proof.
    if not echo_is_tallest[-1]:
        b_top, v_top = tallest[-1]
        # placed ABOVE the axes (axes-fraction y > 1) with the arrow reaching down to the
        # clipped spike: inside the plot this text has nowhere to sit without landing on a
        # trace, and at the top of the frame it collides with the axis itself
        ax.annotate(f'at {AMBIENTS[-1]/1000:.0f}k the tallest bin is no longer the wall '
                    f'echo:\nbin {b_top} reaches {v_top:.0f} counts (clipped here)',
                    xy=(b_top + 1, 672), xycoords='data',
                    xytext=(0.46, 1.06), textcoords='axes fraction',
                    ha='center', va='bottom', fontsize=17, color=COLORS[3],
                    arrowprops=dict(arrowstyle='->', color=COLORS[3], lw=2.4,
                                    connectionstyle='arc3,rad=0.15'))
    ax.annotate('wall echo', xy=(echo_bin, peaks[3]), xytext=(63, 560), ha='center',
                fontsize=18, color='0.15',
                arrowprops=dict(arrowstyle='->', color='0.35', lw=2.2))

    ax.set_xlabel('Time bin  (→ distance)')
    ax.set_ylabel('Photon count')
    ax.set_xlim(0, T - 1)
    ax.set_ylim(0, 680)      # clip the bin-0 pile-up spike so the floor/echo detail shows
    ax.grid(True, ls='--', alpha=0.3)
    # legend below the axes: at high ambient every corner of the plot is occupied
    ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.22), title='ambient',
              framealpha=0.95, ncol=4, columnspacing=1.0)
    fig.text(0.5, -0.19,
             f'Peak/floor SNR falls from {max(snr):.1f} at {AMBIENTS[0]/1000:.0f}k kcps '
             f'to {min(snr):.1f} at {AMBIENTS[-1]/1000:.0f}k; '
             f'the operating point is {OPERATING/1000:.1f}k (SNR {snr[1]:.1f}).',
             ha='center', va='top', fontsize=17)

    # no tight_layout: it would pull the axes back up over the annotation band. Explicit
    # margins keep a strip free above the plot for it (and savefig bbox_inches='tight'
    # still trims whatever is left over).
    fig.subplots_adjust(top=0.84, bottom=0.16, left=0.14, right=0.97)
    out_png = os.path.normpath(os.path.join(
        os.path.dirname(__file__), '..', 'figures', 'fig5-12_ambient_degradation.png'))
    fig.savefig(out_png, bbox_inches='tight')
    fig.savefig(out_png[:-4] + '.pdf', bbox_inches='tight')
    plt.close(fig)
    print(f'saved -> {out_png}')
    for a, f, p, s, (tb, tv), ok in zip(AMBIENTS, floors, peaks, snr, tallest,
                                        echo_is_tallest):
        print(f'  ambient={a:>8.0f}  floor={f:6.1f}  peak={p:6.1f}  SNR={s:5.2f}  '
              f'tallest bin={tb:3d} ({tv:6.0f})  echo is tallest: {ok}')

    # Acceptance: the floor must climb, the SNR must fall, and by the highest ambient the
    # echo must have lost its status as the tallest peak. All three are read off this run.
    problems = []
    if not all(b > a for a, b in zip(floors, floors[1:])):
        problems.append(f'noise floor is not monotonically rising: {floors}')
    if not all(b < a for a, b in zip(snr, snr[1:])):
        problems.append(f'SNR is not monotonically falling: '
                        f'{[round(s, 2) for s in snr]}')
    if echo_is_tallest[-1]:
        problems.append(f'at {AMBIENTS[-1]:.0f} kcps the wall echo is STILL the tallest '
                        f'peak; the sweep does not reach the failure this figure claims')
    if problems:
        raise SystemExit('ACCEPTANCE FAILED:\n  - ' + '\n  - '.join(problems))
    print(f'  acceptance OK: floor {floors[0]:.0f}->{floors[-1]:.0f}, '
          f'SNR {snr[0]:.1f}->{snr[-1]:.1f}, echo overtaken at '
          f'{AMBIENTS[-1]/1000:.0f}k kcps.')


if __name__ == '__main__':
    main()
