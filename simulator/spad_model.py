# -*- coding: utf-8 -*-
"""
spad_model.py - SPAD physics engine (CLAUDE.md 6.1 step 4, a key fidelity module).

Converts the optics "returned photons per pulse" into a realistic per-pixel ToF
histogram. This is where pile-up / blooming / saturation actually form.

Physics (the three fidelity points of CLAUDE.md 6.2):
  1. Inhomogeneous Poisson trigger (nonlinear, not a linear photon sum)
       per-pulse probability of the FIRST detected photon in bin k (first-photon pile-up):
           P_first(k) = (1 - exp(-lam_k)) * exp(-sum_{j in deadwin} lam_j)
       where lam_k is the expected detected photons per pulse in that bin.
  2. Non-paralyzable dead-time: after a trigger the detector is blocked for dead_bins,
       approximated by a sliding-window cumulative (recovered outside the window) -> early
       bins shadow later bins = pile-up. Geiger one-shot: P_first <= 1, so per-bin
       count <= N_pulses (saturation).
  3. Reflection/scattering (already in optics.py). Added here:
       - temporal spread: Gaussian profile from pulse width + jitter
       - spatial blooming (line-scan): strong echoes spread to horizontal neighbors (PSF)
       - ambient: uniform per-bin noise floor
       - Poisson shot noise: final integer photon counts

Units: lam is "per pulse, per bin" expected detections. histogram is integer counts
after accumulating N_pulses. ambient_kcps is treated as a "detected" count rate (not
multiplied by PDP); only the signal is multiplied by PDP*FF.
"""

import numpy as np
from scipy.ndimage import gaussian_filter

from .geometry import RaycastResult

_EPS = 1e-12


def _build_signal_volume(rc: RaycastResult, received, config):
    """
    Spread each sub-ray's returned photons over time as a Gaussian temporal profile
    around its t_hit, summing sub-rays into the per-pixel signal volume signal[H, W, T]
    (pre-PDP photon counts).
    Temporal spread sigma = sqrt((pulse_FWHM/2.355)^2 + jitter^2).
    """
    H, W = config['H'], config['W']
    T = config['T']
    c = 3e8
    bin_width_ns = config['bin_width_ns']

    # per-sub-ray hit time -> bin center (float); missed rays have received=0, set bin 0 to avoid inf
    t_ns = (2.0 * rc.t_hit / c) * 1e9                 # (H, W, R) round-trip time ns
    center_bin = t_ns / bin_width_ns
    center_bin = np.where(np.isfinite(center_bin), center_bin, 0.0)

    sigma_pulse_ns = config['laser_pulse_width_ns'] / 2.355
    sigma_total_ns = np.sqrt(sigma_pulse_ns ** 2 + config['jitter_ns'] ** 2)
    sigma_bins = max(sigma_total_ns / bin_width_ns, 1e-3)

    bins = np.arange(T).reshape(1, 1, 1, T)           # (1,1,1,T)
    centers = center_bin[..., None]                   # (H,W,R,1)
    prof = np.exp(-0.5 * ((bins - centers) / sigma_bins) ** 2)
    prof /= (prof.sum(axis=-1, keepdims=True) + _EPS)  # normalize to unit energy
    signal = (received[..., None] * prof).sum(axis=2)  # (H,W,T) sum over sub-rays
    return signal.astype(np.float64)


