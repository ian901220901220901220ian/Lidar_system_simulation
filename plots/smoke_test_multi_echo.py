"""Smoke-test figure: multi-echo ToF waveform + detection threshold.

Follows references/simulation-plots.md (thesis-figures skill):
SciencePlots ['science','ieee'] style, single-column 3.5in, Okabe-Ito palette,
no in-figure title, vector PDF + preview PNG, fixed RNG seed.

NOTE: 'no-latex' is appended because this machine has no LaTeX install;
the 'science'/'ieee' styles default to usetex=True which would otherwise fail.
"""
import numpy as np
import matplotlib.pyplot as plt
import scienceplots  # noqa: F401

plt.style.use(['science', 'ieee', 'no-latex'])
plt.rcParams.update({
    'figure.dpi': 150,
    'savefig.dpi': 600,
    'font.size': 9,
    'axes.labelsize': 9,
    'legend.fontsize': 8,
    'xtick.labelsize': 8,
    'ytick.labelsize': 8,
    'lines.linewidth': 1.2,
    'axes.grid': True,
    'grid.alpha': 0.3,
})

# Okabe-Ito colour-blind-safe palette (fixed semantics)
C = {
    'raw':      '#0072B2',  # blue: raw signal / measurement
    'filtered': '#009E73',  # green: filtered / processed
    'glare':    '#D55E00',  # orange-red: glare / interference
    'truth':    '#000000',  # black: ground truth / theory
    'aux':      '#CC79A7',  # pink: auxiliary comparison
}


def gaussian(t, amp, mu, sigma):
    return amp * np.exp(-0.5 * ((t - mu) / sigma) ** 2)


def main():
    rng = np.random.default_rng(42)

    # Time axis (bins -> ns): T=80 bins x 2.5 ns/bin
    bin_width_ns = 2.5
    t = np.arange(80) * bin_width_ns  # ns

    # Two echoes: a strong near/glare return + a weaker background return
    glare_echo = gaussian(t, amp=950, mu=33.0, sigma=3.2)   # near HR glare peak
    bg_echo = gaussian(t, amp=280, mu=93.0, sigma=3.6)      # background second peak
    noise_floor = 40.0
    counts = glare_echo + bg_echo + noise_floor
    counts = rng.poisson(counts).astype(float)  # SPAD-like Poisson noise

    thr = noise_floor + 4.0 * np.sqrt(noise_floor)  # K_sig-style detection threshold

    fig, ax = plt.subplots(figsize=(3.5, 2.4))
    ax.plot(t, counts, color=C['raw'], label='Histogram')
    ax.axhline(thr, color='0.4', ls='--', lw=1.0, label='Detection threshold')

    # Annotate the two detected echoes
    ax.annotate('Echo 1 (glare)', xy=(33.0, counts[13]), xytext=(45, 820),
                fontsize=8, color=C['glare'],
                arrowprops=dict(arrowstyle='->', color=C['glare'], lw=0.8))
    ax.annotate('Echo 2 (background)', xy=(93.0, counts[37]), xytext=(105, 430),
                fontsize=8, color=C['filtered'],
                arrowprops=dict(arrowstyle='->', color=C['filtered'], lw=0.8))

    ax.set_xlabel('Time (ns)')
    ax.set_ylabel('Photon count')
    ax.set_xlim(0, t[-1])
    ax.set_ylim(0, 1050)
    ax.legend(loc='upper right')

    fig.savefig('figures/smoke_test_multi_echo.pdf')
    fig.savefig('figures/smoke_test_multi_echo.png')
    print('wrote figures/smoke_test_multi_echo.pdf and .png')


if __name__ == '__main__':
    main()
