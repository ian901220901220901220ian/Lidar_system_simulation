# -*- coding: utf-8 -*-
"""
base.py - AlgorithmBase abstract class + unified I/O interface (CLAUDE.md 4).

All algorithms subclass AlgorithmBase and output a unified depth_map[H,W] for fair
comparison.

Categories:
  PRE_PROCESSING  : consume histogram[H,W,T] at the histogram level (B1, B2, OURS)
  POST_PROCESSING : consume depth_map[H,W] (from B1) at the point-cloud/depth level (B3, B4)

Latency rule (CLAUDE.md 8):
  do not use Python wall-clock (NumPy vectorization is misleading).
  Use "sequential op count per pixel x simulated cycle time".
  wall-clock is recorded separately for reference.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
import time
import numpy as np


# --------------------------------------------------------------------------- #
# Shared echo extraction (center-of-mass), used by B1 and OURS so both pick the
# echo bin IDENTICALLY on non-glare pixels (the only difference is OURS's glare
# decision). Mirrors the TDC_platform_v5 hardware: find the max sliding-window
# count, then take the center-of-mass within that window (weight_sum/window_cnt
# divider -> cm_bias), NOT the single-bin argmax.
# --------------------------------------------------------------------------- #
def sliding_window_sum(h, cm_size):
    """S[b] = sum(h[b:b+cm_size]) along the last axis -> (..., T-cm_size+1).

    The CoM-domain peak search: a window sum is robust to single-bin noise spikes
    and is what the hardware accumulates (window_cnt)."""
    cs = np.cumsum(h, axis=-1, dtype=np.float64)
    cs = np.concatenate([np.zeros(h.shape[:-1] + (1,), dtype=np.float64), cs], axis=-1)
    T = h.shape[-1]
    nb = T - cm_size + 1
    return cs[..., cm_size:cm_size + nb] - cs[..., 0:nb]


def com_bin(h, win_start, cm_size):
    """Center-of-mass echo bin within the window [win_start, win_start+cm_size).

    bin = win_start + round( sum_j j*h[win_start+j] / sum_j h[win_start+j] ).
    Matches the hardware (weight_sum/window_cnt -> cm_bias, dist = peak_bin +
    cm_bias - cm_size). Division is intentional: the hardware has a dedicated
    divider (divider_selector), so the digital twin computes the same quotient."""
    T = h.shape[-1]
    offs = np.arange(cm_size)
    wb = np.clip(win_start[..., None] + offs, 0, T - 1)          # (..., cm)
    wv = np.take_along_axis(h, wb, axis=-1)                      # (..., cm) counts
    wsum = wv.sum(axis=-1)
    com = np.where(wsum > 0, (wv * offs).sum(axis=-1) / np.maximum(wsum, 1.0), 0.0)
    return (win_start + np.rint(com)).astype(np.int64)


class AlgorithmCategory(Enum):
    PRE_PROCESSING = "pre"    # B1, B2, OURS - consume histogram
    POST_PROCESSING = "post"  # B3, B4        - consume depth_map (from B1)


@dataclass
class FrameResult:
    """
    Unified algorithm output (CLAUDE.md 4).

    depth_map   : (H, W) float64, predicted distance (m); invalid pixels are np.nan
    valid_mask  : (H, W) bool, True = has a valid prediction
    glare_flag  : (H, W) bool, set by OURS, all-zero for others
    latency_us  : simulated latency for one frame (us, based on cycle count)
    wall_time_s : Python wall-clock (s), reference only
    flops       : estimated total integer/float ops executed
    algo_name   : algorithm name
    extra       : algorithm-specific intermediates (dict, for debug / evaluation)
    """
    depth_map:   np.ndarray
    valid_mask:  np.ndarray
    glare_flag:  np.ndarray
    latency_us:  float       = 0.0   # filled in afterward by AlgorithmBase.run()
    wall_time_s: float       = 0.0
    flops:       int         = 0
    algo_name:   str         = ""
    extra:       dict        = field(default_factory=dict)

    def __post_init__(self):
        H, W = self.depth_map.shape
        assert self.valid_mask.shape == (H, W), "valid_mask shape mismatch"
        assert self.glare_flag.shape == (H, W), "glare_flag shape mismatch"
        # set invalid-pixel depth to nan (so metrics can mask them out)
        self.depth_map = np.where(self.valid_mask, self.depth_map, np.nan)


class AlgorithmBase(ABC):
    """
    Abstract base class for all algorithms.

    Subclasses must implement:
        process_frame(input_data) -> FrameResult
        estimate_latency_us(H, W, T) -> float   (based on sequential steps)
        estimate_flops(H, W, T) -> int

    Subclasses should set:
        self.name     : str
        self.category : AlgorithmCategory
    """
    name: str = "base"
    category: AlgorithmCategory = AlgorithmCategory.PRE_PROCESSING

    @abstractmethod
    def process_frame(self, input_data: np.ndarray) -> FrameResult:
        """
        PRE_PROCESSING  : input_data = histogram[H, W, T] (int/float)
        POST_PROCESSING : input_data = depth_map[H, W]    (float, m, from B1)
        """

    @abstractmethod
    def estimate_latency_us(self, H: int, W: int, T: int) -> float:
        """Return simulated latency (us), based on sequential op count x cycle time."""

    @abstractmethod
    def estimate_flops(self, H: int, W: int, T: int) -> int:
        """Return a FLOPs estimate."""

    def run(self, input_data: np.ndarray, config: dict) -> FrameResult:
        """
        Wrap process_frame, filling in wall-clock, latency, flops.
        External callers should use this (e.g. evaluation/runner.py).
        """
        H, W = config['H'], config['W']
        T = config['T']
        t0 = time.perf_counter()
        result = self.process_frame(input_data)
        result.wall_time_s = time.perf_counter() - t0
        result.latency_us = self.estimate_latency_us(H, W, T)
        result.flops = self.estimate_flops(H, W, T)
        result.algo_name = self.name
        return result
