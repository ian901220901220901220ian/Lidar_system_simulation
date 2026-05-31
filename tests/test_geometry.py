# -*- coding: utf-8 -*-
"""test_geometry.py — 解析 raycasting 幾何驗證。"""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, bin_to_meter, meter_to_bin
from simulator.scene import Scene, Background, make_box
from simulator.geometry import raycast_scene, make_intrinsics
from simulator.scenes import s2_single_hr


@pytest.fixture(scope="module")
def hr_scene():
    # 用會依 FOV 自動縮放的 S2 builder (固定 0.5m 方塊在窄 FOV 會填滿畫面)
    return s2_single_hr(SYSTEM_CONFIG)


def test_hit_rate_full(hr_scene):
    # 背景為無限平面,所有前向光線都應命中
    rc = raycast_scene(hr_scene, SYSTEM_CONFIG)
    assert rc.valid.all()


def test_background_distance_on_axis():
    # 純背景場景,中央 pixel 距離應 = background_z (光軸上 cosθ=1)
    bz = SYSTEM_CONFIG['background_z_m']
    sc = Scene("flat", Background(z_m=bz, rho_diffuse=0.5))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    H, W = SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W']
    center = rc.nearest_depth_map()[H // 2, W // 2]
    assert center == pytest.approx(bz, abs=0.05)


def test_corner_farther_than_center():
    # 角落距離 = bz/cosθ > 中央 bz
    bz = SYSTEM_CONFIG['background_z_m']
    sc = Scene("flat", Background(z_m=bz, rho_diffuse=0.5))
    depth = raycast_scene(sc, SYSTEM_CONFIG).nearest_depth_map()
    assert depth[0, 0] > depth[SYSTEM_CONFIG['H'] // 2, SYSTEM_CONFIG['W'] // 2]


def test_box_front_face_distance(hr_scene):
    # 5m 方塊 (size 0.5) 前面在 z=4.75m
    rc = raycast_scene(hr_scene, SYSTEM_CONFIG)
    box_mask = rc.material_id[..., 0] == 1
    box_depth = rc.t_hit[..., 0][box_mask]
    assert box_depth.min() == pytest.approx(4.75, abs=0.05)


def test_box_pixel_count(hr_scene):
    # 5m 處 0.5m 物體角徑 ≈ 0.5/5 rad → FOV 30°/128px 下約 24-25 px 寬
    rc = raycast_scene(hr_scene, SYSTEM_CONFIG)
    box_px = (rc.material_id[..., 0] == 1).sum()
    side = np.sqrt(box_px)
    assert 20 < side < 40   # 目標 ~30px (U-net 訓練需 20-40px)


def test_intrinsics_fov():
    intr = make_intrinsics(SYSTEM_CONFIG)
    # 半 FOV 對應 tan(fov/2) = (W/2)/fx
    half = SYSTEM_CONFIG['fov_x_deg'] / 2
    assert (SYSTEM_CONFIG['W'] / 2) / intr.fx == pytest.approx(np.tan(np.deg2rad(half)), rel=1e-3)


def test_bin_meter_roundtrip():
    for b in [10, 26, 40]:
        assert meter_to_bin(bin_to_meter(b)) == pytest.approx(b, rel=1e-9)
