# -*- coding: utf-8 -*-
"""
scenes.py - 6 predefined test scenes (CLAUDE.md 7).

Organization:
  - static builders: s1 / s2 / s3, take config and return a Scene
  - sweep generators: s4 (ambient, config sweep) / s5 (lateral res) / s6 (range res)
  - unified iterator iter_benchmark_scenes(config): expands all cases, yields
    (case_name, scene, config_override) for batch runs in evaluation/runner.py

Coordinates: see scene.py (sensor origin, +Z optical axis, +X right, +Y up).
FOV is narrow (~10 deg total) so background depth is nearly constant.

Material presets (is_hr when albedo>0.7 OR rho_retro>0):
  HR_SIGN / HR_CONE / RETRO : dielectric specular (F0~0.04) + retro channel (rho_retro>0) -> glare
  MEDIUM   rho=0.40 (diffuse objects like a person pole)
  WALL     rho=0.50 (background, pure diffuse)

Main detection objects are sized by target pixel width (U-net training wants
~20-40px); fine resolution features (S5 stripes) keep physical sizes.
"""

import numpy as np

from .scene import Scene, Background, ObjectType, make_box, make_cylinder, make_plane

# --- material presets (expanded as make_* kwargs) ---
# Retro signs/plates are now modeled with a DIELECTRIC specular (F0~0.04, a faint sheen) PLUS a
# dedicated retro channel (rho_retro). rho_retro starts ~= each material's OLD specular peak term
# at theta=0 ( D0*F0/4 = F0/(4*pi*m^2) ), so glare strength is continuous across the rewrite while
# reflecting sheeting-grade differences; to be re-calibrated so the sign saturates the SPAD at the
# reference distance. is_hr stays True via rho_retro>0 even though albedo (spec+diff) is now <0.7.
# roughness 0.08/0.10 -> 0.30 on 2026-08-09, following the bench calibration (tools/real_bench.py,
# docs/CALIBRATION_LOG.md). At the old value the Cook-Torrance specular spike at normal incidence
# supplied ~34% of the return, so an HR target was bright largely for the WRONG reason: with
# rho_retro zeroed it still came back 21x the matte-black target. Retro sheeting carries a matte
# overlay film, not a mirror finish. At m = 0.30 the specular share falls to 3.5% and the retro
# channel supplies 86%, which is what a retroreflector is supposed to do. Downstream this is
# almost invisible -- the optics dim by x0.69 but the SPAD peak count only by x0.98, because a
# near HR target is already deep in pile-up saturation and the nonlinearity absorbs it (the same
# effect as tools/compare_normal_vs_hr.py). Halo extent 20.0 -> 19.0 px/side.
HR_SIGN = dict(rho_specular=0.04, rho_diffuse=0.35, roughness=0.30, rho_retro=8.0)    # was rho 0.95 (peak ~7.5)
HR_CONE = dict(rho_specular=0.04, rho_diffuse=0.35, roughness=0.30, rho_retro=4.5)    # was rho 0.90 (peak ~4.4)
MEDIUM = dict(rho_specular=0.05, rho_diffuse=0.35, roughness=0.40)    # rho 0.40 (non-retro)
WALL = dict(rho_specular=0.0, rho_diffuse=0.50, roughness=0.50)       # rho 0.50 (pure diffuse wall)

# automotive-flavored library materials (the glare sources are the retroreflective ones)
RETRO = dict(rho_specular=0.04, rho_diffuse=0.25, roughness=0.30, rho_retro=22.0)     # highest-grade sheeting (was rho 0.95, peak ~22). roughness 0.05 -> 0.30 with the other retro materials, same reason; rho_retro stays at 22 so this remains the brightest sheeting grade (the bench's HR sample fitted to 7.18, close to HR_SIGN's 8.0)
PERSON = dict(rho_specular=0.05, rho_diffuse=0.30, roughness=0.50)    # rho 0.35 clothing (diffuse, non-retro)
POLE = dict(rho_specular=0.10, rho_diffuse=0.20, roughness=0.30)      # rho 0.30 metal pole/post (non-retro)

# --- sweep ranges (CLAUDE.md 7) ---
S4_AMBIENT_KCPS = [100.0, 300.0, 1000.0, 3000.0, 10000.0, 30000.0, 100000.0]
S5_RANGES_M = [3.0, 5.0, 7.5, 10.0, 15.0]
S5_GAPS_CM = [50, 30, 20, 15, 10, 8, 6, 4, 2, 1]
S6_DELTA_R_M = [5.0, 3.0, 2.0, 1.5, 1.0, 0.5, 0.3, 0.1]
S6_FOREGROUND_M = 5.0


