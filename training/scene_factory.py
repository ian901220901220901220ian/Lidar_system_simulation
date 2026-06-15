# -*- coding: utf-8 -*-
"""
scene_factory.py - Structured dataset scene generator (11 scene TYPES T0-T10).

Each type is a big-picture category (like the S1-S6 benchmark); within a type the
tunable details (distance / size / overlap / lateral gap / reflectivity / ambient) are
randomly sampled. Crucially, every type ENFORCES its defining invariant by construction
(e.g. an "overlap" type always overlaps; a "lateral gap" type always leaves a real gap;
an "HR" type always contains an HR glare source) - random sizing can never defeat the
type's purpose.

Geometry note: the analytic raycaster supports only axis-aligned PLANE / BOX / CYLINDER
(no rotation, no disk/ellipse yet). So shapes here are square/rect/box (+ cylinder for
normal poles); roll/tilt and circle/ellipse are a planned geometry extension (see the
structure diagram). HR objects are flat facing boxes (a retroreflective plate returns
glare; a tilted/curved surface would not - see S3 cone -> plate fix).

Returns (scene, factors_dict) so the dataset manifest can record every sampled detail.
"""
import numpy as np

from simulator.scene import Scene, make_box, make_cylinder, make_disk, make_plane
from simulator.scenes import HR_SIGN, MEDIUM, _background, _size_for_px, _fov_half_width_m

# scene-type registry: id -> (folder name, one-line purpose). T0 is kept rare (see weights).
SCENE_TYPES = {
    "T0":  ("T00_flat",            "background only (no object) - negative: do not hallucinate"),
    "T1":  ("T01_single_hr",       "single HR object - basic glare + background recall (S2)"),
    "T2":  ("T02_single_normal",   "single normal object - negative: do not over-clean"),
    "T3":  ("T03_2hr_overlap",     "two HR, front/back overlap - double glare + range res (S6)"),
    "T4":  ("T04_hr_front_normal", "HR front + normal back, overlap - glare HIDES a weak target *"),
    "T5":  ("T05_2normal_overlap", "two normal, overlap - pure range res (no-glare control)"),
    "T6":  ("T06_multi",           "2-4 mixed objects - cluttered scene (S3)"),
    "T7":  ("T07_2hr_lateral",     "two HR stripes at lateral gap d, in-plane roll - lateral res + glare (S5)"),
    "T8":  ("T08_2normal_lateral", "two normal stripes at lateral gap d, in-plane roll - lateral res (control)"),
    "T9":  ("T09_hr_normal_lateral","HR + normal stripes at lateral gap d, in-plane roll - mixed lateral res"),
    "T10": ("T10_open_road",       "no near wall (bg >30m) + objects - generalization *"),
    "T11": ("T11_normal_front_hr_back", "normal front + HR back, overlap - glare BEHIND a weak target (T4 reverse) *"),
}

# sampling pools
_SIZES_PX = {"S": (8, 18), "M": (18, 35), "L": (35, 55)}
_HR = dict(HR_SIGN)        # rho 0.95 retroreflective glare source
_NORMAL = dict(MEDIUM)     # rho 0.40 diffuse


def _fx(config):
    return (config['W'] / 2.0) / np.tan(np.deg2rad(config['fov_x_deg'] / 2.0))


def _proj_px(config, w_m, depth):
    """Projected width (px) of a physical width w_m at a given depth."""
    return w_m * _fx(config) / depth


def _pick_px(rng, tier=None):
    t = tier or rng.choice(list(_SIZES_PX))
    lo, hi = _SIZES_PX[t]
    return float(rng.uniform(lo, hi)), t


def _obj(oid, x, depth, px_w, px_h, hr, name, config, rng, y=0.0, allow_cyl=True, shape=None):
    """Build one object (HR or normal) of a sampled shape at (x, y, depth), sized in px.
    Shapes: box | disk (circle if px_w==px_h, else ellipse) | cyl (normal poles only).
    HR objects face the sensor (box/disk, normal -Z) so their retroreflective glare returns."""
    mat = _HR if hr else _NORMAL
    w = _size_for_px(config, px_w, depth)
    h = _size_for_px(config, px_h, depth)
    if shape is None:
        shape = rng.choice(["box", "disk"] + (["cyl"] if allow_cyl else []))
    if shape == "disk":
        return make_disk(oid, center=[x, y, depth], width_x=w, height_y=h, name=name, **mat)
    if shape == "cyl":
        return make_cylinder(oid, center=[x, y, depth], radius=w / 2, height=max(h, w * 2), name=name, **mat)
    return make_box(oid, center=[x, y, depth], size_xyz=[w, h, 0.4], name=name, **mat)


def _rect_px(rng, base_px):
    """square or rectangle: return (w_px, h_px). 50% square, 50% rect (aspect 1.3-2.2)."""
    if rng.random() < 0.5:
        return base_px, base_px
    a = rng.uniform(1.3, 2.2)
    return (base_px, base_px * a) if rng.random() < 0.5 else (base_px * a, base_px)


