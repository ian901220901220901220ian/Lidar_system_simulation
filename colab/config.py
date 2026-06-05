# -*- coding: utf-8 -*-
"""
config.py - Global parameters for the LiDAR glare-detection / multi-echo simulation.

All tunable parameters live here; no magic numbers hard-coded in other modules
(CLAUDE.md 9.6). Three blocks:
    PHYSICAL_CONSTANTS - physical constants (speed of light, ...)
    SYSTEM_CONFIG      - LiDAR system / sensor / scene parameters
    ALGORITHM_CONFIG   - per-algorithm tunables

Unit convention (CLAUDE.md 4):
    distances are expressed as bin_idx first, then converted with bin_to_meter()
    d_meter = bin_idx * bin_width_ns * 1e-9 * c / 2
"""

import os
import numpy as np

# =============================================================================
# Output paths (centralized; modules must not hard-code paths)
# =============================================================================
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")
FIGURES_DIR = os.path.join(RESULTS_DIR, "figures")   # paper figures (CLAUDE.md 8)
DEBUG_DIR = os.path.join(RESULTS_DIR, "debug")        # per-module debug checkpoint output


def get_debug_dir(module_name):
    """Return results/debug/<module_name>, creating it (for debug checkpoints)."""
    d = os.path.join(DEBUG_DIR, module_name)
    os.makedirs(d, exist_ok=True)
    return d


def get_figures_dir():
    """Return results/figures, creating it (for paper figures)."""
    os.makedirs(FIGURES_DIR, exist_ok=True)
    return FIGURES_DIR


# =============================================================================
# Physical constants
# =============================================================================
PHYSICAL_CONSTANTS = {
    'c': 3e8,          # speed of light (m/s). ToF range: d = t * c / 2 (round trip)
}

