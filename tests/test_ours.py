# -*- coding: utf-8 -*-
"""
test_ours.py — OURS Stage 0-3 機制驗證 (CLAUDE.md §5.3)。
用合成輸入測「演算法邏輯正確」(乾淨雙回波 → 撈回背景);
真實場景的 glare recall 調參另論 (見 STATUS 已知議題)。
"""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, bin_to_meter
from algorithms.base import AlgorithmCategory
from algorithms.ours import OursAdaptiveGlare


def _two_echo_hist(H, W, T, near_bin, far_bin, near_cnt, far_cnt, floor=20.0):
    """合成:每 pixel 有強近峰 + 弱遠峰 + 均勻雜訊地板。"""
    h = np.full((H, W, T), floor, dtype=np.float64)
    h[:, :, near_bin] = near_cnt
    h[:, :, far_bin] = far_cnt
    return h


def test_category_pre():
    assert OursAdaptiveGlare().category == AlgorithmCategory.PRE_PROCESSING


def test_i_sat_bitshift_zones():
    # I_sat 用 bit-shift:近<10m→N>>2, 10-20m→N>>4, >20m→N>>6
    algo = OursAdaptiveGlare(); algo._N_pulses = 10000
    bins = np.array([[13, 40, 60]])           # ~4.9m, ~15m, ~22.5m
    i_sat = algo._i_sat(bins)
    assert i_sat[0, 0] == 10000 >> 2
    assert i_sat[0, 1] == 10000 >> 4
    assert i_sat[0, 2] == 10000 >> 6


def test_top2_orders_and_refines_positions():
    # 合成兩峰,peak1 應為較強者;refine 後位置應準確命中 13 / 40
    H, W, T = 2, 2, SYSTEM_CONFIG['T']
    algo = OursAdaptiveGlare()
    h = _two_echo_hist(H, W, T, near_bin=13, far_bin=40, near_cnt=8000, far_cnt=800)
    S = algo._sliding_com_sum(h)
    thr = np.full((H, W), 150.0)
    p1i, p1v, p2i, p2v = algo._top2_peaks(S, thr)
    assert (p1v >= p2v).all() and (p1v > 0).all() and (p2v > 0).all()
    assert (algo._refine_bin(h, p1i) == 13).all()
    assert (algo._refine_bin(h, p2i) == 40).all()


def test_glare_recovery_on_clean_two_echo():
    # 乾淨雙回波 (強近峰飽和 + 弱遠背景,全圖一致 → 鄰居對齊):
    # OURS 應觸發 glare 並撈回遠峰 (背景)
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    h = _two_echo_hist(H, W, T, near_bin=13, far_bin=40, near_cnt=8000, far_cnt=800)
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    # 內部 pixel (避開邊界單側 cond_C) 應 glare 並報背景 ~bin40
    inner = fr.glare_flag[1:-1, 1:-1]
    assert inner.all(), "clean two-echo should trigger glare recovery on interior"
    assert np.allclose(fr.depth_map[1:-1, 1:-1], bin_to_meter(40), atol=bin_to_meter(1))


def test_no_glare_on_single_echo():
    # 單一回波 (無次峰) → 不應觸發 glare,報該回波
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    h = np.full((H, W, T), 20.0)
    h[:, :, 40] = 800.0
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    assert not fr.glare_flag.any()
    assert np.allclose(fr.depth_map, bin_to_meter(40), atol=bin_to_meter(1))


def test_weak_far_peak_not_recovered_without_saturation():
    # 近峰未飽和 (count 低於 I_sat) → cond_A False → 不撈背景,報近峰
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    # near_cnt 設低於 N>>2=2500 的 CoM 量級
    h = _two_echo_hist(H, W, T, near_bin=13, far_bin=40, near_cnt=400, far_cnt=200)
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    assert not fr.glare_flag.any()
    assert np.allclose(fr.depth_map[1:-1, 1:-1], bin_to_meter(13), atol=bin_to_meter(1))


def test_glare_flag_only_when_all_conditions():
    # 兩峰但鄰居不對齊 (每 pixel 近峰 bin 隨機跳動) → cond_C False → 不觸發
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    rng = np.random.RandomState(0)
    h = np.full((H, W, T), 20.0)
    for i in range(H):
        for j in range(W):
            nb = rng.choice([8, 13, 18, 23])   # 近峰 bin 大幅跳動 → 鄰居不相關
            h[i, j, nb] = 8000
            h[i, j, 40] = 800
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    # cond_C 多數 False → glare 觸發應遠少於全部
    assert fr.glare_flag.mean() < 0.5
