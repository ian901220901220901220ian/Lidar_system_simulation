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
    # Spatial blooming: a single fixed lens PSF, CALIBRATED against the 2026-08 bench
    # capture (docs/CALIBRATION_LOG.md, plots/fig5_10_sim_vs_real.py). Sigmas are angular
    # quantities; these are the bench-fitted values (5.0 / 1.0 px at the bench's 1.906
    # mrad pixel) re-expressed at this config's 1.367 mrad pixel, i.e. x1.394.
    'psf_sigma_x_px': 6.97,      # horizontal PSF sigma (px) = 9.53 mrad. Fitted on the black + white targets; the retro target was held out and came back within its measured band
    'psf_sigma_y_px': 1.39,      # vertical PSF sigma (px) = 1.91 mrad. Fitted on black + white; the bench is strongly anisotropic (32 channels share the row optics, rows are separate scan positions), so sigma_y << sigma_x. Was 0.0, which the capture falsified
    'bloom_threshold_photons': 0.0,  # 0 = ONE fixed PSF convolved over the whole frame, no gate and no intensity tiers. The bench capture killed both predecessors: a material gate is a cliff at rho=0.7 but matte black blooms too, and 3 intensity tiers cap the halo ratio at 3x while the measured white/black ratio is 4.2x. With a fixed PSF the halo widens with brightness on its own (more of the wing clears the background echo), which reproduced the held-out retro target

    'glare_contamination_frac': 0.20,  # GT: a pixel counts as glare-affected once light the PSF brought in from another range reaches this fraction of its own echo (spad_model.bloom_contamination). Replaces the old "dilate the HR-material mask by 3*psf_sigma", which assumed only HR surfaces bloom and, at the calibrated sigma, grew to a flat +-21 px no matter how bright anything was. Being a ratio, the extent now scales with source brightness on its own. Chosen by rule, not taste: B1 (suppression off) is the worst case for glare, so the mask must cover 100% of the pixels B1 gets wrong; subject to that, tighter is better. 0.20 holds 100% coverage on S2/S3/S5/S6 with margin (coverage only starts slipping at 0.50) while cutting the old mask's clean-pixel share by ~40%. See tools/show_glare_mask.py

    # --- Ambient ---
    'ambient_kcps': 4200.0,      # ambient trigger rate (kcps), shared noise floor. CALIBRATED so the 28m Lambertian wall has contrast SNR = signal/floor = 4 (floor ~99 counts/bin, wall peak signal ~390). Recalibrated 3000->4200 after the optics 1/pi fix + optics_constant retune (the criterion is SNR=4 at the 28m wall, per 2026-06-15). NOTE: treated as already-detected rate (not x PDP) - known model simplification.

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
        'K_sig': 2.0,            # cond_B noise-floor multiplier (echo_valid_thr = K_sig*noise*cm_size = K_sig*525). Re-swept 2026-08-09 on the bench-calibrated forward model; the old "higher is always better" note was written for the narrow pre-calibration PSF and no longer holds. The threshold has to thread a window only 1.2x wide, and BOTH of its walls are made by the same lens PSF: light leaks OUTWARD past the object edge (the halo, whose genuine wall 2nd-peak measures ~1082 counts and MUST pass) and equally INWARD into the silhouette (a false wall echo of ~894 counts at the border, which must NOT pass, or the object's rim gets thrown to the background). They are near mirror images about the edge, hence the narrow gap. thr must land in (894, 1082) -> K_sig in (1.70, 2.06). At 2.0 (thr 1050) the clean 28 m wall still clears by 1.32x, where 2.5 left only 1.05x and any bloom suppression pushed a good echo under it. Evidence: tools/inspect_ours.py, results/debug/ksig/
        'cm_size': 5,            # Center-of-Mass sliding window size (bins) for Top-2 peak search
        'delta_T_bins': 2,       # spatial-correlation tolerance (bins) ~0.75m, "neighbor on same object?"
        'zone_short_max_m': 4.125,  # Stage 2 zone: near upper bound = bin 11 (4.1 m), the boundary drawn in fig4-6. Below this I_sat = (N >> i_sat_shifts[0]) + noise
        'zone_mid_max_m': 11.625,   # Stage 2 zone: mid upper bound = bin 31 (11.6 m), per fig4-6. Below -> shifts[1], above -> shifts[2]
        'i_sat_shifts': [3, 4, 4], # I_sat = (N>>s)+noise per zone [near, mid, far]. RE-SWEPT (tools/sweep_isat_shifts.py) after the 2026-08 forward-model recalibration moved every count level; zones are independent, so each shift was scored only on the pixels landing in it. mid: recovery plateaus from s=3 and over-recovery starts at s=5 -> s=4. far: peaks at s=4, over-recovery at s=5 -> s=4; its binding constraint is "do not fire on the 28 m wall", not halo recovery, which is why it does NOT continue the 1/R^2 staircase down. near: NO benchmark pixel lands below 4.1 m, so it is UNCONSTRAINED by S1-S6 and is set one step tighter than mid per the 1/R^2 rationale in fig4-6 -- it does matter on the real bench, whose target sits at 3.0 m. Re-sweep it once a near-range scene exists. The old cost note ("the dimmer OUTER halo can't clear the threshold, recall ~1.0->0.75") no longer applies: the two-layer Stage 3 recovers those edges by continuity instead of by threshold.
    },

    # --- B2: OS-CFAR (classic adaptive detection) ---
    'oscfar': {
        'N_train': 16,          # training cells (reference window, power of 2), local noise estimate
        'N_guard': 2,           # guard cells; excluded around CUT to avoid target leakage
        'k_idx': 12,            # order statistic rank (3N/4); k-th sorted value as noise estimate Z
        'alpha': 2.0,           # threshold multiplier, threshold = alpha * Z. ROC-tuned from the spec's initial 4.0 (CLAUDE.md 5.2): at 4.0 the threshold sits above this sim's wall echo -> ~9% coverage, collapsing the cross-algorithm common-valid mask. Re-tuned 2.5->2.0 when ambient reverted 1640->3000 (wall SNR 8->6, noise floor 41->75): at 2.5 the dim beam edges no longer clear the higher floor (S1 central coverage fell to ~0.91); 2.0 restores ~0.995 coverage while STILL rejecting a 1.3x bump (genuine adaptive thresholding, see test_adaptive_threshold_suppresses_small_bump). RE-SWEPT 2026-08-09 on the bench-calibrated model over alpha in [1.1 .. 4.0] and it is now completely INSENSITIVE: coverage is 1.000 and mean depth_rmse is 5.232 vs 5.231 across the whole range. The recalibration raised the signal far above the CFAR threshold, so detection sensitivity stopped being the binding constraint -- what limits B2 is its SINGLE-TARGET output framework, which locks onto the strongest peak (the glare ghost) no matter where the threshold sits. Kept at 2.0. This is worth stating in the thesis: B2 cannot be made competitive by tuning alpha, so the comparison is not a matter of baseline tuning. See tools/tune_oscfar_alpha.py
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
        'recover_bg_frac': 0.70,    # Step-3 recovery gate: only recover a near return to the background plane if its on-plane (background) echo is >= this fraction of the typical fully-visible wall brightness. A genuine glare ghost sits in front of the FULLY visible wall (bg echo ~ full brightness); a solid object's edge only exposes a faint sub-pixel SLIVER of background -> weak bg echo -> NOT recovered (so we never push a real foreground surface onto the wall). RE-CHECKED 2026-08-11 over the FULL scene set: the 08-09 sweep scored only on S1/S2/S3/S6 and left out S5, the very scenes this gate decides. Adding them, the answer depends on weighting -- per-ROW it is 0.78, per-SCENARIO (S5's four rotations averaged into one score first) it is 0.70. Scenario-equal is the declared rule, because per-row lets a scenario dominate merely by having been swept at more angles, so 0.70 stands. Note the underlying limit is NOT tunable: the object-vs-halo window narrows with object width (x1.57 at 128 px, x1.20 at 31 px, x1.02 at 6 px), so below ~2*sigma_x no threshold separates a thin object from a halo -- see docs/CH6_results_outline.md 6.2.4. Retuned 0.85->0.70 on 2026-08-09 for the bench-calibrated PSF, which dimmed the halo's genuine wall echo to 0.72-0.79 of full brightness (p10 over S2/S3/S6) and so put it UNDER the old gate -- 0.85 was rejecting 20-56% of the pixels that needed recovery. Object pixels, which the gate must keep rejecting, sit at p90 = 0.66, leaving a window of only (0.66, 0.79); 0.70 is its rmse optimum on S2 and S3. NOTE this is the SAME physical window OURS's K_sig has to thread (config ALGORITHM_CONFIG['ours']['K_sig']): both gates ultimately ask "does a real background echo survive here", and the answer is set by how far the lens PSF carries the wall inward past the object edge, not by anything algorithmic. The other UDF knobs (plane_front_tol_m / I_thr_ratio / msac_inlier_thr_m) were re-swept at the same time and are completely flat -- only I_thr_ratio >= 0.20 breaks it, by cutting the wall echo itself.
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
    'optics_constant': 0.047,     # overall optical calibration C_opt. Calibrated (6.2) with background 28m as the main Lambertian reference: 28m walk ~+2.9cm (Tontini 1-3cm); pile-up walk grows toward near range (10m ~-12cm). Retuned 0.01->0.047 after the Lambertian 1/pi fix (which dimmed the diffuse wall ~pi x); this restores the wall signal level. See tools/calibrate_optics.py
    'specular_scale': 1.0,        # scales ONLY the specular (reflected) term; affects HR objects / blooming halo, NOT the diffuse background wall (rho_spec=0) -> wall SNR stays ~8 regardless. Raised 0.3->1.0 (= full Cook-Torrance specular, no artificial knockdown) so the near HR blooming-halo ghost is bright enough to clear the distance-adaptive cond_A near-zone threshold N>>3 (i_sat_shifts=[3,4,5]); near HR re-saturates, which is physically realistic for retroreflectors. Tuned via tools/sweep_specular_isat.py: 1.0 = best mean depth_rmse + near-best recall over the glare scenes, over-recovery=0 (higher degrades S2 rmse for negligible recall gain).
    'reference_distance_m': 1.0,  # reference distance R_ref (m) for the 1/R^2 term
    # --- Retroreflector channel (retro-BRDF; replaces "low-m specular as fake retro") ---
    # A retroreflector returns light toward the SOURCE, so in a monostatic LiDAR it stays
    # bright over a wide entrance-angle cone (NOT a narrow mirror lobe). Modeled as a separate
    # channel: retro_recv = rho_retro * f_obs(alpha) * f_ent(beta) * geometric_term, sharing the
    # SAME 1/R^2 geometric term (its "doesn't fade with range" comes from the gain in rho_retro,
    # not from dropping 1/R^2).
    'retro_alpha0_deg': 0.3,      # observation-angle half-width (deg): retro return falls off as the
                                  #   transceiver baseline opens the angle alpha between illum & view. f_obs=exp(-(alpha/alpha0)^2).
    'retro_beta_max_deg': 40.0,   # entrance-angle (beta) cutoff (deg): retro sheeting keeps returning up to ~this tilt, then drops.
    'retro_baseline_m': 0.0,      # transmit/receive baseline (m). Coaxial => 0 => alpha=0 => f_obs=1.
    'retro_scale': 0.11,          # global retro de-rating. Our system is slightly NON-coaxial, but we
                                  #   keep the fast coaxial approximation (baseline=0 -> f_obs=1) and fold the
                                  #   real observation-angle loss into this constant instead. 0.11 brings the
                                  #   face-on HR retro share from ~93% down to ~60% of the returned photons
                                  #   (diffuse+specular+retro). Scales ONLY retro; does not affect the fraction's
                                  #   dependence on optics_constant (which cancels in the ratio).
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
