# -*- coding: utf-8 -*-
"""test_optics.py — Lambertian + Cook-Torrance 反射模型驗證 (CLAUDE.md §6.2)。"""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.scene import Scene, Background, make_box
from simulator.geometry import raycast_scene
from simulator.optics import compute_received_photons, _cook_torrance_reflectance


def test_specular_drops_with_angle():
    # 鏡面:近垂直 (cosθ≈1) 遠強於傾斜 (cosθ=0.7),roughness 小時尤甚
    cos = np.array([0.999, 0.7])
    spec_r = np.array([0.6, 0.6])
    diff_r = np.array([0.35, 0.35])
    rough = np.array([0.08, 0.08])
    _, spec = _cook_torrance_reflectance(cos, spec_r, diff_r, rough)
    assert spec[0] > 100 * spec[1]


def test_lambertian_independent_of_roughness():
    # Lambertian 漫反射項不應隨 roughness 改變
    cos = np.full(3, 0.8)
    spec_r = np.full(3, 0.6)
    diff_r = np.full(3, 0.35)
    for m in (0.05, 0.2, 0.5):
        diff, _ = _cook_torrance_reflectance(cos, spec_r, diff_r, np.full(3, m))
        ref = diff[0]
        assert diff == pytest.approx(ref, rel=1e-9)


def test_diffuse_follows_cosine():
    # 0° 漫反射 = (1-F0)*rho_diff;隨 cosθ 下降
    diff0, _ = _cook_torrance_reflectance(np.array([1.0]), np.array([0.6]), np.array([0.35]), np.array([0.1]))
    assert diff0[0] == pytest.approx((1 - 0.6) * 0.35, rel=1e-6)


def test_grazing_specular_is_finite_and_zero():
    # 掠射角 (cosθ→0) 鏡面項須有限且歸零 (數值保護)
    _, spec = _cook_torrance_reflectance(np.array([1e-8]), np.array([0.6]), np.array([0.35]), np.array([0.1]))
    assert np.isfinite(spec).all() and spec[0] == pytest.approx(0.0, abs=1e-6)


def test_hr_brighter_than_background():
    sc = Scene("t", Background(z_m=15.0, rho_diffuse=0.5, roughness=0.5))
    sc.add(make_box(1, [0.0, 0.0, 5.0], [0.5, 0.5, 0.5], 0.6, 0.35, 0.08, "HR"))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    hr = recv[rc.material_id == 1].mean()
    bg = recv[rc.material_id == 0].mean()
    assert hr > 50 * bg


def test_received_nonneg_finite():
    sc = Scene("t", Background(z_m=15.0, rho_diffuse=0.5, roughness=0.5))
    sc.add(make_box(1, [0.0, 0.0, 5.0], [0.5, 0.5, 0.5], 0.6, 0.35, 0.08, "HR"))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    assert np.isfinite(recv).all() and (recv >= 0).all()
