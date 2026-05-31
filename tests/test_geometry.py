# -*- coding: utf-8 -*-
"""test_geometry.py - analytic raycasting geometry validation."""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, bin_to_meter, meter_to_bin
from simulator.scene import Scene, Background, make_box
from simulator.geometry import raycast_scene, make_intrinsics
from simulator.scenes import s2_single_hr


@pytest.fixture(scope="module")
def hr_scene():
    # use the FOV-scaled S2 builder (a fixed 0.5m box would fill the narrow FOV)
    return s2_single_hr(SYSTEM_CONFIG)


def test_hit_rate_full(hr_scene):
    # background is an infinite plane, so every forward ray must hit something
    rc = raycast_scene(hr_scene, SYSTEM_CONFIG)
    assert rc.valid.all()


def test_background_distance_on_axis():
    # flat background scene: center pixel distance should equal background_z (on-axis cos=1)
    bz = SYSTEM_CONFIG['background_z_m']
    sc = Scene("flat", Background(z_m=bz, rho_diffuse=0.5))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    H, W = SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W']
    center = rc.nearest_depth_map()[H // 2, W // 2]
    assert center == pytest.approx(bz, abs=0.05)


def test_corner_farther_than_center():
    # corner distance = bz/cos(theta) > center bz
    bz = SYSTEM_CONFIG['background_z_m']
    sc = Scene("flat", Background(z_m=bz, rho_diffuse=0.5))
    depth = raycast_scene(sc, SYSTEM_CONFIG).nearest_depth_map()
    assert depth[0, 0] > depth[SYSTEM_CONFIG['H'] // 2, SYSTEM_CONFIG['W'] // 2]


def test_box_front_face_distance(hr_scene):
    # box at 5m (z-size 0.5) has its front face at z=4.75m
    rc = raycast_scene(hr_scene, SYSTEM_CONFIG)
    box_mask = rc.material_id[..., 0] == 1
    box_depth = rc.t_hit[..., 0][box_mask]
    assert box_depth.min() == pytest.approx(4.75, abs=0.05)


def test_box_pixel_count(hr_scene):
    # S2 box is sized to ~30px; check it lands in the U-net-friendly 20-40px range
    rc = raycast_scene(hr_scene, SYSTEM_CONFIG)
    box_px = (rc.material_id[..., 0] == 1).sum()
    side = np.sqrt(box_px)
    assert 20 < side < 40   # target ~30px (U-net training wants 20-40px)


def test_intrinsics_fov():
    intr = make_intrinsics(SYSTEM_CONFIG)
    # half FOV corresponds to tan(fov/2) = (W/2)/fx
    half = SYSTEM_CONFIG['fov_x_deg'] / 2
    assert (SYSTEM_CONFIG['W'] / 2) / intr.fx == pytest.approx(np.tan(np.deg2rad(half)), rel=1e-3)


def test_bin_meter_roundtrip():
    for b in [10, 26, 40]:
        assert meter_to_bin(bin_to_meter(b)) == pytest.approx(b, rel=1e-9)