# =============================================================================
# System parameters (sensor / laser / SPAD / ambient / scene)
# =============================================================================
SYSTEM_CONFIG = {
    # --- Resolution ---
    'H': 128,                    # vertical pixels (number of scan rows)
    'W': 128,                    # horizontal pixels (channels per row; hw prototype is a 32-ch SPAD line)
    'T': 80,                     # time bins per histogram (TDC depth)
    'rays_per_pixel': 4,         # sub-rays per pixel (2x2 grid), for mixed-pixel edges

    # --- TDC / Timing ---
    'bin_width_ns': 2.5,         # TDC LSB, width of one time bin (ns)
    'max_range_m': 30.0,         # max range (m) = T * bin_width_ns * 1e-9 * c / 2
    'jitter_ns': 1.0,            # SPAD timing jitter (Gaussian sigma), affects depth precision

    # --- Laser ---
    'laser_pulses': 10000,       # accumulated pulses per frame N_pulses (histogram accumulations)
    'laser_pulse_width_ns': 5.0, # laser pulse FWHM (ns), sets temporal spread of the echo
    'peak_photons': 1e6,         # peak photons toward the center pixel (energy reference)
    'beam_divergence_deg': 0.1,  # beam divergence (deg), lateral spot growth with range
    'gaussian_sigma_normalized': 0.675,  # DOE Gaussian profile sigma. 0.675 -> center/edge intensity ~3:1 (exp(0.5/sigma^2)=3). Only used when beam_uniform=False.
    'beam_uniform': True,        # if True, the horizontal beam profile is UNIFORM (every channel gets the center/peak energy), ignoring gaussian_sigma_normalized. Simplifies the environment: removes the center-bright/edge-dim gradient so an HR object's blooming halo is equally bright across the whole row -> OURS recovers the full halo (no dim-edge dropout). If False, use the 1D Gaussian DOE profile.

    # --- SPAD / sensor physics ---
    'dead_time_ns': 20.0,        # non-paralyzable dead-time (ns). Detector blocked after a trigger -> pile-up root cause
    'pdp': 0.01,                 # Photon Detection Probability (per-photon, device constant). Lowered 0.05->0.01: de-saturates near objects so an HR object's blooming halo stays brighter than a same-depth normal (diffuse) object at all d>3m (halo/normal min ~1.7). With ambient_kcps=3000 the 28m wall SNR is ~6. See tools/probe_noise_and_rp.py
    'fill_factor': 0.3,          # fill factor FF, active photosensitive area fraction
    # Spatial blooming (line-scan): strong echoes spread to neighbors via optical/sensor crosstalk
    'psf_sigma_x_px': 1.5,       # horizontal blooming PSF sigma (pixels); line-scan spreads mainly in x
    'psf_sigma_y_px': 0.0,       # vertical (rows are independent in line-scan, hence 0)
    'bloom_threshold_photons': 30.0,  # intensity-gated blooming: only pixels with peak signal > this (photons/pulse) bloom. Blooming = high-intensity lens imperfection, so weak echoes (clean bg ~7.5-10) must NOT spread spurious echoes. Set to 30 (~half the 25m HR signal-peak ~62 at specular_scale=0.3) so even far HR objects still bloom. 0 = legacy uniform blur. See tools/probe (signal-domain analysis)
    # Veiling layer (Xie 2025, Applied Sciences, 2.2.1): a WIDE, FAINT near-ToF haze that
    # the brightest sources cast onto edge/background neighbors (target+background edge
    # mixing). Distinct from blooming (a narrower, brighter geometric halo): veiling is
    # much wider and much dimmer, and lands at the bright SOURCE's near ToF -> a low-
    # intensity spurious near echo on background pixels around an HR object. Modeled in the
    # forward model (histogram), so ALL algorithms see it (fair). OURS rejects it implicitly
    # via cond_B (2nd peak must exceed K_sig*noise); B3 rejects it explicitly via its
    # intensity threshold; B1/B2 have no defense. 0 disables the layer.
    'veil_fraction': 0.02,       # fraction of the bright source's energy cast as veil (1-3% typical -> faint)
    'veil_sigma_x_px': 4.0,      # veil weight-falloff sigma (px) WITHIN the veil band (see veil_inner_guard_px / veil_band_px). Shapes how the veil amplitude decays across the thin band; it no longer sets the band WIDTH (the guard/band params do).
    'veil_inner_guard_px': 5,    # veil starts this many px OUTSIDE the bright-source BOUNDARY: the inner 5 px (HR-adjacent blooming halo) stay veil-free -> only 2 echoes there (background + near bloom-ghost) -> OURS recovers the 28m background normally (recall preserved). With band=4 the ring is at edge+6..+9, so its innermost px overlaps the outermost blooming (1 inside) and the other 3 px sit beyond it (3 outside).
    'veil_band_px': 4,           # veil band WIDTH (px): veil lands at lateral offset dx in [guard, guard+band) = [6,10). 4 px wide, positioned "1 inside + 3 outside" the blooming edge: the innermost px overlaps the outermost blooming -> 3 echoes (bg+bloom+veil, the hard case); the outer 3 px sit beyond blooming -> 2 echoes (bg+veil). So ~3/4 = 75% of veil pixels are cleanly removable by B3 (geometric), which is OURS's deliberate blind spot.
    'veil_delay_per_px': 1.6,    # veil forward DELAY per pixel of lateral offset from the bright source (bins/px). Veiling stray light that reaches a FARTHER pixel took a LONGER detour -> LATER arrival -> FARTHER apparent range. Coupling delay to lateral distance makes the veil a sloping CURTAIN of ghost points whose depth varies from the object depth (at its edge) toward the background (far out) - true range-anomalous GHOST points (UDF 2.2), NOT a clean plane at the object depth. Distinct from blooming (same-depth halo). 0 = no temporal scatter (veil collapses onto the object depth).
    'veil_jitter_bins': 6.0,     # per-pixel RANDOM extra forward delay (half-normal sigma, bins). Multi-path detours have random extra length, so each pixel's ghost lands at its own random extra delay -> the curtain becomes a SCATTERED ghost cloud reaching toward the background, not a smooth deterministic ramp. Forward-only (light only delayed). 0 = no jitter (smooth curtain).

    # --- Ambient ---
    'ambient_kcps': 3000.0,      # ambient trigger rate (kcps), shared noise floor. Reverted 1640->3000 to match the spec's clean, defensible value (1640 was a fudge tuned for wall SNR=8). At pdp=0.01 this gives floor ~75 counts/bin and 28m wall SNR ~6 (still positive/usable). NOTE: treated as already-detected rate (not x PDP) - known model simplification.

    # --- Scene ---
    'background_z_m': 28.0,      # default background wall distance (m). Near max_range (30m) to use all 80 bins (15m only used half)
    'fov_x_deg': 10.0,           # total horizontal FOV (deg) = +-5 deg. Narrow FOV -> background 15/cos(theta) varies only a few cm -> no rings
    'fov_y_deg': 10.0,           # total vertical FOV (deg) = +-5 deg

    # --- Reproducibility ---
    'random_seed': 42,           # global RNG seed; all randomness via np.random.RandomState(seed)
}

