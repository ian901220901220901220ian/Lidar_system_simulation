# -*- coding: utf-8 -*-
"""
b4_unet.py - B4: mini U-Net glare/veil denoiser (DL post-processing) (CLAUDE.md 5.5).

The learning-based counterpart to B3 (classic geometric post-processing): both are the
"accuracy ceiling" post-processing representatives, contrasted with OURS's single-pass
in-histogram pipeline. B4 is a small grid U-Net (NOT PointNet - the data is a 128x128
line-scan grid, so an image CNN exploits the spatial neighbourhood). It consumes the
MULTI-ECHO channel stack (top-K (depth, intensity) maps, so it sees the background 2nd
peak B1 collapsed away) and regresses a cleaned depth map.

Category : POST_PROCESSING
Input    : histogram[H, W, T]  (-> multi-echo channels -> U-Net)
Output   : cleaned depth_map[H, W]

Weights live in training/checkpoints/b4_unet.pt (train with `python -m training.train_b4`).
"""
import os
import numpy as np

from .base import AlgorithmBase, AlgorithmCategory, FrameResult
from config import SYSTEM_CONFIG
from training.b4_data import histogram_to_input, K_ECHO
from training.train_b4 import CKPT_PATH

_CYCLE_NS = 10.0


class B4UNet(AlgorithmBase):
    """B4 mini U-Net denoiser. Loads a trained checkpoint and runs inference per frame."""
    name = "B4_UNet"
    category = AlgorithmCategory.POST_PROCESSING

    def __init__(self, ckpt=CKPT_PATH):
        import torch                                            # lazy: only B4 needs torch
        from training.models import MiniUNet
        if not os.path.exists(ckpt):
            raise FileNotFoundError(
                f"B4 checkpoint not found: {ckpt}\n  train it first: python -m training.train_b4")
        ck = torch.load(ckpt, map_location="cpu")
        self._torch = torch
        self.k_echo = int(ck.get("k_echo", K_ECHO))
        self.maxr = float(ck.get("max_range_m", SYSTEM_CONFIG['max_range_m']))
        self.residual = bool(ck.get("residual", False))
        self.model = MiniUNet(in_ch=2 * self.k_echo, base=int(ck.get("base", 24)),
                              out_ch=1, residual=self.residual)
        self.model.load_state_dict(ck["state_dict"])
        self.model.eval()
        self._config = SYSTEM_CONFIG

    def process_frame(self, histogram):
        cfg = self._config
        X = histogram_to_input(histogram, cfg, self.k_echo)     # (2k,H,W)
        with self._torch.no_grad():
            pred = self.model(self._torch.from_numpy(X)[None])[0, 0].numpy()   # (H,W)
        b1_depth = X[0] * self.maxr                             # channel-0 = B1 strongest echo
        if self.residual:                                       # net predicts the B1 correction
            depth_map = np.clip(b1_depth + pred * self.maxr, 0.0, self.maxr).astype(np.float64)
        else:
            depth_map = (pred * self.maxr).astype(np.float64)
        H, W = depth_map.shape
        valid_mask = np.ones((H, W), dtype=bool)
        glare_flag = np.abs(depth_map - b1_depth) > 1.0         # pixels the net moved (recovered)
        intensity_map = (X[1] * cfg['laser_pulses']).astype(np.float64)        # echo-0 intensity
        return FrameResult(depth_map=depth_map, valid_mask=valid_mask,
                           glare_flag=glare_flag, intensity_map=intensity_map)

    def run(self, input_data, config):
        self._config = config
        return super().run(input_data, config)

    def estimate_latency_us(self, H, W, T):
        # BATCH latency (NOT a streaming pipeline): B4 must buffer the WHOLE frame into the
        # multi-echo channel grid, then run one mini U-Net forward (~0.6 GFLOP). No per-pixel
        # pipelining -> latency = the full-frame GPU inference (CLAUDE.md 5.5: 10-30 ms), the
        # heaviest post-processor with no FPGA real-time path - the OURS us-scale contrast.
        return 30000.0

    def estimate_flops(self, H, W, T):
        return int(6e8)                                         # ~0.6 GFLOP mini U-Net forward