def simulate_histogram(rc: RaycastResult, received, config, rng=None,
                       debug: bool = False, return_clean: bool = False, hr_mask=None):
    """
    Produce a per-pixel ToF histogram[H, W, T] (integer counts).

    Args:
        rc        : RaycastResult (geometry)
        received  : (H,W,R) optics returned photons (per pulse, pre-SPAD)
        config    : SYSTEM_CONFIG
        rng       : np.random.RandomState; if None, built from config seed
        debug     : print checkpoint stats
        return_clean : also return the noiseless expected histogram (GT/analysis)
        hr_mask   : (H,W) bool, HR-object pixels. Accepted for API compatibility only --
                    blooming is gated purely on intensity (peak > bloom_thr), since the
                    bench capture shows non-HR targets bloom too (see the gate comment).
    Returns:
        histogram : (H,W,T) int32
        (if return_clean) expected : (H,W,T) float64 expected counts
    """
    if rng is None:
        rng = np.random.RandomState(config['random_seed'])

    T = config['T']
    N_pulses = config['laser_pulses']
    bin_width_s = config['bin_width_ns'] * 1e-9

    # --- 1. signal temporal profile ---
    signal = _build_signal_volume(rc, received, config)       # (H,W,T) photons/pulse

    # --- 2. spatial blooming (line-scan, horizontal PSF): intensity-gated + energy-dependent ---
    sx, sy = config['psf_sigma_x_px'], config['psf_sigma_y_px']
    bloom_thr = config.get('bloom_threshold_photons', 0.0)
    if (sx > 0 or sy > 0) and bloom_thr > 0:
        # Optical blooming is a high-intensity lens imperfection:
        #   (a) GATED  - only pixels whose peak signal exceeds bloom_thr spread; weak
        #                echoes (e.g. the far background wall) must NOT bloom and create
        #                spurious neighbor echoes.
        #   (b) ENERGY-DEPENDENT - BRIGHTER sources scatter WIDER, so the PSF sigma grows
        #                with intensity. Implemented as intensity shells (multiples of the
        #                threshold) with increasing sigma; each pixel uses the sigma of its
        #                brightest qualifying shell. Energy-conserving (each shell blur
        #                redistributes; dim pixels keep their echo). Blur in x only (T fixed).
        peak = signal.max(axis=-1, keepdims=True)                          # (H,W,1)
        # GATE = INTENSITY ONLY, no material term. Blooming is a lens/sensor imperfection,
        # so what spreads is light, not retroreflectivity. The 2026-08 bench capture settles
        # this: at 3 m the halo grows monotonically with brightness across materials --
        # matte black 1.5 px/side, white 6.5, retro 8.0 -- so even a plainly non-HR target
        # blooms, and a bright normal target blooms nearly as hard as the retro one. A
        # material gate cannot produce that ramp; it is a cliff at rho = 0.7. Intensity sets
        # both WHETHER a pixel spreads (peak > bloom_thr) and HOW WIDE (tiers below).
        # `hr_mask` is still accepted for API compatibility but no longer gates.
        shells = ((1.0, 0.5), (10.0, 1.0), (100.0, 1.5))                   # (peak/bloom_thr tier, sigma_multiple)
        shell_idx = np.zeros(peak.shape, dtype=np.int8)                    # below threshold -> no spread
        for i, (tm, _sm) in enumerate(shells):
            shell_idx = np.where(peak > bloom_thr * tm, i + 1, shell_idx)
        if config.get('bloom_material_gate', False):
            # Pre-calibration behaviour, kept only so the digital-twin-v1 model can be
            # reproduced for the before/after comparison. Do not enable for new work.
            hr_src = hr_mask[..., None] if hr_mask is not None else np.ones_like(peak, dtype=bool)
            shell_idx = np.where(hr_src, np.maximum(shell_idx, 1), 0).astype(np.int8)
        spread = np.zeros_like(signal)
        for i, (_tm, sm) in enumerate(shells):
            band = np.where(shell_idx == i + 1, signal, 0.0)
            spread += (gaussian_filter(band, sigma=(sy, sx * sm, 0.0),
                                       mode='constant', cval=0.0) - band)
        signal = signal + spread
    elif sx > 0 or sy > 0:
        # CALIBRATED model (bloom_threshold_photons = 0): one fixed lens PSF over the whole
        # frame. Nothing is gated -- a lens spreads light regardless of what reflected it --
        # and the halo still grows with source brightness, because a brighter source pushes
        # more of the PSF wing above the competing background echo. That emergent scaling is
        # what matched the bench capture across three materials. See docs/CALIBRATION_LOG.md.
        # Edge replication, not zero padding: the scene does not stop at the FOV border, and
        # at the calibrated sigma zero padding would darken a ~3*sigma band all the way round.
        signal = gaussian_filter(signal, sigma=(sy, sx, 0.0),
                                 mode=('nearest', 'nearest', 'constant'), cval=0.0)

    # --- 3. per-pulse, per-bin expected detections lam ---
    lam_signal = signal * config['pdp'] * config['fill_factor']
    lam_ambient = config['ambient_kcps'] * 1e3 * bin_width_s   # detected count rate x bin time
    lam = lam_signal + lam_ambient                             # (H,W,T)

    # --- 4. non-paralyzable dead-time sliding-window cumulative (pile-up shadowing) ---
    dead_bins = max(1, int(round(config['dead_time_ns'] / config['bin_width_ns'])))
    cum = np.cumsum(lam, axis=-1)
    cum_excl = cum - lam                                       # sum_{0..k-1}
    C = cum_excl.copy()
    if dead_bins < T:
        C[..., dead_bins:] -= cum_excl[..., :-dead_bins]       # keep only the last dead_bins of shadowing

    # --- 5. first-photon trigger probability + Geiger saturation ---
    p_first = (1.0 - np.exp(-lam)) * np.exp(-C)                # <= 1
    expected = N_pulses * p_first                              # expected count (noiseless)

    # --- 6. Poisson shot noise ---
    histogram = rng.poisson(expected).astype(np.int32)

    if debug:
        _print_spad_debug(histogram, expected, lam, rc, config, dead_bins)

    if return_clean:
        return histogram, expected
    return histogram


