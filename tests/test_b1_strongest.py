# -*- coding: utf-8 -*-
"""test_b1_strongest.py — B1 Strongest-Echo 驗證 (CLAUDE.md §5.1)。"""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter
from algorithms.base import AlgorithmCategory
from algorithms.b1_strongest import B1StrongestEcho
from simulator.scenes import s1_flat_background, s2_single_hr
from simulator.histogram import Simulator
from simulator.geometry import horizontal_beam_profile


def _central_mask(config, beam_thr=0.1):
    """中央照明區 (beam_weight > 門檻);邊緣太暗 SNR 低,所有演算法皆不可靠。"""
    beam = horizontal_beam_profile(config)
    return (beam > beam_thr)[None, :] & np.ones((config['H'], 1), bool)


def test_category_is_pre():
    assert B1StrongestEcho().category == AlgorithmCategory.PRE_PROCESSING


def test_argmax_picks_known_peak():
    # 合成 histogram:峰值在 bin 30 → B1 應回 bin_to_meter(30)
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 5.0)
    hist[:, :, 30] = 1000.0
    cfg = dict(SYSTEM_CONFIG, H=H, W=W)
    fr = B1StrongestEcho(noise_threshold=50.0).run(hist, cfg)
    assert np.allclose(fr.depth_map, bin_to_meter(30))
    assert fr.valid_mask.all()


def test_noise_threshold_marks_invalid():
    # 全部低於門檻 → 無效 pixel,depth = nan
    H, W, T = 4, 4, SYSTEM_CONFIG['T']
    hist = np.full((H, W, T), 10.0)
    cfg = dict(SYSTEM_CONFIG, H=H, W=W)
    fr = B1StrongestEcho(noise_threshold=50.0).run(hist, cfg)
    assert not fr.valid_mask.any()
    assert np.isnan(fr.depth_map).all()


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
    # S1 純背景中央照明區:B1 誤差受 bin 量化 (0.375m) 限制,RMSE 應 < 20cm
    res = sim.run(s1_flat_background(SYSTEM_CONFIG))
    fr = B1StrongestEcho().run(res.histogram, SYSTEM_CONFIG)
    assert _rmse(fr, res.ground_truth, _central_mask(SYSTEM_CONFIG)) < 0.20


def test_b1_ghosts_in_glare_halo(sim):
    # naive B1 在 HR blooming halo (排除方塊本體與混合像素) 產生近距鬼影 → 誤差巨大
    res = sim.run(s2_single_hr(SYSTEM_CONFIG))
    fr = B1StrongestEcho().run(res.histogram, SYSTEM_CONFIG)
    gt = res.ground_truth
    halo = (gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel)
            & _central_mask(SYSTEM_CONFIG))
    err = np.abs(fr.depth_map - gt.true_distance)[halo]
    assert np.nanmedian(err) > 1.0   # 鬼影報近距,誤差遠大於 1m