def _size_for_px(config, px_width, distance_m):
    """Return the physical lateral size (m) that projects to ~px_width pixels at distance_m."""
    fx = (config['W'] / 2.0) / np.tan(np.deg2rad(config['fov_x_deg'] / 2.0))
    return px_width * distance_m / fx


def _fov_half_width_m(config, distance_m):
    """FOV half-width (m) at a given distance, for placing objects within frame."""
    return distance_m * np.tan(np.deg2rad(config['fov_x_deg'] / 2.0))


def _grid_break_offset_m(config, distance_m):
    """~0.5px lateral offset so a centered object's edges straddle pixel boundaries
    (-> mixed pixels). Perfect grid alignment (x=0, even W) puts edges exactly on
    boundaries and yields 0 mixed pixels, which is an artifact; a sub-pixel offset is
    both more realistic and needed for the mixed-pixel metric."""
    fx = (config['W'] / 2.0) / np.tan(np.deg2rad(config['fov_x_deg'] / 2.0))
    return 0.5 * distance_m / fx


def _background(config):
    """Build the default background wall from config."""
    return Background(z_m=config['background_z_m'],
                      rho_specular=WALL['rho_specular'],
                      rho_diffuse=WALL['rho_diffuse'],
                      roughness=WALL['roughness'])


# =============================================================================
# Static scenes
# =============================================================================
def s1_flat_background(config) -> Scene:
    """S1: background wall only, no HR object (sanity check)."""
    return Scene(name="s1_flat_background", background=_background(config))


def s2_single_hr(config) -> Scene:
    """S2: background wall + an HR box at 5m (baseline glare scene)."""
    sc = Scene(name="s2_single_hr", background=_background(config))
    w = _size_for_px(config, 30, 5.0)    # ~30px wide at 5m
    ox = _grid_break_offset_m(config, 5.0)   # avoid perfect grid alignment -> get mixed-pixel edges
    sc.add(make_box(1, center=[ox, 0.0, 5.0], size_xyz=[w, w, 0.5],
                    name="HR_cube", **HR_SIGN))
    return sc


def s3_multi_object(config) -> Scene:
    """
    S3: background wall + three objects (multi-target, different distances/reflectances).
      id1: 5m  HR traffic sign (plane)
      id2: 8m  medium-reflectance person pole (cylinder, non-retro)
      id3: 12m HR retroreflective bollard (CYLINDER)
    Placed at different x to avoid occlusion; all within their FOV half-width.

    NOTE: id3 is now a CYLINDER (an HR retroreflective bollard). With the dedicated retro
    channel, a retroreflector returns light over a ~40deg entrance cone, so the cylinder's
    central band (|x| < sin(beta_max)*r, ~64% of its projected width) still glares strongly -
    a curved HR target (bollard / cone / pole), complementing the flat HR plates of id1/S2.
    """
    sc = Scene(name="s3_multi_object", background=_background(config))
    # HR sign at 5m, ~30px; placed left (within 5m FOV half-width)
    w1 = _size_for_px(config, 30, 5.0)
    sc.add(make_plane(1, center=[-0.4 * _fov_half_width_m(config, 5.0), 0.0, 5.0],
                      width_x=w1, height_y=w1, name="HR_sign", **HR_SIGN))
    # person pole at 8m, ~28px wide, height 2x width (tall); centered
    w2 = _size_for_px(config, 28, 8.0)
    sc.add(make_cylinder(2, center=[0.0, 0.0, 8.0], radius=w2 / 2, height=w2 * 2,
                         name="person_pole", **MEDIUM))
    # HR retroreflective bollard (cylinder) at 12m, ~26px; placed right. The retro channel
    # makes its central band glare even though the surface is curved.
    w3 = _size_for_px(config, 26, 12.0)
    sc.add(make_cylinder(3, center=[0.45 * _fov_half_width_m(config, 12.0), 0.0, 12.0],
                         radius=w3 / 2, height=w3 * 2, name="HR_bollard", **HR_CONE))
    return sc


