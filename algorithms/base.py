# -*- coding: utf-8 -*-
"""
base.py — AlgorithmBase 抽象類別 + 統一 I/O 介面 (CLAUDE.md §4)

所有演算法繼承 AlgorithmBase，最終輸出統一為 depth_map[H,W]，以便公平比較。

Category 分法:
  PRE_PROCESSING  : 直接吃 histogram[H,W,T]，在直方圖層級處理 (B1, B2, OURS)
  POST_PROCESSING : 吃 depth_map[H,W] (來自 B1 輸出)，在點雲/深度圖層級處理 (B3, B4)

Latency 計算規則 (CLAUDE.md §8):
  不用 Python wall-clock (NumPy 向量化會誤導)。
  用「每 pixel 所需的 sequential 運算步數 × 模擬 cycle time」計算。
  wall-clock 另外記錄供參考。
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
import time
import numpy as np


class AlgorithmCategory(Enum):
    PRE_PROCESSING = "pre"    # B1, B2, OURS — 吃 histogram
    POST_PROCESSING = "post"  # B3, B4        — 吃 depth_map (來自 B1)


@dataclass
class FrameResult:
    """
    演算法輸出的統一格式 (CLAUDE.md §4)。

    depth_map   : (H, W) float64，預測距離 (m)；無效 pixel 為 np.nan
    valid_mask  : (H, W) bool，True = 有有效預測
    glare_flag  : (H, W) bool，OURS 有，其他演算法全 0
    latency_us  : 演算法跑完一張 frame 的模擬 latency (μs，基於 cycle 計數)
    wall_time_s : Python wall-clock (s)，僅供參考
    flops       : 演算法執行的整數/浮點運算總數估計
    algo_name   : 演算法名稱
    extra       : 演算法自訂的額外中間結果 (dict，供 debug / evaluation)
    """
    depth_map:   np.ndarray
    valid_mask:  np.ndarray
    glare_flag:  np.ndarray
    latency_us:  float       = 0.0   # 由 AlgorithmBase.run() 事後填入
    wall_time_s: float       = 0.0
    flops:       int         = 0
    algo_name:   str         = ""
    extra:       dict        = field(default_factory=dict)

    def __post_init__(self):
        H, W = self.depth_map.shape
        assert self.valid_mask.shape == (H, W), "valid_mask shape mismatch"
        assert self.glare_flag.shape == (H, W), "glare_flag shape mismatch"
        # 無效 pixel 的 depth 統一設 nan (方便 metric 計算時 mask)
        self.depth_map = np.where(self.valid_mask, self.depth_map, np.nan)


class AlgorithmBase(ABC):
    """
    所有演算法的抽象基底類別。

    子類別必須實作:
        process_frame(input_data) -> FrameResult
        estimate_latency_us(H, W, T) -> float   (基於 sequential 步數)
        estimate_flops(H, W, T) -> int

    子類別應設定:
        self.name     : str
        self.category : AlgorithmCategory
    """
    name: str = "base"
    category: AlgorithmCategory = AlgorithmCategory.PRE_PROCESSING

    @abstractmethod
    def process_frame(self, input_data: np.ndarray) -> FrameResult:
        """
        PRE_PROCESSING  : input_data = histogram[H, W, T] (int/float)
        POST_PROCESSING : input_data = depth_map[H, W]    (float, m, 來自 B1)
        """

    @abstractmethod
    def estimate_latency_us(self, H: int, W: int, T: int) -> float:
        """回傳模擬 latency (μs)，基於 sequential 運算步數 × cycle time。"""

    @abstractmethod
    def estimate_flops(self, H: int, W: int, T: int) -> int:
        """回傳 FLOPs 估計。"""

    def run(self, input_data: np.ndarray, config: dict) -> FrameResult:
        """
        包裝 process_frame，自動補上 wall-clock、latency、flops。
        外部呼叫統一用這個 (evaluation/runner.py 用)。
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
