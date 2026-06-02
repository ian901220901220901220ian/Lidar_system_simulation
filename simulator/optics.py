# -*- coding: utf-8 -*-
"""
optics.py - Reflection + scattering model (Lambertian diffuse + Cook-Torrance specular).

Responsibilities (CLAUDE.md 6.1 step 3, a key fidelity module):
    convert geometry "hits" into "expected photons returning to the sensor aperture".

Model (compromise: simple diffuse + rigorous microfacet specular):
    returned reflectance = diffuse_term + specular_term

    [Diffuse] Lambertian (energy-conserving; energy taken by specular is not double-counted):
        diffuse_term = (1 - F) * rho_diff * cos theta

    [Specular] Cook-Torrance microfacet (Beckmann D x Smith G x Fresnel F):
        F = F0 + (1 - F0) * (1 - cos theta)^5            # Schlick, F0 = rho_spec
        D = exp(-tan^2 theta / m^2) / (pi * m^2 * cos^4 theta)   # Beckmann, m=roughness
        G = [ cos / (cos*(1-k) + k) ]^2,  k = (m+1)^2/8  # Smith-Schlick masking
        specular_brdf = D * F * G / (4 cos^2 theta)
        specular_term = specular_brdf * cos theta

    Monostatic coaxial assumption: incidence = view angle = theta (normal vs -ray_dir).
    Low roughness + near-normal (theta->0) makes Beckmann D blow up -> physical glare / pile-up source.

    Geometric term (LiDAR 1/R^2 falloff + horizontal Gaussian beam):
        geometric_term = peak_photons * beam_weight(j) * (R_ref / R)^2 * optics_constant
        (aperture area, 1/pi etc. lumped into optics_constant; calibrated in 6.2)

Output is "expected photons per pulse per sub-ray returning to the aperture" (before
PDP/FF/Poisson). SPAD physics is left to spad_model.py (module separation, CLAUDE.md 9.1).
"""

import numpy as np

from .geometry import RaycastResult
from .scene import Scene

_EPS = 1e-6


def _cook_torrance_reflectance(cos_th, rho_spec, rho_diff, roughness):
    """
    Vectorized "effective reflectance returned toward the sensor", split into
    (diffuse, specular). All inputs are same-shape ndarrays; cos_th clipped to [0, 1].
    Returns: (diffuse_term, specular_term), same shape.
    """
    # numerical guard: specular denominator has cos^4 theta; at grazing (cos->0) it blows up
    cos_safe = np.clip(cos_th, _EPS, 1.0)
    m = np.maximum(roughness, 1e-4)
    m2 = m * m

    # --- Fresnel (Schlick), F0 = rho_spec ---
    F = rho_spec + (1.0 - rho_spec) * (1.0 - cos_safe) ** 5

    # --- Beckmann distribution D ---
    tan2 = (1.0 - cos_safe ** 2) / (cos_safe ** 2)
    D = np.exp(-tan2 / m2) / (np.pi * m2 * cos_safe ** 4)

    # --- Smith-Schlick masking G (monostatic: incidence=view, so G = G1^2) ---
    k = (m + 1.0) ** 2 / 8.0
    G1 = cos_safe / (cos_safe * (1.0 - k) + k)
    G = G1 * G1

    specular_brdf = (D * F * G) / (4.0 * cos_safe ** 2)

    # diffuse times cos (projection); specular times cos (rendering-equation cos_o)
    diffuse_term = (1.0 - F) * rho_diff * cos_th
    specular_term = specular_brdf * cos_th

    # backface / grazing (cos ~ 0): zero specular to avoid residual numerical noise
    specular_term = np.where(cos_th <= _EPS, 0.0, specular_term)
    return diffuse_term, specular_term


def compute_received_photons(rc: RaycastResult, scene: Scene, config,
                             optics_config, debug: bool = False,
                             return_components: bool = False):
    """
    Compute expected returned photons per (pixel, sub-ray) (per pulse, pre-SPAD).

    Args:
        rc            : RaycastResult (from geometry.raycast_scene)
        scene         : Scene (provides reflectance / roughness lookup)
        config        : SYSTEM_CONFIG
        optics_config : OPTICS_CONFIG
        debug         : if True, print intermediate stats (checkpoint)
        return_components : if True, also return (diffuse, specular) components
    Returns:
        received : (H, W, R) np.ndarray; missed rays are 0
        (if return_components) also diffuse_recv, specular_recv
    """
    # --- material lookup (vectorized by material_id) ---
    rho_spec_lut, rho_diff_lut, rough_lut = scene.reflectivity_lookup()
    spec = rho_spec_lut[rc.material_id]      # (H, W, R)
    diff = rho_diff_lut[rc.material_id]
    rough = rough_lut[rc.material_id]

    # --- angle-dependent reflectance (Lambertian + Cook-Torrance) ---
    cos_th = np.clip(rc.cos_incidence(), 0.0, 1.0)
    diffuse_term, specular_term = _cook_torrance_reflectance(cos_th, spec, diff, rough)

    # --- geometric term: laser energy x horizontal Gaussian beam x 1/R^2 falloff ---
    R_dist = rc.t_hit
    R_ref = optics_config['reference_distance_m']
    with np.errstate(divide='ignore', invalid='ignore'):
        falloff = (R_ref / R_dist) ** 2
    beam = rc.beam_weight[None, :, None]     # (1, W, 1) broadcast across x
    geometric_term = config['peak_photons'] * beam * falloff * optics_config['optics_constant']

    diffuse_recv = diffuse_term * geometric_term
    # specular_scale lowers ONLY the specular (reflected) energy of glossy/HR objects;
    # the diffuse (scattering) term - which the background wall relies on - is untouched.
    # This de-saturates HR objects / their blooming halo WITHOUT dimming the wall.
    specular_recv = specular_term * geometric_term * optics_config.get('specular_scale', 1.0)
    received = diffuse_recv + specular_recv

    # zero misses + clean inf/nan
    valid = rc.valid
    received = np.where(valid, received, 0.0)
    received = np.nan_to_num(received, nan=0.0, posinf=0.0, neginf=0.0)
    diffuse_recv = np.nan_to_num(np.where(valid, diffuse_recv, 0.0), nan=0.0, posinf=0.0, neginf=0.0)
    specular_recv = np.nan_to_num(np.where(valid, specular_recv, 0.0), nan=0.0, posinf=0.0, neginf=0.0)

    if debug:
        _print_optics_debug(received, diffuse_recv, specular_recv, cos_th, rc, scene)

    if return_components:
        return received, diffuse_recv, specular_recv
    return received


