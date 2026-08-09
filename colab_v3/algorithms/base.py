# -*- coding: utf-8 -*-
"""
base.py - AlgorithmBase abstract class + unified I/O interface (CLAUDE.md 4).

All algorithms subclass AlgorithmBase and output a unified depth_map[H,W] for fair
comparison.

Categories:
  PRE_PROCESSING  : consume histogram[H,W,T] at the histogram level (B1, B2, OURS)
  POST_PROCESSING : consume depth_map[H,W] (from B1) at the point-cloud/depth level (B3, B4)

Latency rule (CLAUDE.md 8):
  do not use Python wall-clock (NumPy vectorization is misleading); wall-clock is
  recorded separately for reference. latency_us = time from data-ready to a depth
  result under each method's natural hardware mapping, at a 100 MHz / 10 ns cycle:
    - PRE_PROCESSING (B1, B2, OURS) are STREAMING fixed-latency pipelines: a pixel's
      depth is emitted a fixed number of cycles (the pipeline DEPTH) after its T-bin
      histogram streams through, INDEPENDENT of frame size. Pixels pipeline through
      continuously, so frame size sets THROUGHPUT (captured by FLOPs), not latency.
      -> us-scale (B1~0.9, OURS 0.91, B2~1.1 with its order-statistic sorter).
    - POST_PROCESSING (B3, B4) are BATCH: they must buffer the WHOLE frame, then run a
      global computation (MSAC iterations / U-Net forward) that does not pipeline per
      pixel. latency = the full-frame compute -> ms-scale. This batch-vs-streaming gap
      (us vs ms) is the paper's core real-time argument for OURS.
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


def extract_top_k_echoes(h, cm_size, thr, K=4):
    """Top-K echoes per pixel from the histogram (the MULTI-ECHO point cloud B3/B4 need).

    A single depth map keeps only the strongest return; a real LiDAR point cloud keeps
    SEVERAL returns per pixel (e.g. a glare ghost AND the background behind it). We extract
    the K strongest CoM-window peaks (same CoM extraction as B1/OURS), suppressing a guard
    window around each pick so the peaks are distinct echoes.

    Returns (each (H, W, K), echoes ordered by descending intensity):
        depth_bin : center-of-mass bin of each echo
        intensity : CoM-window count of each echo (per-point intensity)
        valid     : intensity > thr (a real echo, not noise)
    """
    S = sliding_window_sum(h, cm_size)                     # (H,W,nb)
    H, W, nb = S.shape
    work = S.astype(np.float64).copy()
    b = np.arange(nb)
    dbins, ivals = [], []
    for _ in range(K):
        idx = np.argmax(work, axis=-1)                     # (H,W) strongest remaining window
        val = np.take_along_axis(work, idx[..., None], axis=-1)[..., 0]
        dbins.append(com_bin(h, idx, cm_size))             # CoM-refined bin
        ivals.append(val)
        guard = np.abs(b[None, None, :] - idx[..., None]) <= cm_size   # suppress around the pick
        work = np.where(guard, -1.0e18, work)
    depth_bin = np.stack(dbins, axis=-1)                   # (H,W,K)
    intensity = np.stack(ivals, axis=-1)
    valid = intensity > thr
    return depth_bin, intensity, valid


class AlgorithmCategory(Enum):
    PRE_PROCESSING = "pre"    # B1, B2, OURS - consume histogram
    POST_PROCESSING = "post"  # B3, B4        - consume depth_map (from B1)


@dataclass
class FrameResult:
    """
    Unified algorithm output (CLAUDE.md 4).

    depth_map    : (H, W) float64, predicted distance (m); invalid pixels are np.nan
    valid_mask   : (H, W) bool, True = has a valid prediction
    glare_flag   : (H, W) bool, set by OURS, all-zero for others
    intensity_map: (H, W) float64 or None, the SELECTED echo's CoM-window count
                   (= per-point intensity). Filled by B1/OURS; POST_PROCESSING algos
                   (B3/B4) consume it as the 4th point-cloud channel. None when an algo
                   does not produce it (e.g. B2).
    latency_us   : simulated latency for one frame (us, based on cycle count)
    wall_time_s  : Python wall-clock (s), reference only
    flops        : estimated total integer/float ops executed
    algo_name    : algorithm name
    extra        : algorithm-specific intermediates (dict, for debug / evaluation)
    """
    depth_map:    np.ndarray
    valid_mask:   np.ndarray
    glare_flag:   np.ndarray
    intensity_map: np.ndarray = None
    latency_us:   float       = 0.0   # filled in afterward by AlgorithmBase.run()
    wall_time_s:  float       = 0.0
    flops:        int         = 0
    algo_name:    str         = ""
    extra:        dict        = field(default_factory=dict)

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
