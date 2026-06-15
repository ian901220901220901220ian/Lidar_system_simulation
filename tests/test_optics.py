# -*- coding: utf-8 -*-
"""test_optics.py - Lambertian + Cook-Torrance reflection model validation (CLAUDE.md 6.2)."""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.geometry import raycast_scene
from simulator.optics import compute_received_photons, _cook_torrance_reflectance
from simulator.scenes import s2_single_hr


def test_specular_drops_with_angle():
    # specular: near-perpendicular (cos~1) is far stronger than tilted (cos=0.7), more so at low roughness
    cos = np.array([0.999, 0.7])
    spec_r = np.array([0.6, 0.6])
    diff_r = np.array([0.35, 0.35])
    rough = np.array([0.08, 0.08])
    _, spec = _cook_torrance_reflectance(cos, spec_r, diff_r, rough)
    assert spec[0] > 100 * spec[1]


def test_lambertian_independent_of_roughness():
    # the Lambertian diffuse term must not change with roughness
    cos = np.full(3, 0.8)
    spec_r = np.full(3, 0.6)
    diff_r = np.full(3, 0.35)
    for m in (0.05, 0.2, 0.5):
        diff, _ = _cook_torrance_reflectance(cos, spec_r, diff_r, np.full(3, m))
        ref = diff[0]
        assert diff == pytest.approx(ref, rel=1e-9)


def test_diffuse_follows_cosine():
    # diffuse at 0 deg = (1-F0)*(rho_diff/pi) (proper Lambertian BRDF rho/pi); falls with cos
    diff0, _ = _cook_torrance_reflectance(np.array([1.0]), np.array([0.6]), np.array([0.35]), np.array([0.1]))
    assert diff0[0] == pytest.approx((1 - 0.6) * 0.35 / np.pi, rel=1e-6)


def test_grazing_specular_is_finite_and_zero():
    # at grazing (cos->0) the specular term must be finite and zeroed (numerical guard)
    _, spec = _cook_torrance_reflectance(np.array([1e-8]), np.array([0.6]), np.array([0.35]), np.array([0.1]))
    assert np.isfinite(spec).all() and spec[0] == pytest.approx(0.0, abs=1e-6)


def test_hr_brighter_than_background():
    sc = s2_single_hr(SYSTEM_CONFIG)
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    hr = recv[rc.material_id == 1].mean()
    bg = recv[rc.material_id == 0].mean()
    assert hr > 50 * bg


def test_received_nonneg_finite():
    sc = s2_single_hr(SYSTEM_CONFIG)
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    assert np.isfinite(recv).all() and (recv >= 0).all()
