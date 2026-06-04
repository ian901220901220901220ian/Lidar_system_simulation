# -*- coding: utf-8 -*-
"""
test_ours.py - OURS Stage 0-3 mechanism validation (CLAUDE.md 5.3).
Uses synthetic inputs to test "algorithm logic is correct" (clean two-echo -> recover
background); real-scene glare-recall tuning is separate (see STATUS known issues).
"""
import numpy as np

from config import SYSTEM_CONFIG, bin_to_meter
from algorithms.base import AlgorithmCategory
from algorithms.ours import OursAdaptiveGlare


def _two_echo_hist(H, W, T, near_bin, far_bin, near_cnt, far_cnt, floor=20.0):
    """Synthetic: each pixel has a strong near peak + weak far peak + uniform noise floor."""
    h = np.full((H, W, T), floor, dtype=np.float64)
    h[:, :, near_bin] = near_cnt
    h[:, :, far_bin] = far_cnt
    return h


def test_category_pre():
    assert OursAdaptiveGlare().category == AlgorithmCategory.PRE_PROCESSING


def test_i_sat_bitshift_zones():
    # I_sat = (N>>n) + noise_level, per-zone shifts; test the formula with explicit shifts.
    # Set the zone boundaries explicitly so the test validates the FORMULA independent of the
    # config default (which is tuned per-scene, e.g. zone_short_max_m=4 on S2).
    algo = OursAdaptiveGlare(); algo._N_pulses = 10000; algo.i_sat_shifts = [2, 4, 6]
    algo.zone_short_max_m = 10.0; algo.zone_mid_max_m = 20.0
    bins = np.array([[13, 40, 60]])           # ~4.9m, ~15m, ~22.5m
    noise = np.array([[5.0, 5.0, 5.0]])
    i_sat = algo._i_sat(bins, noise)
    assert i_sat[0, 0] == (10000 >> 2) + 5.0
    assert i_sat[0, 1] == (10000 >> 4) + 5.0
    assert i_sat[0, 2] == (10000 >> 6) + 5.0


def test_top2_orders_and_refines_positions():
    # synthetic two peaks; peak1 should be the stronger; refined positions hit 13 / 40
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
    # clean two-echo (strong saturated near + weak far background, uniform -> neighbors aligned):
    # OURS should trigger glare and recover the far peak (background)
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    # far_cnt=2000 is a clearly-real background echo: its CoM-window sum must exceed
    # echo_valid_thr = K_sig*noise_floor*cm_size = 2.5*75*5 = 937.5 at ambient=3000
    # (noise floor 75/bin). (Was 800, sub-threshold once ambient reverted 1640->3000.)
    h = _two_echo_hist(H, W, T, near_bin=13, far_bin=40, near_cnt=8000, far_cnt=2000)
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    # interior pixels (away from one-sided cond_C at edges) should glare and report background ~bin40
    inner = fr.glare_flag[1:-1, 1:-1]
    assert inner.all(), "clean two-echo should trigger glare recovery on interior"
    assert np.allclose(fr.depth_map[1:-1, 1:-1], bin_to_meter(40), atol=bin_to_meter(1))


def test_no_glare_on_single_echo():
    # single echo (no second peak) -> no glare, report that echo
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    h = np.full((H, W, T), 20.0)
    h[:, :, 40] = 800.0
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    assert not fr.glare_flag.any()
    assert np.allclose(fr.depth_map, bin_to_meter(40), atol=bin_to_meter(1))


def test_weak_far_peak_not_recovered_without_saturation():
    # near peak below I_sat=(N>>5)+noise (~332 here) -> cond_A False -> do not recover,
    # report near peak, even though the far peak passes cond_B.
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    h = _two_echo_hist(H, W, T, near_bin=13, far_bin=40, near_cnt=280, far_cnt=250)
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    assert not fr.glare_flag.any()
    assert np.allclose(fr.depth_map[1:-1, 1:-1], bin_to_meter(13), atol=bin_to_meter(1))


def test_glare_flag_only_when_all_conditions():
    # two peaks but neighbors misaligned (near-peak bin jumps per pixel) -> cond_C False -> no trigger
    H, W, T = 8, 8, SYSTEM_CONFIG['T']
    rng = np.random.RandomState(0)
    h = np.full((H, W, T), 20.0)
    for i in range(H):
        for j in range(W):
            nb = rng.choice([8, 13, 18, 23])   # near-peak bin jumps -> neighbors uncorrelated
            h[i, j, nb] = 8000
            h[i, j, 40] = 800
    fr = OursAdaptiveGlare().run(h, dict(SYSTEM_CONFIG, H=H, W=W))
    # cond_C mostly False -> far fewer glare triggers than total
    assert fr.glare_flag.mean() < 0.5
