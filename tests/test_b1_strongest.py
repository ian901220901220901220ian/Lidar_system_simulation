# -*- coding: utf-8 -*-
"""test_b1_strongest.py - B1 Strongest-Echo validation (CLAUDE.md 5.1)."""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter
from algorithms.base import AlgorithmCategory
from algorithms.b1_strongest import B1StrongestEcho
from simulator.scenes import s1_flat_background, s2_single_hr
from simulator.histogram import Simulator
from simulator.geometry import horizontal_beam_profile


def _central_mask(config, beam_thr=0.1):
    """Central illuminated region (beam_weight > threshold); dim edges are low-SNR and
    unreliable for all algorithms."""
    beam = horizontal_beam_profile(config)
    return (beam > beam_thr)[None, :] & np.ones((config['H'], 1), bool)


def test_category_is_pre():
    assert B1StrongestEcho().category == AlgorithmCategory.PRE_PROCESSING


def test_argmax_picks_known_peak():
    # synthetic histogram: peak at bin 30 -> B1 should return bin_to_meter(30)
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 5.0)
    hist[:, :, 30] = 1000.0
    cfg = dict(SYSTEM_CONFIG, H=H, W=W)
    fr = B1StrongestEcho(noise_threshold=50.0).run(hist, cfg)
    assert np.allclose(fr.depth_map, bin_to_meter(30))
    assert fr.valid_mask.all()


def test_always_outputs_a_depth():
    # Hardware reality: there is no "invalid pixel". Even a weak/noise-only
    # histogram still produces a depth (garbage argmax), every pixel valid.
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 10.0)
    cfg = dict(SYSTEM_CONFIG, H=H, W=W)
    fr = B1StrongestEcho(noise_threshold=50.0).run(hist, cfg)
    assert fr.valid_mask.all()
    assert np.isfinite(fr.depth_map).all()


def test_glare_flag_all_false():
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 5.0); hist[:, :, 20] = 500.0
    cfg = dict(SYSTEM_CONFIG, H=H, W=W)
    fr = B1StrongestEcho().run(hist, cfg)
    assert fr.glare_flag.dtype == bool and not fr.glare_flag.any()


def test_latency_and_flops_positive():
    fr = B1StrongestEcho().run(np.full((4, 4, SYSTEM_CONFIG['T']), 100.0),
                               dict(SYSTEM_CONFIG, H=4, W=4))
    assert fr.latency_us > 0 and fr.flops > 0


@pytest.fixture(scope="module")
def sim():
    return Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)


def _rmse(fr, gt, extra=None):
    err = fr.depth_map - gt.true_distance
    m = fr.valid_mask & np.isfinite(gt.true_distance) & np.isfinite(err)
    if extra is not None:
        m = m & extra
    return np.sqrt((err[m] ** 2).mean())


def test_flat_scene_central_quantization_limited(sim):
    # S1 flat background, central illuminated region: B1 error is bin-quantization-limited
    # (0.375m), RMSE should be < 20cm
    res = sim.run(s1_flat_background(SYSTEM_CONFIG))
    fr = B1StrongestEcho().run(res.histogram, SYSTEM_CONFIG)
    assert _rmse(fr, res.ground_truth, _central_mask(SYSTEM_CONFIG)) < 0.20


def test_b1_ghosts_in_glare_halo(sim):
    # naive B1 produces near-distance ghosts in the HR blooming halo (excluding the box
    # itself and mixed pixels) -> large error
    res = sim.run(s2_single_hr(SYSTEM_CONFIG))
    fr = B1StrongestEcho().run(res.histogram, SYSTEM_CONFIG)
    gt = res.ground_truth
    halo = (gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel)
            & _central_mask(SYSTEM_CONFIG))
    err = np.abs(fr.depth_map - gt.true_distance)[halo]
    assert np.nanmedian(err) > 1.0   # ghosts report near distance, error >> 1m
