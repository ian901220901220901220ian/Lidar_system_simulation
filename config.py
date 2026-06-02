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
    'gaussian_sigma_normalized': 0.675,  # DOE Gaussian profile sigma. 0.675 -> center/edge intensity ~3:1 (exp(0.5/sigma^2)=3)

    # --- SPAD / sensor physics ---
    'dead_time_ns': 20.0,        # non-paralyzable dead-time (ns). Detector blocked after a trigger -> pile-up root cause
    'pdp': 0.01,                 # Photon Detection Probability (per-photon, device constant). Lowered 0.05->0.01: de-saturates near objects so an HR object's blooming halo stays brighter than a same-depth normal (diffuse) object at all d>3m (halo/normal min ~1.7). Paired with ambient_kcps to keep wall SNR=8. See tools/probe_noise_and_rp.py
    'fill_factor': 0.3,          # fill factor FF, active photosensitive area fraction
    # Spatial blooming (line-scan): strong echoes spread to neighbors via optical/sensor crosstalk
    'psf_sigma_x_px': 1.5,       # horizontal blooming PSF sigma (pixels); line-scan spreads mainly in x
    'psf_sigma_y_px': 0.0,       # vertical (rows are independent in line-scan, hence 0)
    'bloom_threshold_photons': 30.0,  # intensity-gated blooming: only pixels with peak signal > this (photons/pulse) bloom. Blooming = high-intensity lens imperfection, so weak echoes (clean bg ~7.5-10) must NOT spread spurious echoes. Set to 30 (~half the 25m HR signal-peak ~62 at specular_scale=0.3) so even far HR objects still bloom. 0 = legacy uniform blur. See tools/probe (signal-domain analysis)

    # --- Ambient ---
    'ambient_kcps': 1640.0,      # ambient trigger rate (kcps), shared noise floor (~70->lower with PDP). Set so 28m wall SNR=8 at pdp=0.01 (lowered from 3000 as PDP dropped). NOTE: treated as already-detected rate (not x PDP) - known model simplification.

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
        'zone_short_max_m': 10.0,# Stage 2 zone: near upper bound (m); below this I_sat = N >> i_sat_shifts[0]
        'zone_mid_max_m': 20.0,  # Stage 2 zone: mid upper bound (m); below -> shifts[1], above -> shifts[2]
        'i_sat_shifts': [3, 4, 5], # I_sat = (N>>n)+noise per zone [near, mid, far]: GENUINELY distance-adaptive (Stage-2 LUT mirrors 1/R^2). near N>>3=1250 / mid N>>4=625 / far N>>5=312 (+noise). Replaces the flat [5,5,5] (which neutered Stage 2 -> cond_A behaved like a single global gate). COST: the dimmer OUTER blooming halo can't clear the higher near threshold, so recall ~1.0->0.75 and depth_rmse rises (S2 0.17->1.6) vs the flat config - an accepted trade for a true distance-adaptive cond_A. Requires specular_scale=1.0 so the near halo ghost is bright enough to clear N>>3 (see specular_scale note). Tuned with tools/sweep_specular_isat.py (over-recovery stays 0 via cond_B).
    },

    # --- B2: OS-CFAR (classic adaptive detection) ---
    'oscfar': {
        'N_train': 16,          # training cells (reference window, power of 2), local noise estimate
        'N_guard': 2,           # guard cells; excluded around CUT to avoid target leakage
        'k_idx': 12,            # order statistic rank (3N/4); k-th sorted value as noise estimate Z
        'alpha': 2.5,           # threshold multiplier, threshold = alpha * Z. ROC-tuned from the spec's initial 4.0 (CLAUDE.md 5.2): at 4.0 the threshold sits above this sim's wall echo (SNR~8) -> ~9% coverage, collapsing the cross-algorithm common-valid mask. 2.5 gives ~full central coverage (S1/S2 ~0.999) while still abstaining on the dimmest noise edges (genuine adaptive thresholding). See tools/tune_oscfar_alpha.py
    },

    # --- B3: UDF (Xie 2025) point-cloud post-processing ---
    'udf': {
        'I_thr_ratio': 0.05,        # intensity threshold = 5% of max intensity (per-scene adaptive), remove veiling noise
        'msac_inlier_thr_m': 0.05,  # MSAC plane-fit inlier distance threshold (m)
        'ellipse_sigma_mult': 2.5,  # adaptive error ellipse size (x local density sigma), remove blooming outliers
        'knn_neighbors': 20,        # k-NN neighborhood size for local plane fit
        'msac_iterations': 50,      # MSAC iterations K (dominant FLOPs term)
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
