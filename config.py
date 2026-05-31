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
    'pdp': 0.05,                 # Photon Detection Probability (per-photon, device constant)
    'fill_factor': 0.3,          # fill factor FF, active photosensitive area fraction
    # Spatial blooming (line-scan): strong echoes spread to neighbors via optical/sensor crosstalk
    'psf_sigma_x_px': 1.5,       # horizontal blooming PSF sigma (pixels); line-scan spreads mainly in x
    'psf_sigma_y_px': 0.0,       # vertical (rows are independent in line-scan, hence 0)

    # --- Ambient ---
    'ambient_kcps': 3000.0,      # ambient trigger rate (kilo-counts per second), shared noise floor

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
        'K_sig': 1.5,            # noise-floor multiplier (spec was 4.0; lowered to 1.5 to detect the weaker background 2nd peak, see tools/inspect_ours.py)
        'cm_size': 5,            # Center-of-Mass sliding window size (bins) for Top-2 peak search
        'delta_T_bins': 2,       # spatial-correlation tolerance (bins) ~0.75m, "neighbor on same object?"
        'zone_short_max_m': 10.0,# Stage 2 zone: near upper bound (m); below this I_sat = N_pulses >> 2
        'zone_mid_max_m': 20.0,  # Stage 2 zone: mid upper bound (m); below -> >> 4, above -> >> 6
    },

    # --- B2: OS-CFAR (classic adaptive detection) ---
    'oscfar': {
        'N_train': 16,          # training cells (reference window, power of 2), local noise estimate
        'N_guard': 2,           # guard cells; excluded around CUT to avoid target leakage
        'k_idx': 12,            # order statistic rank (3N/4); k-th sorted value as noise estimate Z
        'alpha': 4.0,           # threshold multiplier, threshold = alpha * Z (initial, ROC-tuned later)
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
