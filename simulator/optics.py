# -*- coding: utf-8 -*-
"""
optics.py - Reflection + scattering model (Lambertian diffuse + Cook-Torrance specular).

Responsibilities (CLAUDE.md 6.1 step 3, a key fidelity module):
    convert geometry "hits" into "expected photons returning to the sensor aperture".

Model (compromise: simple diffuse + rigorous microfacet specular):
    returned reflectance = diffuse_term + specular_term

    [Diffuse] Lambertian (energy-conserving; energy taken by specular is not double-counted):
        diffuse_term = (1 - F) * (rho_diff / pi) * cos theta   # proper Lambertian BRDF rho/pi

    [Specular] Cook-Torrance microfacet (Beckmann D x Smith G x Fresnel F), monostatic:
        F = F0 = rho_spec                                # const: coaxial h=v -> theta_d=0 (no Schlick)
        D = exp(-tan^2 theta / m^2) / (pi * m^2 * cos^4 theta)   # Beckmann, m=roughness
        a = 1/(m tan theta); G1 = (3.535a+2.181a^2)/(1+2.276a+2.577a^2) if a<1.6 else 1  # Walter 2007
        G = G1^2                                         # Beckmann-matched Smith (incidence=view)
        specular_brdf = D * F * G / (4 cos^2 theta)
        specular_term = specular_brdf * cos theta        # = D F G / (4 cos theta)

    [Retro] dedicated retroreflector channel (see compute_received_photons, needs R):
        retro_term = rho_retro * f_obs(alpha) * f_ent(beta),  shares the SAME 1/R^2 geometric term
        f_obs(alpha) = exp(-(alpha/alpha0)^2)            # observation-angle narrow peak; coaxial alpha~0 -> ~1
        f_ent(beta)  = cos beta  if beta <= beta_max else 0     # entrance-angle wide support, cutoff ~40deg

    Monostatic coaxial assumption: incidence = view angle = theta (normal vs -ray_dir).
    Glare source: at theta->0 Beckmann D does NOT diverge; D(0) = 1/(pi*m^2) is a FINITE peak,
    so a small roughness m gives a tall (1/m^2) but bounded specular spike. (The cos^4 theta in
    D's denominator only blows up at grazing theta->90, where the exp(-tan^2/m^2) factor kills it.)
    Retroreflective targets (signs/plates) are NOT modeled as low-m mirrors but via a dedicated
    retro channel (see compute_received_photons): wide entrance-angle return toward the source.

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
    # numerical guard: D's cos^4 theta only diverges at grazing (cos->0); clip for safety
    cos_safe = np.clip(cos_th, _EPS, 1.0)
    m = np.maximum(roughness, 1e-4)
    m2 = m * m

    # --- Fresnel (B1): monostatic coaxial -> half-vector h = v -> theta_d (light-vs-half) = 0
    #     -> Schlick's (1 - cos theta_d)^5 term vanishes -> F = F0 = rho_spec (a constant).
    #     Equals the old (1-cos)^5 form at theta->0; the difference is only at oblique angles,
    #     where for a coaxial transceiver the constant F0 is the physically correct value. ---
    F = rho_spec * np.ones_like(cos_safe)

    # --- Beckmann distribution D ---
    tan2 = (1.0 - cos_safe ** 2) / (cos_safe ** 2)
    D = np.exp(-tan2 / m2) / (np.pi * m2 * cos_safe ** 4)

    # --- Smith masking G (B2): Beckmann-matched rational approximation (Walter et al. 2007),
    #     replacing the Schlick-GGX k=(m+1)^2/8 (which is for GGX/direct lighting, not Beckmann).
    #     a = 1/(m tan theta); at theta->0, a->inf -> G1->1, so the glare peak is unaffected;
    #     the correction only matters at grazing angles. ---
    tan = np.sqrt(tan2)
    a = 1.0 / (m * np.maximum(tan, 1e-6))
    G1 = np.where(a < 1.6, (3.535 * a + 2.181 * a * a) / (1.0 + 2.276 * a + 2.577 * a * a), 1.0)
    G = G1 * G1                                  # monostatic: incidence = view -> G = G1^2

    specular_brdf = (D * F * G) / (4.0 * cos_safe ** 2)

    # diffuse: proper Lambertian BRDF rho/pi, times cos (projection)
    # (B3) TODO[calib]: the /pi lowers diffuse by ~pi vs the old (rho_diff*cos) form, so the
    # diffuse:specular ratio shifts ~pi-fold and the background wall gets dimmer relative to
    # specular/retro. This is the physically correct Lambertian normalization, NOT a bug, but
    # OPTICS_CONFIG['optics_constant'] (calibrated in 6.2 against the 28m wall) MUST be re-run.
    diffuse_term = (1.0 - F) * (rho_diff / np.pi) * cos_th
    specular_term = specular_brdf * cos_th       # times cos (rendering-equation cos_o)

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
        return_components : if True, also return (diffuse, specular, retro) components
    Returns:
        received : (H, W, R) np.ndarray; missed rays are 0
        (if return_components) also diffuse_recv, specular_recv, retro_recv
    """
    # --- material lookup (vectorized by material_id) ---
    rho_spec_lut, rho_diff_lut, rough_lut, rho_retro_lut = scene.reflectivity_lookup()
    spec = rho_spec_lut[rc.material_id]      # (H, W, R)
    diff = rho_diff_lut[rc.material_id]
    rough = rough_lut[rc.material_id]
    retro = rho_retro_lut[rc.material_id]    # retro gain (0 for non-retro)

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

    # --- retro channel: retroreflective return toward the source (signs/plates). NOT a mirror
    #     lobe: it stays bright over a wide entrance-angle cone beta up to a cutoff, then drops.
    #     beta = incidence angle (monostatic); alpha = observation angle from the transceiver
    #     baseline (0 for a coaxial system -> f_obs ~ 1). Shares the SAME 1/R^2 geometric term -
    #     its "doesn't fade with range" comes from the gain in rho_retro, not from dropping R. ---
    with np.errstate(divide='ignore', invalid='ignore'):
        beta_deg = np.degrees(np.arccos(np.clip(cos_th, 0.0, 1.0)))
        alpha_deg = np.degrees(np.arctan(optics_config.get('retro_baseline_m', 0.0) /
                                         np.maximum(R_dist, 1e-6)))      # coaxial baseline=0 -> alpha=0
    f_obs = np.exp(-(alpha_deg / optics_config.get('retro_alpha0_deg', 0.3)) ** 2)   # ~1 coaxial
    # cutoff is inclusive with a tiny epsilon so an exactly-at-beta_max entrance angle still returns
    f_ent = np.where(beta_deg <= optics_config.get('retro_beta_max_deg', 40.0) + 1e-6, cos_th, 0.0)  # cos beta, cutoff
    retro_term = retro * f_obs * f_ent
    # retro_scale: global de-rating that approximates the slight non-coaxiality of the real system
    # (we keep the fast coaxial f_obs=1 and fold the observation-angle loss into this constant).
    retro_recv = retro_term * geometric_term * optics_config.get('retro_scale', 1.0)

    received = diffuse_recv + specular_recv + retro_recv

    # zero misses + clean inf/nan
    valid = rc.valid
    received = np.where(valid, received, 0.0)
    received = np.nan_to_num(received, nan=0.0, posinf=0.0, neginf=0.0)
    diffuse_recv = np.nan_to_num(np.where(valid, diffuse_recv, 0.0), nan=0.0, posinf=0.0, neginf=0.0)
    specular_recv = np.nan_to_num(np.where(valid, specular_recv, 0.0), nan=0.0, posinf=0.0, neginf=0.0)
    retro_recv = np.nan_to_num(np.where(valid, retro_recv, 0.0), nan=0.0, posinf=0.0, neginf=0.0)

    if debug:
        _print_optics_debug(received, diffuse_recv, specular_recv, retro_recv, cos_th, rc, scene)

    if return_components:
        return received, diffuse_recv, specular_recv, retro_recv
    return received


