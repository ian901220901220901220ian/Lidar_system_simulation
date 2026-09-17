# -*- coding: utf-8 -*-
"""test_main.py - the forward-model CLI entry point (main.py).

main.py is the front door for anyone using the simulator without the rest of the
project, so these tests guard the contract it advertises: the scene catalogue builds,
a custom scene JSON round-trips, and the .npz carries the documented keys.
Everything runs at a tiny frame size to stay fast.
"""
import json

import numpy as np
import pytest

import main
from config import SYSTEM_CONFIG, bin_to_meter
from simulator.scene import ObjectType

SMALL = {"H": 16, "W": 16, "T": 40, "max_range_m": float(bin_to_meter(40, SYSTEM_CONFIG))}


def _small_config():
    return {**SYSTEM_CONFIG, **SMALL}


# --- scene catalogue ---------------------------------------------------------
@pytest.mark.parametrize("scene_name", [name for name, _ in main.SCENE_HELP
                                        if name not in ("custom",)])
def test_every_listed_scene_builds(scene_name):
    """Anything advertised by --list-scenes must actually build."""
    args = main.build_parser().parse_args(["--scene", scene_name])
    scene = main.build_scene(args, _small_config())
    assert scene.name
    for obj in scene.objects:
        assert isinstance(obj.obj_type, ObjectType)


def test_unknown_scene_is_rejected():
    args = main.build_parser().parse_args(["--scene", "does_not_exist"])
    with pytest.raises(SystemExit):
        main.build_scene(args, _small_config())


# --- custom scene JSON -------------------------------------------------------
def test_scene_template_round_trips(tmp_path):
    """The template we hand out must itself be a valid scene."""
    path = tmp_path / "scene.json"
    path.write_text(json.dumps(main.SCENE_TEMPLATE), encoding="utf-8")
    scene = main.scene_from_json(str(path), _small_config())

    assert len(scene.objects) == len(main.SCENE_TEMPLATE["objects"])
    types = {o.obj_type for o in scene.objects}
    assert types == {ObjectType.BOX, ObjectType.CYLINDER, ObjectType.PLANE}
    # object ids are 1-based and unique; 0 stays reserved for the background
    assert sorted(o.object_id for o in scene.objects) == [1, 2, 3]
    # the HR_SIGN preset must survive as a retroreflector, or it would not bloom
    hr = next(o for o in scene.objects if o.name == "HR_target")
    assert hr.rho_retro == main.MATERIALS["HR_SIGN"]["rho_retro"]
    assert hr.is_hr


def test_explicit_reflectance_overrides_the_preset(tmp_path):
    spec = {"name": "ov", "background": {"z_m": 15.0},
            "objects": [{"type": "box", "center": [0, 0, 5], "size": [0.5, 0.5, 0.5],
                         "material": "HR_SIGN", "rho_retro": 0.0}]}
    path = tmp_path / "s.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    obj = main.scene_from_json(str(path), _small_config()).objects[0]
    assert obj.rho_retro == 0.0
    assert obj.rho_diffuse == main.MATERIALS["HR_SIGN"]["rho_diffuse"]


def test_unknown_material_is_rejected(tmp_path):
    spec = {"objects": [{"type": "box", "center": [0, 0, 5], "size": [1, 1, 1],
                         "material": "UNOBTANIUM"}]}
    path = tmp_path / "s.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    with pytest.raises(SystemExit):
        main.scene_from_json(str(path), _small_config())


def test_null_background_pushes_the_wall_out_of_range():
    """An open scene must have no wall echo inside the histogram."""
    import tempfile, os
    spec = {"name": "open", "background": {"z_m": None}, "objects": []}
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(spec, f)
    try:
        cfg = _small_config()
        scene = main.scene_from_json(path, cfg)
        assert scene.background.z_m > cfg["max_range_m"]
    finally:
        os.remove(path)


# --- config overrides --------------------------------------------------------
def test_set_rejects_unknown_key():
    args = main.build_parser().parse_args(["--set", "not_a_key=1"])
    with pytest.raises(SystemExit):
        main.collect_overrides(args)


def test_set_keeps_max_range_consistent():
    """max_range_m is derived, not free: T * bin_width * c / 2."""
    args = main.build_parser().parse_args(["--bins", "120", "--set", "bin_width_ns=1.0"])
    ov = main.collect_overrides(args)
    assert ov["T"] == 120
    assert ov["max_range_m"] == pytest.approx(18.0)


def test_explicit_max_range_wins():
    args = main.build_parser().parse_args(["--bins", "120", "--set", "max_range_m=99.0"])
    assert main.collect_overrides(args)["max_range_m"] == pytest.approx(99.0)


# --- the run itself ----------------------------------------------------------
def test_simulate_shape_and_reproducibility():
    from simulator.scenes import s2_single_hr
    cfg = _small_config()
    scene = s2_single_hr(cfg)
    a = main.simulate(scene, overrides=SMALL, seed=1)
    b = main.simulate(scene, overrides=SMALL, seed=1)

    assert a.histogram.shape == (SMALL["H"], SMALL["W"], SMALL["T"])
    assert np.array_equal(a.histogram, b.histogram), "same seed must give the same frame"
    assert a.ground_truth is not None
    assert a.ground_truth.true_distance.shape == (SMALL["H"], SMALL["W"])


def test_npz_carries_the_documented_keys(tmp_path):
    from simulator.scenes import s2_single_hr
    cfg = _small_config()
    result = main.simulate(s2_single_hr(cfg), overrides=SMALL, seed=1)
    path = str(tmp_path / "out.npz")
    main.save_npz(path, result, cfg)

    d = np.load(path, allow_pickle=False)
    for key in ("histogram", "gt_true_distance", "gt_object_id",
                "gt_is_glare_affected", "bin_edges_m", "config_json", "scene_json"):
        assert key in d, f"main.py's docstring promises '{key}'"

    assert d["histogram"].dtype == np.int32
    assert d["bin_edges_m"][1] == pytest.approx(bin_to_meter(1, cfg))
    assert json.loads(str(d["config_json"]))["T"] == SMALL["T"]
    scene_spec = json.loads(str(d["scene_json"]))
    assert scene_spec["objects"][0]["is_hr"] is True