def _within_fov_x(rng, config, depth, half_w_m, margin=0.85):
    """Random center x (m) so the object stays inside the FOV at this depth (uses rng for
    reproducibility)."""
    lim = _fov_half_width_m(config, depth) * margin - half_w_m
    return float(rng.uniform(-lim, lim)) if lim > 0 else 0.0


# --------------------------------------------------------------------------- #
# Per-type builders. Each returns (Scene, factors). Invariants enforced by build.
# --------------------------------------------------------------------------- #
def _t0_flat(rng, config):
    return Scene(name="T0_flat", background=_background(config)), {}


def _t_single(rng, config, hr):
    depth = float(rng.uniform(3.5, 20.0))
    base, tier = _pick_px(rng)
    wpx, hpx = _rect_px(rng, base)
    half_w = _size_for_px(config, wpx, depth) / 2
    x = _within_fov_x(rng, config, depth, half_w)
    sc = Scene(name="single", background=_background(config))
    sc.add(_obj(1, x, depth, wpx, hpx, hr, "obj", config, rng, allow_cyl=not hr))
    return sc, {"depth": round(depth, 2), "size_px": round(base, 1), "tier": tier, "hr": hr}


def _overlap_pair(rng, config, front_hr, back_hr):
    """Two objects, front depth < back depth, that PARTIALLY overlap in image space (like
    S3 - not always a centred big-contains-small). The front is offset from the back's
    image column so a sampled fraction (overlap_frac in [0.35,1.0]) of the front overlaps
    the back; overlap is ALWAYS > 0 (a range double-echo region is guaranteed) but usually
    partial. Offset is along one random axis so the overlap fraction is exact."""
    d_back = float(rng.uniform(8.0, 20.0))
    d_front = float(rng.uniform(3.5, d_back - 1.5))
    back_px = float(rng.uniform(34, 52))
    front_proj = float(rng.uniform(0.4, 0.75)) * back_px      # front projects smaller than back
    half_w = _size_for_px(config, back_px, d_back) / 2
    x_back = _within_fov_x(rng, config, d_back, half_w)
    bwp, bhp = _rect_px(rng, back_px)
    fwp = fhp = front_proj                                    # front square
    # partial-overlap offset (image px) along a random axis: overlap_frac of the front
    # overlaps the back; the other axis stays fully inside.
    overlap_frac = float(rng.uniform(0.35, 1.0))
    axis = int(rng.choice([0, 1]))
    back_ext = bwp if axis == 0 else bhp
    delta_px = max(0.0, (back_ext - fwp) / 2.0 + (1.0 - overlap_frac) * fwp)
    off_m = float(rng.choice([-1, 1])) * delta_px * d_front / _fx(config)
    x_front = x_back * d_front / d_back + (off_m if axis == 0 else 0.0)
    y_front = off_m if axis == 1 else 0.0
    sc = Scene(name="overlap", background=_background(config))
    sc.add(_obj(1, x_front, d_front, fwp, fhp, front_hr, "front", config, rng,
                y=y_front, allow_cyl=False))
    sc.add(_obj(2, x_back, d_back, bwp, bhp, back_hr, "back", config, rng, allow_cyl=False))
    return sc, {"d_front": round(d_front, 2), "d_back": round(d_back, 2),
                "front_px": round(front_proj, 1), "back_px": round(back_px, 1),
                "overlap_frac": round(overlap_frac, 2), "offset_axis": "xy"[axis],
                "front_hr": front_hr, "back_hr": back_hr}


_LATERAL_ROLL_DEG = [0.0, 30.0, 45.0, 60.0, 90.0]   # in-plane rotations sampled for T7/T8/T9