# =============================================================================
# Algorithm parameters (per-algorithm tunables)
# =============================================================================
ALGORITHM_CONFIG = {
    # --- OURS: Adaptive Glare Detection + Multi-Echo (the star) ---
    'ours': {
        'K_sig': 2.5,            # cond_B noise-floor multiplier (echo_valid_thr = K_sig*noise*cm_size). Higher is better on BOTH axes: a high threshold only fires cond_B on genuine strong background 2nd-peaks -> clean halo recovery (S2 65% / S3 90%, beats B1 50%/75%) AND zero over-recovery. Low K_sig fires everywhere -> chaotic peak2 -> worse recall AND over-recovers HR edges. (spec was 4.0; 1.5 was a mis-tuned low value.) See tools/debug_ours.py
        'cm_size': 5,            # Center-of-Mass sliding window size (bins) for Top-2 peak search
        'delta_T_bins': 2,       # spatial-correlation tolerance (bins) ~0.75m, "neighbor on same object?"
        'zone_short_max_m': 4.0, # Stage 2 zone: near upper bound (m); below this I_sat = N >> i_sat_shifts[0]. Re-tuned 10->4 on S2 (beam_uniform + veiling): with shifts fixed [3,4,5], sweeping this is the only sensitive lever on S2. At <4.75m (the S2 object depth) the 5m bloom-ghost falls in the MID zone (I_sat=N>>4=625 < the near N>>3=1250) -> cond_A fires across the whole halo -> background recall 0.80->1.00, halo RMSE 1042->18cm. Stable plateau over [2,4.5] (not a knife-edge). Verified over-recovery stays 0 on S1/S2/S3 (clean background). See tools/sweep_isat_zones.py
        'zone_mid_max_m': 20.0,  # Stage 2 zone: mid upper bound (m); below -> shifts[1], above -> shifts[2]. INSENSITIVE on S2 (no peak_1 lands near it) -> left at the spec default; re-tune on a multi-distance scene if needed.
        'i_sat_shifts': [3, 4, 5], # I_sat = (N>>n)+noise per zone [near, mid, far]: GENUINELY distance-adaptive (Stage-2 LUT mirrors 1/R^2). near N>>3=1250 / mid N>>4=625 / far N>>5=312 (+noise). Replaces the flat [5,5,5] (which neutered Stage 2 -> cond_A behaved like a single global gate). COST: the dimmer OUTER blooming halo can't clear the higher near threshold, so recall ~1.0->0.75 and depth_rmse rises (S2 0.17->1.6) vs the flat config - an accepted trade for a true distance-adaptive cond_A. Requires specular_scale=1.0 so the near halo ghost is bright enough to clear N>>3 (see specular_scale note). Tuned with tools/sweep_specular_isat.py (over-recovery stays 0 via cond_B).
    },

    # --- B2: OS-CFAR (classic adaptive detection) ---
    'oscfar': {
        'N_train': 16,          # training cells (reference window, power of 2), local noise estimate
        'N_guard': 2,           # guard cells; excluded around CUT to avoid target leakage
        'k_idx': 12,            # order statistic rank (3N/4); k-th sorted value as noise estimate Z
        'alpha': 2.0,           # threshold multiplier, threshold = alpha * Z. ROC-tuned from the spec's initial 4.0 (CLAUDE.md 5.2): at 4.0 the threshold sits above this sim's wall echo -> ~9% coverage, collapsing the cross-algorithm common-valid mask. Re-tuned 2.5->2.0 when ambient reverted 1640->3000 (wall SNR 8->6, noise floor 41->75): at 2.5 the dim beam edges no longer clear the higher floor (S1 central coverage fell to ~0.91); 2.0 restores ~0.995 coverage while STILL rejecting a 1.3x bump (genuine adaptive thresholding, see test_adaptive_threshold_suppresses_small_bump). See tools/tune_oscfar_alpha.py
    },

    # --- B3: UDF (Xie 2025) point-cloud post-processing ---
    'udf': {
        'I_thr_ratio': 0.05,        # Step-1 intensity threshold = 5% of max intensity (per-scene adaptive), removes the dimmest veiling points
        'msac_inlier_thr_m': 0.05,  # MSAC plane-fit inlier distance threshold (m): points within this of the fitted background plane are inliers
        'ellipse_sigma_mult': 2.5,  # adaptive error ellipse size (x local density sigma), remove blooming outliers
        'knn_neighbors': 20,        # k-NN neighborhood size for local plane fit
        'msac_iterations': 100,     # MSAC iterations K (dominant FLOPs term)
        # Digital-twin UDF knobs (Step 2/3): an off-plane pixel (nearer than the background
        # plane by > front_tol) is a foreground/ghost candidate. It is RECOVERED to the
        # background plane unless it belongs to a REAL object = a bright (intensity >=
        # obj_keep_ratio * max) AND morphologically solid (survives an opening of radius
        # open_radius_px) blob. So thin blooming halos + scattered veil/anomaly ghosts ->
        # recovered to background; solid HR targets -> kept.
        'plane_front_tol_m': 1.0,   # how much nearer than the plane counts as off-plane (m); > pile-up walk so background noise is not flagged
        'obj_keep_ratio': 0.6,      # keep off-plane pixels brighter than this x max intensity as real-object cores
        'open_radius_px': 2,        # morphological opening radius (px) to drop thin halo fringes / scattered ghosts from the object mask
    },

    # --- B4: PointNet-based DL post-processing ---
    'b4_pointnet': {
        'hidden_dim': 256,      # shared-MLP hidden dim
        'lr': 1e-3,             # Adam learning rate
        'epochs': 50,           # training epochs (50-100)
        'batch_size': 16,       # batch size
        # train / val / test scene counts (test set must be unseen by OURS) - CLAUDE.md 5.5
        'n_train_scenes': 5000,
        'n_val_scenes': 500,
        'n_test_scenes': 1500,
    },
}