def bloom_contamination(rc: RaycastResult, received, config):
    """(H, W) how much of a pixel's light arrived from a surface at a different range.

    Returned as a ratio against the pixel's own echo, so it is scale-free: 0 means the
    pixel sees only its own surface, 1 means the intruding light is as strong as it.

    This is the honest basis for "is this pixel glare-affected": it is computed from the
    very same PSF the renderer applies, so the ground-truth mask cannot drift away from
    what was actually rendered, and it scales with brightness on its own -- a dim target
    contaminates a couple of pixels, a retroreflector reaches across tens. The predecessor
    dilated the HR-material mask by 3*psf_sigma, which both assumed only HR surfaces bloom
    (the bench capture disproved that) and grew to a fixed +-21 px once the PSF was
    calibrated, regardless of how bright anything was.
    """
    signal = _build_signal_volume(rc, received, config)                    # (H,W,T) pre-PSF
    sx, sy = config['psf_sigma_x_px'], config['psf_sigma_y_px']
    if sx <= 0 and sy <= 0:
        return np.zeros(signal.shape[:2])
    blurred = gaussian_filter(signal, sigma=(sy, sx, 0.0),
                              mode=('nearest', 'nearest', 'constant'), cval=0.0)

    # The pixel's own echo occupies the bins around its own surface; anything the PSF
    # brought in lands elsewhere in time, because a different range is a different bin.
    own_bin = np.argmax(signal, axis=-1)                                   # (H,W)
    T = signal.shape[-1]
    guard = max(1, int(np.ceil(config['laser_pulse_width_ns'] / config['bin_width_ns'])))
    bins = np.arange(T)[None, None, :]
    own_window = np.abs(bins - own_bin[..., None]) <= guard

    own = np.where(own_window, signal, 0.0).max(axis=-1)
    foreign = np.where(own_window, 0.0, blurred).max(axis=-1)
    return foreign / np.maximum(own, 1e-12)


def _print_spad_debug(histogram, expected, lam, rc, config, dead_bins):
    """Print SPAD checkpoint stats: saturation, pile-up, ambient floor."""
    N_pulses = config['laser_pulses']
    print("[spad_model.py checkpoint] simulate_histogram")
    print(f"  N_pulses={N_pulses} dead_bins={dead_bins} "
          f"ambient_floor/bin~={config['ambient_kcps']*1e3*config['bin_width_ns']*1e-9*N_pulses:.1f} counts")
    print(f"  histogram counts: min={histogram.min()} max={histogram.max()} "
          f"(saturation cap=N_pulses={N_pulses})")
    sat_frac = 100.0 * np.mean(histogram.max(axis=-1) > 0.9 * N_pulses)
    print(f"  pixels with near-saturated peak (>0.9*N): {sat_frac:.2f}%")
    print(f"  per-pixel peak count: mean={histogram.max(axis=-1).mean():.1f}")


