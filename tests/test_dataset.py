# -*- coding: utf-8 -*-
"""test_dataset.py - structured dataset (11 types) + scene-factory invariants + DISK primitive."""
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.scene import Scene, Background, make_disk, make_box
from simulator.geometry import raycast_scene
from algorithms.base import extract_top_k_echoes
from training.scene_factory import build_scene, SCENE_TYPES
from training.dataset import generate_dataset, iter_split, _GT_SAVE_FIELDS


def test_all_types_build_with_enforced_invariants():
    for t in SCENE_TYPES:
        sc, _ = build_scene(t, np.random.RandomState(7), SYSTEM_CONFIG)
        nhr = sum(o.is_hr for o in sc.objects)
        if t == "T0":
            assert len(sc.objects) == 0
        elif t in ("T1", "T2"):
            assert len(sc.objects) == 1
        elif t in ("T3", "T4", "T5", "T7", "T8", "T9"):
            assert len(sc.objects) == 2
        # HR-type invariant: an HR glare source is present; no-glare controls have none
        if t in ("T1", "T3", "T4", "T7", "T9"):
            assert nhr >= 1
        if t in ("T2", "T5", "T8"):
            assert nhr == 0


def test_overlap_type_makes_a_range_double_echo():
    # T3 front/back overlap -> at least one pixel must see TWO echoes at the two object
    # depths (the range double-echo the type exists to create).
    sc, f = build_scene("T3", np.random.RandomState(2), SYSTEM_CONFIG)
    from simulator.histogram import Simulator
    res = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG).run(sc, with_ground_truth=True)
    noise = SYSTEM_CONFIG['ambient_kcps'] * 1e3 * SYSTEM_CONFIG['bin_width_ns'] * 1e-9 * SYSTEM_CONFIG['laser_pulses']
    _, inten, valid = extract_top_k_echoes(res.histogram.astype(float), 5, noise * 5, 4)
    n_echo = valid.sum(axis=-1)
    assert (n_echo >= 2).any(), "T3 overlap should produce >=2 echoes on some pixel"


def test_lateral_type_two_stripes_same_depth_separated():
    sc, f = build_scene("T7", np.random.RandomState(4), SYSTEM_CONFIG)
    assert len(sc.objects) == 2
    z = [o.position[2] for o in sc.objects]
    assert abs(z[0] - z[1]) < 0.05                       # same depth
    assert sc.objects[0].position[0] != sc.objects[1].position[0]   # laterally separated
    # stripes are tall and thin (height >> width)
    for o in sc.objects:
        assert o.size[1] > o.size[0] * 2.5


def test_disk_primitive_is_elliptical():
    # a DISK should hit fewer rays than the BOX of the same extent (corners excluded).
    cfg = dict(SYSTEM_CONFIG, H=64, W=64)
    # object small enough to fit well inside the frame (else both clip -> ratio != pi/4)
    sc_d = Scene("d", Background(z_m=28.0)); sc_d.add(
        make_disk(1, center=[0, 0, 10.0], width_x=0.5, height_y=0.5,
                  rho_specular=0.6, rho_diffuse=0.35))
    sc_b = Scene("b", Background(z_m=28.0)); sc_b.add(
        make_box(1, center=[0, 0, 10.0], size_xyz=[0.5, 0.5, 0.4],
                 rho_specular=0.6, rho_diffuse=0.35))
    nd = (raycast_scene(sc_d, cfg).material_id == 1).sum()
    nb = (raycast_scene(sc_b, cfg).material_id == 1).sum()
    assert 0 < nd < nb                                   # circle area < square area, both non-empty
    assert 0.65 < nd / nb < 0.88                         # ~pi/4 (0.785) inscribed-ellipse fill


def test_generate_roundtrip_and_split(tmp_path):
    out = str(tmp_path)
    m = generate_dataset(num_scenes=44, out_dir=out, vary_ambient=False, viz=False, verbose=False)
    assert m["n_scenes"] >= 44
    # splits are a subset of the 3 and train is populated (per-type split is lumpy at low N)
    splits = {e["split"] for e in m["scenes"]}
    assert splits <= {"train", "val", "test"} and "train" in splits
    n = 0
    for _, d in iter_split(out, "train"):
        for fld in _GT_SAVE_FIELDS:
            assert fld in d
        assert d["histogram"].shape == (SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W'], SYSTEM_CONFIG['T'])
        n += 1
    assert n > 0