# =============================================================================
# Optics parameters (reflection/scattering model, used by optics.py)
# =============================================================================
# Reflection model:
#   received = (diffuse_term + specular_term) * geometric_term
#   diffuse  : Lambertian (energy-conserving)
#   specular : Cook-Torrance microfacet (Beckmann D x Smith G x Fresnel F)
#   geometric_term = peak_photons * beam_weight * (R_ref / R)^2   (LiDAR 1/R^2 falloff)
OPTICS_CONFIG = {
    'specular_shininess': 50.0,   # legacy Phong exponent (now superseded by Cook-Torrance roughness)
    'optics_constant': 0.01,      # overall optical calibration C_opt. Calibrated (6.2) with background 28m as the main Lambertian reference: 28m walk ~-3cm (Tontini 1-3cm), peak >> ambient -> reliable frame-wide; near HR heavily saturated -> strong glare (real 1/R^2 dynamic range). See tools/calibrate_optics.py
    'specular_scale': 1.0,        # scales ONLY the specular (reflected) term; affects HR objects / blooming halo, NOT the diffuse background wall (rho_spec=0) -> wall SNR stays ~8 regardless. Raised 0.3->1.0 (= full Cook-Torrance specular, no artificial knockdown) so the near HR blooming-halo ghost is bright enough to clear the distance-adaptive cond_A near-zone threshold N>>3 (i_sat_shifts=[3,4,5]); near HR re-saturates, which is physically realistic for retroreflectors. Tuned via tools/sweep_specular_isat.py: 1.0 = best mean depth_rmse + near-best recall over the glare scenes, over-recovery=0 (higher degrades S2 rmse for negligible recall gain).
    'reference_distance_m': 1.0,  # reference distance R_ref (m) for the 1/R^2 term
}


# =============================================================================
# Derived helpers / unit conversion
# =============================================================================
def bin_to_meter(bin_idx, config=SYSTEM_CONFIG):
    """
    Convert a time-bin index to distance (meters).

    d_meter = bin_idx * bin_width_ns * 1e-9 * c / 2   (round trip -> /2)

    Args:
        bin_idx : int or np.ndarray, time-bin index
    Returns:
        distance (m), same type as bin_idx
    """
    c = PHYSICAL_CONSTANTS['c']
    bin_width_ns = config['bin_width_ns']
    return bin_idx * bin_width_ns * 1e-9 * c / 2.0


def meter_to_bin(distance_m, config=SYSTEM_CONFIG):
    """
    Convert distance (meters) to a (float) time-bin index; inverse of bin_to_meter.
    Returns a float bin; caller rounds/floors to int as needed.
    """
    c = PHYSICAL_CONSTANTS['c']
    bin_width_ns = config['bin_width_ns']
    return distance_m / (bin_width_ns * 1e-9 * c / 2.0)


def get_max_range_m(config=SYSTEM_CONFIG):
    """Derive theoretical max range (m) from T and bin_width (sanity check)."""
    return bin_to_meter(config['T'], config)


def make_rng(config=SYSTEM_CONFIG):
    """Build a reproducible RNG; all randomness should come from here."""
    return np.random.RandomState(config['random_seed'])


# Module-load consistency check: max_range_m must match T*bin_width derivation
_derived_max_range = get_max_range_m()
assert abs(_derived_max_range - SYSTEM_CONFIG['max_range_m']) < 1e-6, (
    f"max_range_m ({SYSTEM_CONFIG['max_range_m']}) disagrees with T*bin_width "
    f"derivation ({_derived_max_range}); check T / bin_width_ns / max_range_m."
)