def _print_optics_debug(received, diffuse_recv, specular_recv, cos_th, rc: RaycastResult, scene: Scene):
    """Print per-material and angle-dependent returned-photon stats (checkpoint)."""
    print("[optics.py checkpoint] compute_received_photons (Lambertian + Cook-Torrance)")
    print(f"  received photons (per pulse, per sub-ray): "
          f"min={received.min():.2f} max={received.max():.2f} mean={received.mean():.2f}")

    name_lut = {scene.background.object_id: f"background(z={scene.background.z_m:.1f}m)"}
    for o in scene.objects:
        name_lut[o.object_id] = f"{o.name}(rho={o.rho_total:.2f},m={o.roughness:.2f})"

    print("  per-material mean received / diffuse / specular:")
    for mid in np.unique(rc.material_id):
        mask = rc.material_id == mid
        label = name_lut.get(int(mid), f"id={mid}")
        print(f"    id={mid:2d} {label:32s} tot={received[mask].mean():9.2f} "
              f"diff={diffuse_recv[mask].mean():9.2f} spec={specular_recv[mask].mean():9.2f}")

    # angle dependence: near-perpendicular (glare) vs tilted (diffuse-dominated)
    perp = (cos_th > 0.99) & rc.valid
    tilt = (cos_th < 0.90) & (cos_th > 0.0) & rc.valid
    if perp.any():
        print(f"  perpendicular (cos_th>0.99): diff={diffuse_recv[perp].mean():.2f} "
              f"spec={specular_recv[perp].mean():.2f}  <-- glare source")
    if tilt.any():
        print(f"  tilted (cos_th<0.90)       : diff={diffuse_recv[tilt].mean():.2f} "
              f"spec={specular_recv[tilt].mean():.2f}  <-- specular drops fast")


def _plot_angle_sweep(optics_config, out_path):
    """
    Validation figure: fixed material, sweep incidence theta in [0, 89] deg, plot the
    specular/diffuse reflectance for several roughness m. Confirms Beckmann behavior:
    smaller m -> narrower, taller specular lobe (strong only near-normal).
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    theta_deg = np.linspace(0.0, 89.0, 200)
    cos_th = np.cos(np.deg2rad(theta_deg))
    rho_spec, rho_diff = 0.6, 0.35
    roughness_list = [0.05, 0.1, 0.2, 0.4]

    fig, (ax_s, ax_d) = plt.subplots(1, 2, figsize=(13, 5))
    for m in roughness_list:
        diff_t, spec_t = _cook_torrance_reflectance(
            cos_th, np.full_like(cos_th, rho_spec),
            np.full_like(cos_th, rho_diff), np.full_like(cos_th, m))
        ax_s.semilogy(theta_deg, spec_t + 1e-12, label=f"m={m}")
        ax_d.plot(theta_deg, diff_t, label=f"m={m}")
    ax_s.set(title="specular reflectance vs incidence angle (Beckmann)",
             xlabel="incidence angle (deg)", ylabel="specular term (log)")
    ax_s.grid(True, which="both", ls="--", alpha=0.5); ax_s.legend()
    ax_d.set(title="diffuse reflectance vs incidence angle (Lambertian, energy-conserving)",
             xlabel="incidence angle (deg)", ylabel="diffuse term")
    ax_d.grid(True, ls="--", alpha=0.5); ax_d.legend()
    plt.tight_layout()
    plt.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    # ---- Debug checkpoint: Cook-Torrance reflected light for a test scene ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
    from simulator.geometry import raycast_scene
    from simulator.scenes import s3_multi_object

    scene = s3_multi_object(SYSTEM_CONFIG)   # FOV-scaled (multi-object)

    rc = raycast_scene(scene, SYSTEM_CONFIG)
    received, diffuse_recv, specular_recv = compute_received_photons(
        rc, scene, SYSTEM_CONFIG, OPTICS_CONFIG, debug=True, return_components=True)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("optics")
        fig, axes = plt.subplots(1, 3, figsize=(16, 5))
        for ax, data, title in zip(
                axes,
                [diffuse_recv.sum(-1), specular_recv.sum(-1), received.sum(-1)],
                ["diffuse (Lambertian)", "specular (Cook-Torrance)", "total received"]):
            im = ax.imshow(np.log1p(data), cmap="inferno")
            ax.set_title(f"optics: {title} (log scale)")
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_optics_intensity.png")
        plt.tight_layout()
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved intensity maps -> {out}")

        # angle sweep validation (Beckmann lobe vs roughness)
        out2 = os.path.join(debug_dir, "debug_optics_angle_sweep.png")
        _plot_angle_sweep(OPTICS_CONFIG, out2)
        print(f"  saved angle sweep   -> {out2}")
    except Exception as e:
        print(f"  [warn] figures not saved: {e}")