# =============================================================================
# Sweep scenes
# =============================================================================
def s5_lateral_resolution(config, range_m, gap_cm, roll_deg=0.0) -> Scene:
    """
    S5: two HR stripes (5cm wide) at distance range_m, edge-to-edge gap of gap_cm. The gap
    reveals the background wall -> can the algorithm report the background distance in the gap
    (resolvable)? Meaningful only if range_m < background_z.

    roll_deg rotates the WHOLE two-stripe pattern in-plane (both the stripe centers and their
    orientation rotate rigidly about the optical axis). At 0deg the gap is horizontal (along the
    scan axis x); at 90deg it is vertical. Because blooming is x-only (the scan axis), lateral
    resolution becomes ANGLE-DEPENDENT (the gap projects differently onto the scan axis, and the
    blooming halo cuts across the gap at an angle) - the point of the S5 rotation study.
    """
    sc = Scene(name=f"s5_R{range_m}_d{gap_cm}cm_r{int(roll_deg)}", background=_background(config))
    # Stripe width is fixed in PIXELS, not metres, because this scene measures RESOLUTION:
    # the variable under study is the gap, so the targets must subtend the same angle at every
    # range or the experiment confounds "can it resolve the gap" with "is the target still
    # visible". The old fixed 5 cm shrank to ~2 px by 15 m, which is what made the far end of
    # the sweep noisy.
    # 15 px sits just above 2*psf_sigma_x = 13.9 px, the width below which the PSF floods an
    # object with background light from both edges and any "is there a background echo here"
    # test erases it (docs/CH6_results_outline.md 6.2.4). At 5 cm / ~7 px the stripes were
    # BELOW that line, so OURS kept only 11-44% of them and B3 0-2%, and the resolution verdict
    # was being satisfied by erasure rather than by resolving anything. At 15 px OURS keeps
    # 100% and B3 89-100%, so the gap measurement is about the gap again.
    stripe_w = _size_for_px(config, 15, range_m)
    half = gap_cm / 100.0 / 2.0 + stripe_w / 2.0     # stripe center to optical axis (along the gap axis)
    r = np.deg2rad(roll_deg)
    c, s = np.cos(r), np.sin(r)
    for i, base_x in enumerate([-half, +half]):
        cx, cy = base_x * c, base_x * s              # rotate the stripe center about the optical axis
        sc.add(make_plane(i + 1, center=[cx, cy, range_m],
                          width_x=stripe_w, height_y=1.0,   # 1m tall (fills vertical frame at near range)
                          name=f"stripe{i+1}", roll_deg=roll_deg, **HR_SIGN))
    return sc


def s6_range_resolution(config, delta_r_m, foreground_m=S6_FOREGROUND_M) -> Scene:
    """
    S6: two HR boxes at the same lateral position, depth gap delta_r_m.
    The smaller front box partially occludes; its edge pixels see foreground + background
    -> depth double-echo. Tests whether OURS can capture both in peak_1 + peak_2.
    """
    sc = Scene(name=f"s6_dR{delta_r_m}", background=_background(config))
    back_z = foreground_m + delta_r_m
    ox = _grid_break_offset_m(config, foreground_m)   # same x for both -> co-axial, but off grid
    # front box ~24px (partial occlusion); depth gap dR not scaled
    wf = _size_for_px(config, 24, foreground_m)
    sc.add(make_box(1, center=[ox, 0.0, foreground_m], size_xyz=[wf, wf, 0.1],
                    name="front_box", **HR_SIGN))
    # back box ~36px (wider projection, edges exposed -> depth mixed pixels)
    wb = _size_for_px(config, 36, back_z)
    sc.add(make_box(2, center=[ox, 0.0, back_z], size_xyz=[wb, wb, 0.1],
                    name="back_box", **HR_SIGN))
    return sc


# =============================================================================
# Unified iterator: expand all benchmark cases
# =============================================================================
STATIC_SCENE_BUILDERS = {
    "s1_flat_background": s1_flat_background,
    "s2_single_hr": s2_single_hr,
    "s3_multi_object": s3_multi_object,
}


