# -*- coding: utf-8 -*-
"""
b1_strongest.py - B1: Strongest-Echo (Naive Baseline) (CLAUDE.md 5.1).

Role: the industry lowest baseline, showing how bad "doing nothing" is.
Per pixel, take the histogram argmax bin -> convert to distance.

Category : PRE_PROCESSING
Input    : histogram[H, W, T]
Output   : depth_map[H, W]

FLOPs    : O(H * W * T) comparisons
Latency  : streaming fixed-latency pipeline (see estimate_latency_us) -> ~0.9 us,
           frame-size independent. Throughput/area cost lives in FLOPs, not latency.
"""

import numpy as np

from .base import (AlgorithmBase, AlgorithmCategory, FrameResult,
                   sliding_window_sum, com_bin)
from config import bin_to_meter, ALGORITHM_CONFIG

# simulated cycle time (100 MHz FPGA -> 10 ns/cycle)
_CYCLE_NS = 10.0
# fixed-point center-of-mass divider depth (weight_sum/window_cnt -> cm_bias)
_COM_DIVIDER_CYCLES = 8


class B1StrongestEcho(AlgorithmBase):
    """
    B1 Strongest-Echo: the base TDC platform WITHOUT anti-glare.

    This is the user's original system minus the glare module, so it extracts the
    echo exactly like OURS does (and like the TDC_platform_v5 hardware): find the
    strongest sliding-window count, then take the center-of-mass within that window
    (NOT a single-bin argmax). It simply outputs that strongest echo with no glare
    decision - so on non-glare pixels B1 and OURS are identical, and the ONLY
    difference is OURS's background recovery. On the HR blooming halo B1 keeps the
    near glare ghost (its failure). Real hardware always emits a depth -> every pixel
    valid (garbage under pure noise). noise_threshold kept for API compatibility.
    """
    name = "B1_strongest"
    category = AlgorithmCategory.PRE_PROCESSING

    def __init__(self, noise_threshold: float = 50.0, cm_size: int = None):
        self.noise_threshold = noise_threshold  # deprecated: no longer gates output
        # CM window of the base platform; shared with OURS so extraction matches exactly
        self.cm_size = cm_size if cm_size is not None else ALGORITHM_CONFIG['ours']['cm_size']

    def process_frame(self, histogram: np.ndarray) -> FrameResult:
        """
        histogram : (H, W, T) int/float
        """
        h = histogram.astype(np.float64)
        H, W, T = h.shape
        S = sliding_window_sum(h, self.cm_size)            # (H, W, nb) window counts
        win_start = np.argmax(S, axis=-1)                  # strongest window (CoM-domain)
        depth_bin = com_bin(h, win_start, self.cm_size)    # center-of-mass within it
        depth_map = bin_to_meter(depth_bin).astype(np.float64)
        # intensity = the selected echo's CoM-window count (per-point intensity for B3/B4)
        intensity_map = np.take_along_axis(S, win_start[..., None], axis=-1)[..., 0]

        # hardware always outputs -> every pixel valid (garbage under pure noise)
        valid_mask = np.ones((H, W), dtype=bool)
        glare_flag = np.zeros((H, W), dtype=bool)

        return FrameResult(
            depth_map=depth_map,
            valid_mask=valid_mask,
            glare_flag=glare_flag,
            intensity_map=intensity_map.astype(np.float64),
        )

    def estimate_latency_us(self, H: int, W: int, T: int) -> float:
        # PIPELINE LATENCY (time from a pixel's histogram-ready to its depth output).
        # B1 is a streaming, fixed-latency hardware pipeline: pixels flow through
        # continuously, so latency is the pipeline DEPTH, independent of frame size
        # (frame size sets throughput, captured by FLOPs). Depth = T-bin sliding-window
        # peak scan + center-of-mass divider; no data-dependent sort, no glare logic
        # (that is OURS). ~0.9 us @ 100 MHz - the naive-baseline latency OURS matches.
        return (T + _COM_DIVIDER_CYCLES) * _CYCLE_NS / 1000.0

    def estimate_flops(self, H: int, W: int, T: int) -> int:
        return H * W * T


if __name__ == "__main__":
    # ---- Debug checkpoint: B1 on S2 single-HR scene ----
    import os
    import sys
    sys.path.insert(0, "..")
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
    from simulator.scenes import s2_single_hr
    from simulator.histogram import Simulator

    sim = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)
    result = sim.run(s2_single_hr(SYSTEM_CONFIG), with_ground_truth=True)

    algo = B1StrongestEcho(noise_threshold=50.0)
    fr = algo.run(result.histogram, SYSTEM_CONFIG)

    gt_depth = result.ground_truth.true_distance
    error = fr.depth_map - gt_depth
    valid = fr.valid_mask & np.isfinite(gt_depth)
    rmse = np.sqrt((error[valid] ** 2).mean())

    print("[b1_strongest.py checkpoint] B1 on S2 single-HR")
    print(f"  latency_us  = {fr.latency_us:.1f} us")
    print(f"  flops       = {fr.flops:,}")
    print(f"  wall_time_s = {fr.wall_time_s:.4f} s")
    print(f"  valid px    = {fr.valid_mask.sum()} / {SYSTEM_CONFIG['H']*SYSTEM_CONFIG['W']}")
    print(f"  RMSE (all)  = {rmse*100:.2f} cm")

    mixed = result.ground_truth.is_mixed_pixel
    if mixed.any():
        err_m = error[mixed & np.isfinite(error)]
        print(f"  RMSE (mixed-pixel) = {np.sqrt((err_m**2).mean())*100:.2f} cm")

    try:
        debug_dir = get_debug_dir("b1_strongest")
        fig, axes = plt.subplots(1, 3, figsize=(15, 5))
        im0 = axes[0].imshow(fr.depth_map, cmap="viridis")
        axes[0].set_title("B1 depth map (m)")
        fig.colorbar(im0, ax=axes[0], fraction=0.046, pad=0.04)

        im1 = axes[1].imshow(gt_depth, cmap="viridis")
        axes[1].set_title("GT true_distance (m)")
        fig.colorbar(im1, ax=axes[1], fraction=0.046, pad=0.04)

        err_vis = np.where(valid, error, np.nan)
        im2 = axes[2].imshow(err_vis, cmap="RdBu_r", vmin=-2, vmax=2)
        axes[2].set_title(f"error = B1 - GT (m)  RMSE={rmse*100:.1f}cm")
        fig.colorbar(im2, ax=axes[2], fraction=0.046, pad=0.04)

        out = os.path.join(debug_dir, "debug_b1_s2.png")
        plt.tight_layout()
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved -> {out}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
