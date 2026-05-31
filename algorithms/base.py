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
