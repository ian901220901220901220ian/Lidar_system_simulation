# -*- coding: utf-8 -*-
"""
test_spad_model.py — SPAD 物理引擎驗證 (CLAUDE.md §6.2 三點)。
  1. 單目標 Lambertian walk error 1-3cm (Tontini)
  2. Non-paralyzable dead-time / pile-up → 強回波偵測偏早
  3. Geiger 飽和 → count ≤ N_pulses
"""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter, meter_to_bin
from simulator.scene import Scene, Background, make_box, make_plane
from simulator.geometry import raycast_scene
from simulator.optics import compute_received_photons
from simulator.spad_model import simulate_histogram


def _lambertian_wall_walk_cm(distance_m, rho_diff=0.5):
    """單目標 Lambertian 平牆,回傳中央 pixel 的 clean-expected CoM walk error (cm)。"""
    sc = Scene("calib", Background(z_m=SYSTEM_CONFIG['max_range_m'] - 1.0, rho_diffuse=0.5, roughness=0.5))
    sc.add(make_plane(1, [0.0, 0.0, distance_m], 4 * distance_m, 4 * distance_m,
                      0.0, rho_diff, 0.5, "wall"))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    _, expected = simulate_histogram(rc, recv, SYSTEM_CONFIG, return_clean=True)
    H, W = SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W']
    true_d = rc.nearest_depth_map()[H // 2, W // 2]
    e = expected[H // 2, W // 2]
    pk = int(np.argmax(e))
    a, b = max(0, pk - 3), min(len(e), pk + 4)
    com = (np.arange(a, b) * e[a:b]).sum() / (e[a:b].sum() + 1e-9)
    return (bin_to_meter(com) - true_d) * 100.0


def test_lambertian_walk_in_literature_range():
    # §6.2:背景 28m (主要 Lambertian 參考面) walk 應落在文獻 1-3cm 量級
    walk = _lambertian_wall_walk_cm(28.0)
    assert 1.0 <= abs(walk) <= 4.0, f"28m walk={walk:.2f}cm out of [1,4]"


def test_pileup_walk_grows_with_proximity():
    # pile-up 隨訊號變強 (近距 1/R²) 而加劇:近距 walk 量級 > 遠距
    near = abs(_lambertian_wall_walk_cm(10.0))
    far = abs(_lambertian_wall_walk_cm(28.0))
    assert near > far


def test_pileup_makes_strong_return_appear_earlier():
    # 強 HR 回波:pile-up 使偵測偏早 (clean argmax bin 明顯小於真值 bin)
    sc = Scene("hr", Background(z_m=15.0, rho_diffuse=0.5, roughness=0.5))
    sc.add(make_box(1, [0.0, 0.0, 5.0], [0.5, 0.5, 0.5], 0.6, 0.35, 0.08, "HR"))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    _, expected = simulate_histogram(rc, recv, SYSTEM_CONFIG, return_clean=True)
    H, W = SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W']
    true_bin = meter_to_bin(rc.nearest_depth_map()[H // 2, W // 2])
    argmax_bin = int(np.argmax(expected[H // 2, W // 2]))
    assert argmax_bin < true_bin - 1


def test_geiger_saturation_cap():
    # 每 bin count ≤ N_pulses
    sc = Scene("hr", Background(z_m=15.0, rho_diffuse=0.5, roughness=0.5))
    sc.add(make_box(1, [0.0, 0.0, 5.0], [0.5, 0.5, 0.5], 0.6, 0.35, 0.08, "HR"))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    hist = simulate_histogram(rc, recv, SYSTEM_CONFIG)
    assert hist.max() <= SYSTEM_CONFIG['laser_pulses']


def test_ambient_creates_noise_floor():
    # 遠離訊號的早期 bin 應有 ambient 底噪 (>0)
    sc = Scene("flat", Background(z_m=15.0, rho_diffuse=0.5, roughness=0.5))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    _, expected = simulate_histogram(rc, recv, SYSTEM_CONFIG, return_clean=True)
    # bin 5 遠早於背景 (15m≈bin40),應只剩 ambient
    assert expected[10, 10, 5] > 10.0


def test_higher_ambient_raises_floor():
    sc = Scene("flat", Background(z_m=15.0, rho_diffuse=0.5, roughness=0.5))
    rc = raycast_scene(sc, SYSTEM_CONFIG)
    recv = compute_received_photons(rc, sc, SYSTEM_CONFIG, OPTICS_CONFIG)
    cfg_hi = dict(SYSTEM_CONFIG); cfg_hi['ambient_kcps'] = SYSTEM_CONFIG['ambient_kcps'] * 5
    _, e_lo = simulate_histogram(rc, recv, SYSTEM_CONFIG, return_clean=True)
    _, e_hi = simulate_histogram(rc, recv, cfg_hi, return_clean=True)
    assert e_hi[10, 10, 5] > e_lo[10, 10, 5]