if __name__ == "__main__":
    # ---- Debug checkpoint: full forward model on a single-HR test scene ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir, bin_to_meter, meter_to_bin
    from simulator.geometry import raycast_scene
    from simulator.optics import compute_received_photons
    from simulator.scenes import s2_single_hr

    scene = s2_single_hr(SYSTEM_CONFIG)   # FOV-scaled

    rc = raycast_scene(scene, SYSTEM_CONFIG)
    received = compute_received_photons(rc, scene, SYSTEM_CONFIG, OPTICS_CONFIG)
    hist, expected = simulate_histogram(rc, received, SYSTEM_CONFIG, debug=True, return_clean=True)

    H, W = SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W']
    true_depth = rc.nearest_depth_map()       # (H,W) geometric true distance

    def _com_bin(h1d, peak, half=3):
        """Center-of-mass over peak +-half bins, robust to Poisson jitter."""
        a = max(0, peak - half); b = min(len(h1d), peak + half + 1)
        w = h1d[a:b]; idx = np.arange(a, b)
        return float((idx * w).sum() / (w.sum() + 1e-9))

    def _walk_report(label, y, x):
        """Print walk error: noisy argmax / clean argmax / clean CoM vs geometric truth."""
        true_bin = meter_to_bin(true_depth[y, x])
        n_pk = int(np.argmax(hist[y, x]))
        c_pk = int(np.argmax(expected[y, x]))
        com = _com_bin(expected[y, x], c_pk)
        walk_cm = (bin_to_meter(com) - true_depth[y, x]) * 100.0
        print(f"  {label:18s} true={true_depth[y,x]:.2f}m(bin{true_bin:.1f}) | "
              f"noisy_argmax=bin{n_pk}({bin_to_meter(n_pk):.2f}m) "
              f"clean_argmax=bin{c_pk} clean_CoM=bin{com:.1f} "
              f"=> walk={walk_cm:+.1f}cm")

    # dynamically pick the "best double-peak" glare/mixed pixel: strong near AND far peak in center row
    center_row = hist[H // 2]                  # (W, T)
    near = center_row[:, 5:25].max(axis=1)
    far = center_row[:, 30:60].max(axis=1)
    glare_x = int(np.argmax(np.minimum(near, far)))

    print("[spad_model.py walk-error diagnostic] (folded into checkpoint, persistent)")
    _walk_report("HR center", H // 2, W // 2)
    _walk_report("background", 10, 10)
    _walk_report(f"mixed/glare col{glare_x}", H // 2, glare_x)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("spad")

        # three representative pixels: HR center / background / dynamically picked glare/mixed edge
        px = {"HR center": (H // 2, W // 2),
              "background": (10, 10),
              f"mixed/glare col{glare_x}": (H // 2, glare_x)}
        time_bins = np.arange(SYSTEM_CONFIG['T'])

        fig, axes = plt.subplots(2, 2, figsize=(13, 9))
        # intensity map (sum over T, log)
        im = axes[0, 0].imshow(np.log1p(hist.sum(axis=-1)), cmap="inferno")
        axes[0, 0].set_title("intensity = sum_T histogram (log)")
        fig.colorbar(im, ax=axes[0, 0], fraction=0.046, pad=0.04)
        for (y, x) in px.values():
            axes[0, 0].plot(x, y, 'c+', markersize=12)

        ax_list = [axes[0, 1], axes[1, 0], axes[1, 1]]
        for ax, (label, (y, x)) in zip(ax_list, px.items()):
            ax.bar(time_bins, hist[y, x, :], width=1.0, color='steelblue', label='noisy count')
            ax.plot(time_bins, expected[y, x, :], 'r-', lw=1.2, label='expected (clean)')
            ax.set_title(f"histogram @ {label} (i={y},j={x})")
            ax.set_xlabel(f"time bin  (bin*{SYSTEM_CONFIG['bin_width_ns']}ns -> "
                          f"{bin_to_meter(1):.3f}m/bin)")
            ax.set_ylabel("photon count")
            ax.legend(fontsize=8)
        plt.tight_layout()
        out = os.path.join(debug_dir, "debug_spad_histograms.png")
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved histograms -> {out}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