def _lateral_pair(rng, config, hr_a, hr_b):
    """Two thin STRIPES at the SAME depth (S5-style), edge-to-edge lateral gap g (cm) from the
    resolution ladder (incl. sub-pixel = the resolution limit). Stripes are narrow (3-8 px) and
    long (30-70 px). The WHOLE two-stripe pattern is rolled in-plane by a sampled angle (0/30/45/
    60/90 deg): the gap rotates with it, so the gap projects differently onto the horizontal scan
    axis -> angle-dependent lateral resolution (blooming is x-only). Built from PLANEs so roll
    applies. Invariant: two stripes + an intended background gap between them."""
    depth = float(rng.uniform(3.5, 15.0))
    w_px = float(rng.uniform(3, 8))                           # thin stripe width
    h_px = float(rng.uniform(30, 70))                         # long stripe
    w_m = _size_for_px(config, w_px, depth)
    h_m = _size_for_px(config, h_px, depth)
    g_cm = float(rng.choice([50, 30, 20, 15, 10, 8, 6, 4, 2, 1]))
    g_m = g_cm / 100.0
    cx = w_m / 2 + g_m / 2                                    # |center| so edge-to-edge gap = g
    lim = _fov_half_width_m(config, depth) * 0.9
    if cx + w_m / 2 > lim:
        cx = max(w_m / 2 + g_m / 2, lim - w_m / 2)
    roll = float(rng.choice(_LATERAL_ROLL_DEG))              # in-plane rotation of the whole pattern
    r = np.deg2rad(roll); cs, sn = np.cos(r), np.sin(r)
    mat_a = dict(_HR if hr_a else _NORMAL)
    mat_b = dict(_HR if hr_b else _NORMAL)
    sc = Scene(name="lateral", background=_background(config))
    # rotate each stripe CENTER about the optical axis AND roll the stripe itself (rigid pattern)
    sc.add(make_plane(1, center=[-cx * cs, -cx * sn, depth], width_x=w_m, height_y=h_m,
                      name="left", roll_deg=roll, **mat_a))
    sc.add(make_plane(2, center=[+cx * cs, +cx * sn, depth], width_x=w_m, height_y=h_m,
                      name="right", roll_deg=roll, **mat_b))
    return sc, {"depth": round(depth, 2), "stripe_w_px": round(w_px, 1), "stripe_h_px": round(h_px, 1),
                "gap_cm": g_cm, "gap_px": round(_proj_px(config, g_m, depth), 1), "roll_deg": roll,
                "hr_left": hr_a, "hr_right": hr_b}


def _t6_multi(rng, config):
    """2-4 objects at distinct x/depth (mostly non-overlapping), mixed HR/normal,
    at least one HR. Cluttered scene (S3-like)."""
    n = int(rng.randint(2, 5))
    sc = Scene(name="multi", background=_background(config))
    factors = {"n_objects": n, "objs": []}
    n_hr = 0
    for i in range(n):
        hr = (rng.random() < 0.5) or (i == n - 1 and n_hr == 0)   # ensure >=1 HR
        depth = float(rng.uniform(4.0, 20.0))
        base, tier = _pick_px(rng)
        wpx, hpx = _rect_px(rng, base)
        half_w = _size_for_px(config, wpx, depth) / 2
        x = _within_fov_x(rng, config, depth, half_w)
        sc.add(_obj(i + 1, x, depth, wpx, hpx, hr, f"o{i}", config, rng, allow_cyl=not hr))
        n_hr += int(hr)
        factors["objs"].append({"hr": hr, "depth": round(depth, 2), "px": round(base, 1)})
    factors["n_hr"] = n_hr
    return sc, factors


def _t10_open(rng, config):
    """Open road: NO near wall (background pushed beyond max range -> no return), plus
    1-3 objects (>=1 HR). Tests that recovery does not assume a background exists."""
    cfg = dict(config); cfg_bg = dict(config); cfg_bg['background_z_m'] = 35.0   # beyond 30m max range
    sc = Scene(name="open_road", background=_background(cfg_bg))
    n = int(rng.randint(1, 4))
    n_hr = 0
    for i in range(n):
        hr = (rng.random() < 0.6) or (i == n - 1 and n_hr == 0)
        depth = float(rng.uniform(4.0, 20.0))
        base, tier = _pick_px(rng)
        wpx, hpx = _rect_px(rng, base)
        half_w = _size_for_px(config, wpx, depth) / 2
        x = _within_fov_x(rng, config, depth, half_w)
        sc.add(_obj(i + 1, x, depth, wpx, hpx, hr, f"o{i}", config, rng, allow_cyl=not hr))
        n_hr += int(hr)
    return sc, {"open_road": True, "n_objects": n, "n_hr": n_hr}


_BUILDERS = {
    "T0":  lambda r, c: _t0_flat(r, c),
    "T1":  lambda r, c: _t_single(r, c, hr=True),
    "T2":  lambda r, c: _t_single(r, c, hr=False),
    "T3":  lambda r, c: _overlap_pair(r, c, front_hr=True, back_hr=True),
    "T4":  lambda r, c: _overlap_pair(r, c, front_hr=True, back_hr=False),
    "T5":  lambda r, c: _overlap_pair(r, c, front_hr=False, back_hr=False),
    "T6":  lambda r, c: _t6_multi(r, c),
    "T7":  lambda r, c: _lateral_pair(r, c, hr_a=True, hr_b=True),
    "T8":  lambda r, c: _lateral_pair(r, c, hr_a=False, hr_b=False),
    "T9":  lambda r, c: _lateral_pair(r, c, hr_a=True, hr_b=False),
    "T10": lambda r, c: _t10_open(r, c),
    "T11": lambda r, c: _overlap_pair(r, c, front_hr=False, back_hr=True),
}


def build_scene(scene_type, rng, config):
    """Build one scene of the given type. Returns (Scene, factors_dict)."""
    if scene_type not in _BUILDERS:
        raise ValueError(f"unknown scene_type {scene_type!r} (have {list(_BUILDERS)})")
    scene, factors = _BUILDERS[scene_type](rng, config)
    factors = {"type": scene_type, "folder": SCENE_TYPES[scene_type][0], **factors}
    return scene, factors