def _print_optics_debug(received, diffuse_recv, specular_recv, retro_recv, cos_th, rc: RaycastResult, scene: Scene):
    """Print per-material and angle-dependent returned-photon stats (checkpoint)."""
    print("[optics.py checkpoint] compute_received_photons (Lambertian + Cook-Torrance + retro)")
    print(f"  received photons (per pulse, per sub-ray): "
          f"min={received.min():.2f} max={received.max():.2f} mean={received.mean():.2f}")

    name_lut = {scene.background.object_id: f"background(z={scene.background.z_m:.1f}m)"}
    for o in scene.objects:
        name_lut[o.object_id] = f"{o.name}(rho={o.rho_total:.2f},m={o.roughness:.2f},retro={o.rho_retro:.1f})"

    print("  per-material mean received / diffuse / specular / retro:")
    for mid in np.unique(rc.material_id):
        mask = rc.material_id == mid
        label = name_lut.get(int(mid), f"id={mid}")
        print(f"    id={mid:2d} {label:40s} tot={received[mask].mean():9.2f} "
              f"diff={diffuse_recv[mask].mean():9.2f} spec={specular_recv[mask].mean():9.2f} "
              f"retro={retro_recv[mask].mean():9.2f}")

    # angle dependence: near-perpendicular (glare) vs tilted (diffuse-dominated)
    perp = (cos_th > 0.99) & rc.valid
    tilt = (cos_th < 0.90) & (cos_th > 0.0) & rc.valid
    if perp.any():
        print(f"  perpendicular (cos_th>0.99): diff={diffuse_recv[perp].mean():.2f} "
              f"spec={specular_recv[perp].mean():.2f} retro={retro_recv[perp].mean():.2f}  <-- glare source")
    if tilt.any():
        print(f"  tilted (cos_th<0.90)       : diff={diffuse_recv[tilt].mean():.2f} "
              f"spec={specular_recv[tilt].mean():.2f} retro={retro_recv[tilt].mean():.2f}  <-- specular drops fast")