def iter_benchmark_scenes(config):
    """
    Expand all test cases, yielding (case_name, Scene, config_override).
    config_override is a dict applied to config before running (currently only S4,
    overriding ambient_kcps).
    """
    for name, builder in STATIC_SCENE_BUILDERS.items():
        yield name, builder(config), {}

    # S4: ambient sweep (reuses S2 geometry, only ambient changes)
    s2 = s2_single_hr(config)
    for amb in S4_AMBIENT_KCPS:
        yield f"s4_ambient_{int(amb)}kcps", s2, {"ambient_kcps": amb}

    # S5: lateral resolution sweep
    for R in S5_RANGES_M:
        for d in S5_GAPS_CM:
            yield f"s5_R{R}_d{d}cm", s5_lateral_resolution(config, R, d), {}

    # S6: range resolution sweep
    for dR in S6_DELTA_R_M:
        yield f"s6_dR{dR}", s6_range_resolution(config, dR), {}


# =============================================================================
# Randomized realistic scenes (for the dataset; automotive-flavored)
# =============================================================================
# Object library: traffic signs and reflector panels (retroreflective HR -> glare
# sources), people (diffuse), poles. No mandatory background wall (open-road allowed).
# Cars/roads are intentionally omitted (too complex for plane/box/cylinder primitives).
OBJECT_LIBRARY = ["traffic_sign", "hr_reflector", "person", "pole"]


def _place_x(rng, config, distance_m, obj_half_w):
    """Random lateral x within the FOV half-width at this distance (object stays in frame)."""
    lim = max(_fov_half_width_m(config, distance_m) - obj_half_w, 0.0)
    return float(rng.uniform(-lim, lim))


def _add_random_object(sc, rng, config, obj_id):
    """Sample one object from the library and add it to the scene."""
    typ = rng.choice(OBJECT_LIBRARY)
    if typ == "traffic_sign":
        d = float(rng.uniform(8.0, 24.0)); w = float(rng.uniform(0.4, 0.8))
        x = _place_x(rng, config, d, w / 2); y = float(rng.uniform(-0.3, 0.6))
        sc.add(make_plane(obj_id, [x, y, d], w, w, name=f"sign{obj_id}", **RETRO))
    elif typ == "hr_reflector":
        d = float(rng.uniform(5.0, 22.0)); w = float(rng.uniform(0.15, 0.35))
        x = _place_x(rng, config, d, w / 2); y = float(rng.uniform(-0.5, 0.2))
        sc.add(make_box(obj_id, [x, y, d], [w, w * 1.5, 0.1], name=f"reflector{obj_id}", **RETRO))
    elif typ == "person":
        d = float(rng.uniform(10.0, 25.0)); r = float(rng.uniform(0.2, 0.3)); h = float(rng.uniform(1.5, 1.9))
        x = _place_x(rng, config, d, r)
        sc.add(make_cylinder(obj_id, [x, 0.0, d], r, h, name=f"person{obj_id}", **PERSON))
    else:  # pole
        d = float(rng.uniform(8.0, 25.0))
        x = _place_x(rng, config, d, 0.05)
        sc.add(make_cylinder(obj_id, [x, 0.0, d], 0.05, 2.0, name=f"pole{obj_id}", **POLE))


def random_scene(rng, config, name="rand", max_objects=4):
    """
    Build a random automotive-flavored scene (signs / reflectors / people / poles).
    Background is usually a far wall (24-30m); ~30% of scenes are "open road" (wall
    pushed beyond max_range so those pixels see only ambient = sky/open).
    """
    if rng.random() < 0.7:
        bz = float(rng.uniform(24.0, 30.0))
    else:
        bz = 45.0   # open road / sky: beyond max_range -> no background echo
    sc = Scene(name=name, background=Background(z_m=bz, **WALL))
    n = int(rng.randint(1, max_objects + 1))
    for k in range(n):
        _add_random_object(sc, rng, config, k + 1)
    return sc


