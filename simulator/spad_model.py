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
from scipy.ndimage import gaussian_filter, binary_dilation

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
        hr_mask   : (H,W) bool, HR-object pixels. Blooming/veiling are gated to these ONLY
                    (a bright but normal-reflectivity near object must NOT bloom/veil). If
                    None, fall back to intensity-only gating (peak > bloom_thr).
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
        # GATE = HR MATERIAL, not an intensity threshold. An HR object blooms because it is a
        # retroreflector, regardless of range/brightness -> even a FAR, DIM HR object blooms;
        # a bright but NORMAL-reflectivity object (e.g. a near pillar) does NOT. (An intensity
        # gate got this backwards: it blocked the dim far HR cone while a bright normal object
        # would have passed without the material gate.) Intensity only sets the WIDTH tier
        # below (brighter HR -> wider PSF), via bloom_thr*{1,10,100}.
        hr_src = hr_mask[..., None] if hr_mask is not None else np.ones_like(peak, dtype=bool)
        shells = ((1.0, 0.5), (10.0, 1.0), (100.0, 1.5))                   # (peak/bloom_thr tier, sigma_multiple)
        shell_idx = np.where(hr_src, 1, 0).astype(np.int8)                 # every HR pixel blooms >= smallest shell
        for i, (tm, _sm) in enumerate(shells):
            shell_idx = np.where((peak > bloom_thr * tm) & hr_src, i + 1, shell_idx)
        spread = np.zeros_like(signal)
        for i, (_tm, sm) in enumerate(shells):
            band = np.where(shell_idx == i + 1, signal, 0.0)
            spread += (gaussian_filter(band, sigma=(sy, sx * sm, 0.0),
                                       mode='constant', cval=0.0) - band)
        # --- veiling layer (Xie 2025, 2.2.1): the brightest sources cast a WIDE, FAINT
        #     stray-light haze onto background neighbors, arriving DELAYED (multi-path) so it
        #     forms a sloping CURTAIN of range-anomalous GHOST points whose depth varies from
        #     the object toward the background - NOT a clean near-plane, and distinct from
        #     blooming (narrower, brighter, same-depth halo). ---
        veil_frac = config.get('veil_fraction', 0.0)
        veil_sx = config.get('veil_sigma_x_px', 0.0)
        veil_dpp = config.get('veil_delay_per_px', 0.0)
        veil_jit = config.get('veil_jitter_bins', 0.0)
        veil_guard = int(config.get('veil_inner_guard_px', 0))
        veil_band = int(config.get('veil_band_px', 0))
        if veil_frac > 0 and veil_band > 0:
            bright = np.where(hr_src, signal, 0.0)                 # HR objects veil (any range/brightness)
            # Veiling sits in a THIN RING at the OUTER edge of the blooming halo, at a FIXED
            # lateral distance [guard, guard+band) from the bright-region BOUNDARY (not from
            # every bright column - the object is wide, so a per-column spread would fill the
            # whole halo). Built morphologically: dilate the bright mask in x only (line-scan,
            # rows independent) by guard and by guard+band; the ring = the difference.
            #   - HR body + blooming CORE (inside `inner`) stay veil-free -> 2 echoes -> OURS
            #     recovers the 28m background normally (recall preserved).
            #   - the ring overlaps the OUTER blooming, so a ring pixel sees THREE echoes
            #     (background + bloom-ghost + veil-ghost) -> top-2 OURS can't resolve all three,
            #     but B3 (geometric outlier removal) can. The veil-ghost is range-anomalous:
            #     delayed ~veil_dpp*guard bins + per-pixel jitter (multi-path scatter).
            bm = hr_src[..., 0]                                    # (H,W) HR objects are veil sources
            hstruct = np.array([[0, 0, 0], [1, 1, 1], [0, 0, 0]], dtype=bool)  # x-only dilation
            inner = binary_dilation(bm, hstruct, iterations=veil_guard)
            outer = binary_dilation(bm, hstruct, iterations=veil_guard + veil_band)
            ring = outer & ~inner                                  # thin outer-edge band
            # Veiling is stray light landing on the BACKGROUND. If the ring overlaps another
            # object (e.g. a normal pillar next to the HR source), that object has its own
            # strong return - we must NOT paint a veil ghost on top of it (it would fabricate a
            # spurious 2nd echo and make OURS false-trigger glare on a real object). So restrict
            # the ring to background pixels (no strong foreground return of their own).
            ring = ring & (peak[..., 0] < bloom_thr)
            # Deposit the source echo OUTWARD by shifting `bright` by each band offset (full
            # amplitude - NOT a normalized blur, which would dilute the ghost below the
            # background). Each offset also carries a forward delay (multi-path detour ->
            # range-anomalous). Interior-column contributions land inside the halo and are
            # removed by the ring mask, so only the thin outer band survives regardless of how
            # WIDE the object is.
            veil = np.zeros_like(signal)
            for adx in range(veil_guard, veil_guard + veil_band):
                w = np.exp(-0.5 * (adx / veil_sx) ** 2)            # gentle falloff across the band
                dt = int(round(veil_dpp * adx))                    # farther out -> later -> deeper
                for dx in (adx, -adx):                             # both flanks (each bg side veiled outward)
                    sh = np.zeros_like(bright)
                    if dx > 0:
                        sh[:, dx:, :] = bright[:, :-dx, :]
                    else:
                        sh[:, :dx, :] = bright[:, -dx:, :]
                    if 0 < dt < T:
                        sh2 = np.zeros_like(sh)
                        sh2[..., dt:] = sh[..., :-dt]
                        sh = sh2
                    veil += w * sh
            veil = veil * ring[..., None]                          # keep only the thin outer band
            # PER-PIXEL JITTER: multi-path detours have random extra length, so each pixel's
            # ghost lands at its own random extra delay -> the curtain becomes a SCATTERED ghost
            # cloud spanning toward the background, not a smooth deterministic ramp. Forward-only
            # (half-normal, light is only delayed). Uses the seeded rng for reproducibility.
            if veil_jit > 0 and rng is not None:
                Hs, Ws = signal.shape[:2]
                jdelay = np.abs(rng.normal(0.0, veil_jit, size=(Hs, Ws))).round().astype(np.int64)
                tidx = np.arange(T)[None, None, :] - jdelay[:, :, None]   # shift each pixel forward
                veil = np.where(tidx >= 0,
                                np.take_along_axis(veil, np.clip(tidx, 0, T - 1), axis=-1), 0.0)
            spread = spread + veil_frac * veil
        signal = signal + spread
    elif sx > 0 or sy > 0:
        # legacy uniform blur (blooms everything, including weak background)
        signal = gaussian_filter(signal, sigma=(sy, sx, 0.0), mode='constant', cval=0.0)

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
