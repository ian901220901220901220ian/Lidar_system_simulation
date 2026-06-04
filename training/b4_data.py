# -*- coding: utf-8 -*-
"""
b4_data.py - B4 input/target builders + split loader (CLAUDE.md 5.5).

Turns a stored scene (histogram + GT) into the mini-U-Net's tensors:
    input  X : (2K, H, W) multi-echo channel stack - per echo (depth_norm, intensity_norm),
               top-K echoes by intensity (same extraction B3 uses). Channel 0 = B1 strongest.
    target   : (1, H, W) GT depth normalized to [0,1] (clipped to max range)
    mask     : (1, H, W) pixels with a measurable GT surface (finite, < max range) - the
               open-road background (>30m) is unmeasurable, so it is masked out of the loss.

The multi-echo input is what lets B4 recover the background where B1 saw only a glare ghost
(B1's single depth threw that 2nd peak away).
"""
import os
import numpy as np

from config import SYSTEM_CONFIG, ALGORITHM_CONFIG, bin_to_meter
from algorithms.base import extract_top_k_echoes

K_ECHO = 3                       # echoes kept as input channels (-> 2K = 6 channels)


def histogram_to_input(histogram, config=SYSTEM_CONFIG, k=K_ECHO):
    """(H,W,T) histogram -> (2k, H, W) float32 multi-echo channel stack (depth/intensity per echo)."""
    cm = ALGORITHM_CONFIG['ours']['cm_size']
    noise = config['ambient_kcps'] * 1e3 * config['bin_width_ns'] * 1e-9 * config['laser_pulses']
    dbin, inten, valid = extract_top_k_echoes(histogram.astype(np.float64), cm, noise * cm, k)
    depth = bin_to_meter(dbin)                                   # (H,W,k) m
    maxr = config['max_range_m']; N = config['laser_pulses']
    depth_n = np.where(valid, depth / maxr, 0.0)
    inten_n = np.where(valid, inten / float(N), 0.0)
    chans = []
    for j in range(k):
        chans.append(depth_n[..., j]); chans.append(inten_n[..., j])
    return np.stack(chans, axis=0).astype(np.float32)            # (2k,H,W)


def target_and_mask(true_distance, config=SYSTEM_CONFIG):
    """GT depth -> (target_norm (1,H,W), mask (1,H,W)). Masks unmeasurable (>= max range) pixels."""
    maxr = config['max_range_m']
    gt = np.asarray(true_distance, dtype=np.float64)
    mask = np.isfinite(gt) & (gt < maxr * 0.999)
    target = np.clip(gt, 0.0, maxr) / maxr
    return target[None].astype(np.float32), mask[None].astype(np.float32)


def load_split(data_dir, split, config=SYSTEM_CONFIG, k=K_ECHO, limit=None):
    """Load a split into stacked arrays (X, target, mask, gt_depth) for training/eval."""
    from training.dataset import iter_split
    Xs, Ts, Ms, Gs = [], [], [], []
    for i, d in iter_split(data_dir, split):
        Xs.append(histogram_to_input(d["histogram"], config, k))
        t, m = target_and_mask(d["true_distance"], config)
        Ts.append(t); Ms.append(m); Gs.append(d["true_distance"].astype(np.float32))
        if limit and len(Xs) >= limit:
            break
    if not Xs:
        raise RuntimeError(f"no scenes in split '{split}' under {data_dir}")
    return (np.stack(Xs), np.stack(Ts), np.stack(Ms), np.stack(Gs))