def draw_topdown_schematic(ax, scene: Scene, config):
    """
    Draw a top-down schematic of the scene (X-Z plane, bird's-eye) on ax.
    Sensor at origin looking +Z; draws the FOV cone, background wall, and objects
    (HR red / non-HR blue). Used for the professor-discussion scene figure.
    """
    import numpy as np
    from matplotlib.patches import Rectangle, Circle

    half = np.deg2rad(config['fov_x_deg'] / 2.0)
    bz = scene.background.z_m
    zmax = bz + 1.0

    # FOV cone (dashed) + sensor
    ax.plot([0, zmax * np.tan(half)], [0, zmax], 'k--', lw=0.8, alpha=0.5)
    ax.plot([0, -zmax * np.tan(half)], [0, zmax], 'k--', lw=0.8, alpha=0.5)
    ax.plot(0, 0, 'k^', markersize=11)
    ax.annotate("LiDAR", (0, 0), textcoords="offset points", xytext=(6, -10), fontsize=8)

    # background wall
    wh = bz * np.tan(half)
    ax.plot([-wh, wh], [bz, bz], color='gray', lw=4, alpha=0.7)
    ax.annotate(f"wall {bz:.0f}m", (wh, bz), textcoords="offset points", xytext=(-30, 4), fontsize=7, color='gray')

    for o in scene.objects:
        x, _y, z = o.position
        color = 'crimson' if o.is_hr else 'tab:blue'
        if o.obj_type == ObjectType.BOX:
            w, d = o.size[0], o.size[2]
            ax.add_patch(Rectangle((x - w / 2, z - d / 2), w, max(d, 0.08), color=color, alpha=0.85))
        elif o.obj_type == ObjectType.CYLINDER:
            ax.add_patch(Circle((x, z), o.size[0], color=color, alpha=0.85))
        elif o.obj_type == ObjectType.PLANE:
            w = o.size[0]
            ax.plot([x - w / 2, x + w / 2], [z, z], color=color, lw=5, solid_capstyle='butt')
        ax.annotate(f"{o.name}\n{z:.1f}m rho={o.rho_total:.2f}", (x, z),
                    textcoords="offset points", xytext=(4, 6), fontsize=6.5)

    ax.set_xlim(-wh * 1.05, wh * 1.05)
    ax.set_ylim(0, zmax)
    ax.set_xlabel("X lateral (m)")
    ax.set_ylabel("Z range (m)")
    ax.set_title(scene.name, fontsize=9)
    ax.grid(True, ls=':', alpha=0.4)


if __name__ == "__main__":
    # ---- Debug checkpoint: render GT depth montage of representative scenes ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, get_debug_dir
    from simulator.geometry import raycast_scene

    cases = [
        ("S1 flat", s1_flat_background(SYSTEM_CONFIG)),
        ("S2 single HR", s2_single_hr(SYSTEM_CONFIG)),
        ("S3 multi-object", s3_multi_object(SYSTEM_CONFIG)),
        ("S5 R=5 d=10cm", s5_lateral_resolution(SYSTEM_CONFIG, 5.0, 10)),
        ("S5 R=5 d=2cm", s5_lateral_resolution(SYSTEM_CONFIG, 5.0, 2)),
        ("S6 dR=1.0m", s6_range_resolution(SYSTEM_CONFIG, 1.0)),
    ]

    print("[scenes.py checkpoint]")
    total = sum(1 for _ in iter_benchmark_scenes(SYSTEM_CONFIG))
    print(f"  total benchmark cases (iter_benchmark_scenes): {total}")
    for label, sc in cases:
        print(f"  - {label}: {len(sc.objects)} object(s)")

    try:
        import numpy as np
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("scenes")
        fig, axes = plt.subplots(2, 3, figsize=(16, 9))
        for ax, (label, sc) in zip(axes.ravel(), cases):
            rc = raycast_scene(sc, SYSTEM_CONFIG)
            depth = rc.nearest_depth_map()
            depth = np.where(np.isfinite(depth), depth, np.nan)
            im = ax.imshow(depth, cmap="viridis")
            ax.set_title(label)
            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_scenes_gt_depth.png")
        plt.tight_layout()
        plt.savefig(out, dpi=110, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved scene montage -> {out}")

        # top-down schematic (X-Z plane) - scene figure for professor discussion
        from config import get_figures_dir
        schem_cases = [
            s2_single_hr(SYSTEM_CONFIG),
            s3_multi_object(SYSTEM_CONFIG),
            s5_lateral_resolution(SYSTEM_CONFIG, 5.0, 10),
            s6_range_resolution(SYSTEM_CONFIG, 1.0),
        ]
        fig2, axes2 = plt.subplots(2, 2, figsize=(13, 11))
        for ax, sc in zip(axes2.ravel(), schem_cases):
            draw_topdown_schematic(ax, sc, SYSTEM_CONFIG)
        fig2.suptitle("Scene top-down schematic (X-Z plane)  |  red = HR (rho>0.7), blue = non-HR",
                      fontsize=11)
        out2 = os.path.join(get_figures_dir(), "scenes_topdown_schematic.png")
        plt.tight_layout()
        plt.savefig(out2, dpi=120, bbox_inches="tight")
        plt.close(fig2)
        print(f"  saved topdown schematic -> {out2}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