def _retro_term_curve(cos_th, optics_config, rho_retro=8.0):
    """Retro channel vs angle for a coaxial system (alpha=0 -> f_obs=1): rho_retro * cos beta,
    cut off beyond retro_beta_max_deg. Used by the angle-sweep / validation figures."""
    beta_deg = np.degrees(np.arccos(np.clip(cos_th, 0.0, 1.0)))
    f_ent = np.where(beta_deg <= optics_config.get('retro_beta_max_deg', 40.0) + 1e-6, cos_th, 0.0)
    return rho_retro * f_ent       # f_obs = 1 (coaxial)


def _plot_angle_sweep(optics_config, out_path):
    """
    Validation figure: fixed material, sweep incidence theta in [0, 89] deg, plot the
    specular/diffuse reflectance for several roughness m, plus the retro channel. Confirms:
    smaller m -> narrower, taller specular needle (strong only near-normal), whereas the retro
    channel stays flat-ish out to the ~40 deg cutoff then drops to zero (wide-cone return).
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    theta_deg = np.linspace(0.0, 89.0, 200)
    cos_th = np.cos(np.deg2rad(theta_deg))
    rho_spec, rho_diff = 0.04, 0.35           # dielectric F0 (retro sign): specular is a faint sheen
    roughness_list = [0.05, 0.1, 0.2, 0.4]

    fig, (ax_s, ax_d) = plt.subplots(1, 2, figsize=(13, 5))
    for m in roughness_list:
        diff_t, spec_t = _cook_torrance_reflectance(
            cos_th, np.full_like(cos_th, rho_spec),
            np.full_like(cos_th, rho_diff), np.full_like(cos_th, m))
        ax_s.semilogy(theta_deg, spec_t + 1e-12, label=f"specular m={m}")
        ax_d.plot(theta_deg, diff_t, label=f"diffuse m={m}")
    retro_t = _retro_term_curve(cos_th, optics_config, rho_retro=8.0)
    ax_s.semilogy(theta_deg, retro_t + 1e-12, 'k-', lw=2.5, label="retro (rho_retro=8)")
    ax_s.set(title="specular (needle) vs retro (wide cone) vs incidence angle",
             xlabel="incidence angle (deg)", ylabel="reflectance term (log)")
    ax_s.grid(True, which="both", ls="--", alpha=0.5); ax_s.legend(fontsize=8)
    ax_d.set(title="diffuse reflectance vs incidence angle (Lambertian rho/pi)",
             xlabel="incidence angle (deg)", ylabel="diffuse term")
    ax_d.grid(True, ls="--", alpha=0.5); ax_d.legend(fontsize=8)
    plt.tight_layout()
    plt.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def _reflectance_legacy(cos_th, rho_spec, rho_diff, roughness):
    """OLD pre-revision reflectance (Schlick F, Schlick-GGX G, diffuse WITHOUT 1/pi, low-m
    specular as the only glare source). Kept ONLY for the before/after validation figure."""
    cos_safe = np.clip(cos_th, _EPS, 1.0)
    m = np.maximum(roughness, 1e-4); m2 = m * m
    F = rho_spec + (1.0 - rho_spec) * (1.0 - cos_safe) ** 5
    tan2 = (1.0 - cos_safe ** 2) / (cos_safe ** 2)
    D = np.exp(-tan2 / m2) / (np.pi * m2 * cos_safe ** 4)
    k = (m + 1.0) ** 2 / 8.0
    G1 = cos_safe / (cos_safe * (1.0 - k) + k); G = G1 * G1
    spec = (D * F * G) / (4.0 * cos_safe ** 2) * cos_th
    spec = np.where(cos_th <= _EPS, 0.0, spec)
    diff = (1.0 - F) * rho_diff * cos_th
    return diff, spec


def validate_optics(optics_config=None, make_figure=True, verbose=True):
    """Assert-based validation of the revised reflection model (constant Fresnel, Beckmann-matched
    Smith G, Lambertian rho/pi, dedicated retro channel). Returns (checks, all_pass).

    HEADLINE check (the whole point of the revision): at theta=10deg a retroreflective target
    STILL glares (retro/peak ~ 0.985) while its specular lobe is already dead (spec/peak ~ 0)."""
    from config import OPTICS_CONFIG as _DEFAULT_OPT
    opt = optics_config or _DEFAULT_OPT
    thetas = np.array([0., 3., 5., 10., 20., 30., 40., 45., 60.])
    cos = np.cos(np.deg2rad(thetas))
    idx = {t: i for i, t in enumerate(thetas)}

    def channels(m, F0=0.04, rho_diff=0.35, rho_retro=1.0):
        diff, spec = _cook_torrance_reflectance(cos, np.full_like(cos, F0),
                                                np.full_like(cos, rho_diff), np.full_like(cos, m))
        retro = _retro_term_curve(cos, opt, rho_retro=rho_retro)
        return diff, spec, retro

    checks = []
    def chk(name, ok, detail=""):
        checks.append((name, bool(ok), detail))

    diff, spec, retro = channels(0.08)                 # representative HR material
    dn = diff / diff[0]; sn = spec / spec[0]; rn = retro / retro[0]

    # --- precise (tol +-2%) ---
    chk("diffuse(theta)/peak == cos (+-2%)", np.allclose(dn, cos, atol=0.02))
    chk("diffuse(60deg) == 0.500 (+-2%)", abs(dn[idx[60.]] - 0.5) <= 0.02, f"got {dn[idx[60.]]:.4f}")
    expect_r = np.where(thetas <= opt['retro_beta_max_deg'], cos, 0.0)
    chk("retro(theta)/peak == cos x cutoff (+-2%)", np.allclose(rn, expect_r, atol=0.02))
    chk("retro(30deg) == 0.866 (+-2%)", abs(rn[idx[30.]] - 0.866) <= 0.02, f"got {rn[idx[30.]]:.4f}")
    chk("retro(45deg) == 0.000 (>40deg cutoff)", rn[idx[45.]] == 0.0, f"got {rn[idx[45.]]:.4f}")

    # --- specular invariants ---
    mono = bool(np.all(np.diff(sn[thetas <= 50.]) <= 1e-9))
    chk("specular peak at theta=0 & monotone decr in [0,50]", (int(np.argmax(sn)) == 0) and mono)
    _, spec05, _ = channels(0.05)
    chk("spec(m=0.05, 5deg)/peak < 0.10", spec05[idx[5.]] / spec05[0] < 0.10,
        f"got {spec05[idx[5.]]/spec05[0]:.4f}")
    chk("spec(m=0.08, 10deg)/peak < 0.02", sn[idx[10.]] < 0.02, f"got {sn[idx[10.]]:.4f}")

    # --- HEADLINE: at 10deg, m<=0.10 -> retro alive (~0.985), specular dead (~0) ---
    head_ok = True; head_detail = []
    for m in (0.05, 0.08, 0.10):
        _, s, r = channels(m)
        rr = r[idx[10.]] / r[0]; ss = s[idx[10.]] / s[0]
        head_ok = head_ok and (abs(rr - 0.985) <= 0.02) and (ss < 0.05)
        head_detail.append(f"m={m}: retro/pk={rr:.3f} spec/pk={ss:.4f}")
    chk("HEADLINE retro still glares & specular dead @10deg (m<=0.10)", head_ok, " | ".join(head_detail))

    # --- cross-component sanity (formula-only, calibration-independent) ---
    d0, s0, _ = channels(0.08, F0=0.04, rho_diff=0.35)
    cross = f"HR_SIGN(F0=0.04,m=0.08,rho_diff=0.35) theta=0: specular/diffuse = {s0[0]/d0[0]:.2f} (>>1)"

    if verbose:
        print("[validate_optics] revised reflection model (Fresnel const / Beckmann G / rho/pi / retro)")
        for name, ok, detail in checks:
            print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"   ({detail})" if detail else ""))
        print(f"  [info] {cross}")

    if make_figure:
        _plot_before_after(opt)

    return checks, all(ok for _, ok, _ in checks)


def _plot_before_after(optics_config):
    """before/after figure: OLD (low-m specular as fake retro) vs NEW (specular+diffuse+retro)."""
    import os
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from config import get_debug_dir

    theta = np.linspace(0, 89, 200)
    cos = np.cos(np.deg2rad(theta))
    od, os_ = _reflectance_legacy(cos, np.full_like(cos, 0.6), np.full_like(cos, 0.35), np.full_like(cos, 0.08))
    nd, ns = _cook_torrance_reflectance(cos, np.full_like(cos, 0.04), np.full_like(cos, 0.35), np.full_like(cos, 0.08))
    nr = _retro_term_curve(cos, optics_config, rho_retro=8.0)

    fig, (axo, axn) = plt.subplots(1, 2, figsize=(13, 5), sharey=True)
    axo.semilogy(theta, os_ + 1e-12, 'r-', label="specular (=fake retro, F0=0.6)")
    axo.semilogy(theta, od + 1e-12, 'b-', label="diffuse (no 1/pi)")
    axo.set(title="BEFORE: low-m specular stands in for retro",
            xlabel="incidence angle (deg)", ylabel="reflectance term (log)")
    axo.grid(True, which="both", ls="--", alpha=0.5); axo.legend(fontsize=8)
    axn.semilogy(theta, ns + 1e-12, 'r-', label="specular (dielectric F0=0.04)")
    axn.semilogy(theta, nd + 1e-12, 'b-', label="diffuse (rho/pi)")
    axn.semilogy(theta, nr + 1e-12, 'k-', lw=2.5, label="retro (rho_retro=8)")
    axn.axvline(optics_config['retro_beta_max_deg'], color='gray', ls=':', label="retro cutoff")
    axn.set(title="AFTER: dielectric specular + dedicated retro channel",
            xlabel="incidence angle (deg)")
    axn.grid(True, which="both", ls="--", alpha=0.5); axn.legend(fontsize=8)
    fig.suptitle("Optics before/after: retro is now a wide-cone channel (~40deg), not a narrow mirror needle")
    fig.tight_layout()
    out = os.path.join(get_debug_dir("optics"), "debug_optics_before_after.png")
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"  saved before/after figure -> {out}")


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
    received, diffuse_recv, specular_recv, retro_recv = compute_received_photons(
        rc, scene, SYSTEM_CONFIG, OPTICS_CONFIG, debug=True, return_components=True)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("optics")
        fig, axes = plt.subplots(1, 4, figsize=(20, 5))
        for ax, data, title in zip(
                axes,
                [diffuse_recv.sum(-1), specular_recv.sum(-1), retro_recv.sum(-1), received.sum(-1)],
                ["diffuse (Lambertian)", "specular (Cook-Torrance)", "retro channel", "total received"]):
            im = ax.imshow(np.log1p(data), cmap="inferno")
            ax.set_title(f"optics: {title} (log scale)")
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_optics_intensity.png")
        plt.tight_layout()
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved intensity maps -> {out}")

        # angle sweep validation (Beckmann lobe vs roughness + retro)
        out2 = os.path.join(debug_dir, "debug_optics_angle_sweep.png")
        _plot_angle_sweep(OPTICS_CONFIG, out2)
        print(f"  saved angle sweep   -> {out2}")
    except Exception as e:
        print(f"  [warn] figures not saved: {e}")

    # ---- assert-based model validation + before/after figure ----
    print()
    _, all_pass = validate_optics(OPTICS_CONFIG, make_figure=True)
    print(f"[validate_optics] all assertions passed: {all_pass}")
