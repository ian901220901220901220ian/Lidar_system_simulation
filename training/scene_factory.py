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

from simulator.scene import Scene, make_box, make_cylinder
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
    "T7":  ("T07_2hr_lateral",     "two HR at lateral gap d - lateral res + glare (S5)"),
    "T8":  ("T08_2normal_lateral", "two normal at lateral gap d - lateral res (no-glare control)"),
    "T9":  ("T09_hr_normal_lateral","HR + normal at lateral gap d - mixed lateral res"),
    "T10": ("T10_open_road",       "no near wall (bg >30m) + objects - generalization *"),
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


def _hr_box(oid, x, depth, px_w, px_h, config, name):
    w = _size_for_px(config, px_w, depth)
    h = _size_for_px(config, px_h, depth)
    return make_box(oid, center=[x, 0.0, depth], size_xyz=[w, h, 0.4], name=name, **_HR)


def _normal_obj(oid, x, depth, px_w, px_h, config, name, rng, allow_cyl=True):
    w = _size_for_px(config, px_w, depth)
    h = _size_for_px(config, px_h, depth)
    if allow_cyl and rng.random() < 0.5:
        return make_cylinder(oid, center=[x, 0.0, depth], radius=w / 2, height=h, name=name, **_NORMAL)
    return make_box(oid, center=[x, 0.0, depth], size_xyz=[w, h, 0.4], name=name, **_NORMAL)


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
    if hr:
        sc.add(_hr_box(1, x, depth, wpx, hpx, config, "HR"))
    else:
        sc.add(_normal_obj(1, x, depth, wpx, hpx, config, "normal", rng))
    return sc, {"depth": round(depth, 2), "size_px": round(base, 1), "tier": tier, "hr": hr}


def _overlap_pair(rng, config, front_hr, back_hr):
    """Two objects at the SAME x, front depth < back depth, with the FRONT projecting
    SMALLER (0.4-0.75x the back) so it occludes the centre and the back stays partly
    visible as a ring -> guaranteed occlusion + a range double-echo. Invariant enforced."""
    d_back = float(rng.uniform(8.0, 20.0))
    d_front = float(rng.uniform(3.5, d_back - 1.5))
    back_px = float(rng.uniform(34, 52))                       # back projects large
    frac = float(rng.uniform(0.4, 0.75))                      # front projects SMALLER than back
    front_proj = frac * back_px                               # projected px of front (occludes centre, back = ring)
    # _size_for_px(px, depth) returns the physical size projecting to `px` at `depth`, so each
    # object is sized at its OWN depth -> front_proj px at d_front, back_px px at d_back.
    half_w = _size_for_px(config, back_px, d_back) / 2
    x_back = _within_fov_x(rng, config, d_back, half_w)
    x_front = x_back * d_front / d_back                       # SAME image column -> true nested overlap
    bwp, bhp = _rect_px(rng, back_px)
    fwp, fhp = front_proj, front_proj                        # front square < back's min dim -> nested
    sc = Scene(name="overlap", background=_background(config))
    front = _hr_box(1, x_front, d_front, fwp, fhp, config, "front") if front_hr \
        else _normal_obj(1, x_front, d_front, fwp, fhp, config, "front", rng, allow_cyl=False)
    back = _hr_box(2, x_back, d_back, bwp, bhp, config, "back") if back_hr \
        else _normal_obj(2, x_back, d_back, bwp, bhp, config, "back", rng, allow_cyl=False)
    sc.add(front); sc.add(back)
    return sc, {"d_front": round(d_front, 2), "d_back": round(d_back, 2),
                "front_px": round(front_proj, 1), "back_px": round(back_px, 1),
                "overlap_frac": round(frac, 2), "front_hr": front_hr, "back_hr": back_hr}


def _lateral_pair(rng, config, hr_a, hr_b):
    """Two objects at the SAME depth, edge-to-edge lateral gap g (cm). g sampled from the
    resolution ladder incl. some unresolvable - but always >=1 px of intended gap. Centres
    placed symmetrically so a background strip is intended between them. Invariant enforced."""
    depth = float(rng.uniform(3.5, 15.0))
    base, tier = _pick_px(rng, tier=rng.choice(["S", "M"]))   # not too big, so they fit + leave a gap
    wpx = base
    w_m = _size_for_px(config, wpx, depth)
    g_cm = float(rng.choice([50, 30, 20, 15, 10, 8, 6, 4, 2, 1]))
    g_m = g_cm / 100.0
    cx = w_m / 2 + g_m / 2                                    # |center| so edge-to-edge gap = g
    # keep both inside FOV; shrink if needed
    lim = _fov_half_width_m(config, depth) * 0.9
    if cx + w_m / 2 > lim:
        cx = max(w_m / 2 + g_m / 2, lim - w_m / 2)
    sc = Scene(name="lateral", background=_background(config))
    a = _hr_box(1, -cx, depth, wpx, wpx, config, "left") if hr_a \
        else _normal_obj(1, -cx, depth, wpx, wpx, config, "left", rng, allow_cyl=False)
    b = _hr_box(2, +cx, depth, wpx, wpx, config, "right") if hr_b \
        else _normal_obj(2, +cx, depth, wpx, wpx, config, "right", rng, allow_cyl=False)
    sc.add(a); sc.add(b)
    px_gap = _proj_px(config, g_m, depth)
    return sc, {"depth": round(depth, 2), "size_px": round(base, 1), "gap_cm": g_cm,
                "gap_px": round(px_gap, 1), "hr_left": hr_a, "hr_right": hr_b}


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
        if hr:
            sc.add(_hr_box(i + 1, x, depth, wpx, hpx, config, f"hr{i}")); n_hr += 1
        else:
            sc.add(_normal_obj(i + 1, x, depth, wpx, hpx, config, f"n{i}", rng))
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
        if hr:
            sc.add(_hr_box(i + 1, x, depth, wpx, hpx, config, f"hr{i}")); n_hr += 1
        else:
            sc.add(_normal_obj(i + 1, x, depth, wpx, hpx, config, f"n{i}", rng))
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
}


def build_scene(scene_type, rng, config):
    """Build one scene of the given type. Returns (Scene, factors_dict)."""
    if scene_type not in _BUILDERS:
        raise ValueError(f"unknown scene_type {scene_type!r} (have {list(_BUILDERS)})")
    scene, factors = _BUILDERS[scene_type](rng, config)
    factors = {"type": scene_type, "folder": SCENE_TYPES[scene_type][0], **factors}
    return scene, factors
