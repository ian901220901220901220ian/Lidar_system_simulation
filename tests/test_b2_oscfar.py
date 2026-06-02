# -*- coding: utf-8 -*-
"""test_b2_oscfar.py - B2 OS-CFAR validation (CLAUDE.md 5.2)."""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter
from algorithms.base import AlgorithmCategory
from algorithms.b1_strongest import B1StrongestEcho
from algorithms.b2_oscfar import B2OsCfar
from simulator.scenes import s1_flat_background, s2_single_hr
from simulator.histogram import Simulator
from simulator.geometry import horizontal_beam_profile


def _cfg(H=4, W=4):
    return dict(SYSTEM_CONFIG, H=H, W=W)


def _central_mask(config, beam_thr=0.1):
    beam = horizontal_beam_profile(config)
    return (beam > beam_thr)[None, :] & np.ones((config['H'], 1), bool)


def test_category_is_pre():
    assert B2OsCfar().category == AlgorithmCategory.PRE_PROCESSING


def test_detects_clear_peak_over_noise():
    # uniform noise + one strong peak -> CFAR detects it, depth = that bin
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 10.0)
    hist[:, :, 30] = 1000.0
    fr = B2OsCfar().run(hist, _cfg(H, W))
    assert fr.valid_mask.all()
    assert np.allclose(fr.depth_map, bin_to_meter(30))


def test_detects_far_peak_near_last_bins():
    # peak at bin 75 (like the 28 m wall) must still be detected despite a clipped
    # reference window at the histogram tail (regression: edge CUT bins were excluded).
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 10.0)
    hist[:, :, 75] = 800.0
    fr = B2OsCfar().run(hist, _cfg(H, W))
    assert fr.valid_mask.all()
    assert np.allclose(fr.depth_map, bin_to_meter(75))


def test_flat_histogram_no_detection():
    # no peak: threshold = alpha*Z = alpha*v > v -> nothing exceeds it -> abstain
    # (single-target framework outputs no depth; the deliberate CFAR limitation).
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    fr = B2OsCfar().run(np.full((H, W, T), 25.0), _cfg(H, W))
    assert not fr.valid_mask.any()
    assert np.isnan(fr.depth_map).all()


def test_adaptive_threshold_suppresses_small_bump():
    # a bump only 1.3x the local level sits below alpha*Z (alpha=2.5) -> NOT a detection,
    # showing the threshold is adaptive (constant false alarm), unlike a fixed threshold.
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 100.0)
    hist[:, :, 40] = 130.0
    fr = B2OsCfar().run(hist, _cfg(H, W))
    assert not fr.valid_mask.any()


def test_glare_flag_all_false():
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 10.0); hist[:, :, 20] = 500.0
    fr = B2OsCfar().run(hist, _cfg(H, W))
    assert fr.glare_flag.dtype == bool and not fr.glare_flag.any()


def test_latency_exceeds_b1_due_to_sorter():
    # OS-CFAR runs an order-statistic sorter per CUT bin -> latency >> B1's single argmax.
    cfg = _cfg(4, 4)
    hist = np.full((4, 4, SYSTEM_CONFIG['T']), 100.0)
    b2 = B2OsCfar().run(hist, cfg)
    b1 = B1StrongestEcho().run(hist, cfg)
    assert b2.latency_us > b1.latency_us
    assert b2.flops > b1.flops


@pytest.fixture(scope="module")
def sim():
    return Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)


def test_flat_scene_central_detected_and_accurate(sim):
    # S1 flat wall: B2 detects the wall over the illuminated region and is accurate.
    res = sim.run(s1_flat_background(SYSTEM_CONFIG))
    fr = B2OsCfar().run(res.histogram, SYSTEM_CONFIG)
    central = _central_mask(SYSTEM_CONFIG)
    cov = (fr.valid_mask & central).sum() / central.sum()
    assert cov > 0.95
    err = fr.depth_map - res.ground_truth.true_distance
    m = fr.valid_mask & central & np.isfinite(err)
    assert np.sqrt((err[m] ** 2).mean()) < 0.20


def test_single_target_locks_onto_glare_ghost(sim):
    # The key limitation: on the HR blooming halo B2 (single-target) picks the strongest
    # echo = the near glare ghost, same as B1 -> no background recovery (large error).
    res = sim.run(s2_single_hr(SYSTEM_CONFIG))
    fr = B2OsCfar().run(res.histogram, SYSTEM_CONFIG)
    gt = res.ground_truth
    halo = (gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel)
            & _central_mask(SYSTEM_CONFIG) & fr.valid_mask)
    err = np.abs(fr.depth_map - gt.true_distance)[halo]
    assert np.nanmedian(err) > 1.0
