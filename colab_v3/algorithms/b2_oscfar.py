# -*- coding: utf-8 -*-
"""
b2_oscfar.py - B2: OS-CFAR (Ordered-Statistic Constant False Alarm Rate) (CLAUDE.md 5.2).

Role: the classic detection-based method. Shows that an adaptive threshold + multi-
target-robust order statistic is STILL not enough against glare, because OS-CFAR is a
single-target output framework: it reports one (strongest) detection per pixel and has
no mechanism to recover the background behind a glare ghost.

Per pixel, per CUT (cell-under-test) bin k:
    reference cells = h[k-g-nt2 : k-g]  U  h[k+g+1 : k+g+1+nt2]   (N_train cells, guard g)
    Z = k_idx-th order statistic of the sorted reference cells       (np.sort - the point:
                                                                       OS-CFAR needs a sorter)
    threshold = alpha * Z
    detection[k] = h[k] > threshold
Then merge consecutive detections into clusters and output the STRONGEST cluster's peak
bin. With no detection the pixel is invalid (the single-target framework abstains) -
deliberately, to expose the limitation; valid_fraction reports the coverage.

Note (np.sort is intentional): unlike OURS (no-sort, hardware-friendly), OS-CFAR's whole
identity is the order-statistic sorter; keeping np.sort here is faithful and lets the
latency/FLOPs estimate carry the sorter cost (CLAUDE.md 5.2).

Category : PRE_PROCESSING
Input    : histogram[H, W, T]
Output   : depth_map[H, W]
"""

import numpy as np

from .base import AlgorithmBase, AlgorithmCategory, FrameResult
from config import bin_to_meter, ALGORITHM_CONFIG

_CYCLE_NS = 10.0   # simulated 100 MHz FPGA cycle


class B2OsCfar(AlgorithmBase):
    """B2 OS-CFAR: per-bin ordered-statistic adaptive detection, single-target output."""
    name = "B2_oscfar"
    category = AlgorithmCategory.PRE_PROCESSING

    def __init__(self, config=None):
        p = ALGORITHM_CONFIG['oscfar']
        self.N_train = int(p['N_train'])   # reference cells (split both sides)
        self.N_guard = int(p['N_guard'])   # guard cells around CUT (excluded)
        self.k_idx = int(p['k_idx'])       # order-statistic rank (0-based) in the sorted refs
        self.alpha = float(p['alpha'])     # threshold multiplier (threshold = alpha * Z)

    def _ref_offsets(self):
        """Bin offsets of the N_train reference cells relative to the CUT (guard excluded).

        leading  : -(g+nt2) .. -(g+1)   (nt2 cells)
        trailing :  (g+1)   ..  (g+nt2)  (nt2 cells)
        """
        g, nt2 = self.N_guard, self.N_train // 2
        leading = np.arange(-(g + nt2), -g)        # nt2 cells, ends at -(g+1)
        trailing = np.arange(g + 1, g + 1 + nt2)   # nt2 cells
        return np.concatenate([leading, trailing])  # (N_train,)

    def process_frame(self, histogram: np.ndarray) -> FrameResult:
        h = histogram.astype(np.float64)
        H, W, T = h.shape
        g, nt2 = self.N_guard, self.N_train // 2

        # Reference index matrix: for each CUT bin k, its N_train reference bin indices.
        offs = self._ref_offsets()                       # (N_train,)
        k = np.arange(T)[:, None]                         # (T,1)
        ref_idx = np.clip(k + offs[None, :], 0, T - 1)    # (T, N_train), edge-clipped

        # Gather reference cells for every pixel & CUT bin -> (H, W, T, N_train).
        refs = h[..., ref_idx]
        # Ordered statistic Z (the k_idx-th smallest); np.sort = OS-CFAR's defining sorter.
        Z = np.sort(refs, axis=-1)[..., self.k_idx]       # (H, W, T)
        threshold = self.alpha * Z

        detect = h > threshold                            # (H, W, T)
        # Edge CUT bins use a clipped reference window (offsets past the ends fold onto the
        # boundary bin). Clipping duplicates a neighboring noise bin, which leaves the order
        # statistic ~unchanged, so far targets near the last bins (e.g. the 28 m wall at
        # bin ~75 of 80) are still detectable - do NOT blanket-exclude the edges.

        # Strongest detection = the strongest cluster's representative peak bin.
        # (The global argmax over detected bins lies in the strongest detected cluster, so
        # explicit consecutive-run merging is unnecessary for selecting its peak.)
        masked = np.where(detect, h, -np.inf)
        peak_bin = np.argmax(masked, axis=-1)             # (H, W)
        has_det = detect.any(axis=-1)                     # (H, W)

        depth_map = bin_to_meter(peak_bin).astype(np.float64)
        valid_mask = has_det                              # single-target framework abstains on no-detection
        glare_flag = np.zeros((H, W), dtype=bool)         # B2 has no glare concept

        return FrameResult(
            depth_map=depth_map,
            valid_mask=valid_mask,
            glare_flag=glare_flag,
            extra={"detect": detect, "n_detections": detect.sum(axis=-1)},
        )

    def estimate_latency_us(self, H: int, W: int, T: int) -> float:
        # PER-PIXEL LATENCY, sort-dominated (the OS-CFAR hardware cost). Unlike OURS's
        # single O(T) streaming pass, OS-CFAR must compute an ORDER STATISTIC at EVERY CUT
        # bin: sort its N_train reference cells and pick the k-th. A realistic low-area FPGA
        # uses ONE shared order-statistic unit, so the T CUT bins are sorted SERIALLY ->
        # ~T * N_train cycles (the sort is the latency bottleneck, NOT pipelined away by a
        # full N_train-wide sorting network). Frame-independent like B1/OURS, but ~N_train x
        # their latency for ZERO glare benefit (single-target framing). With N_train=16,
        # T=80 -> ~13 us, vs OURS 0.91 us.
        pipeline_cycles = T * self.N_train + (self.N_train + 2 * self.N_guard)
        return pipeline_cycles * _CYCLE_NS / 1000.0

    def estimate_flops(self, H: int, W: int, T: int) -> int:
        # gather + order statistic per CUT bin; sorting an N_train window ~ N_train*log2(N_train).
        per_cut = self.N_train * max(1, int(np.log2(self.N_train)))
        return H * W * T * per_cut


if __name__ == "__main__":
    # ---- Debug checkpoint: B2 on S2 single-HR vs B1 ----
    import os
    import sys
    sys.path.insert(0, "..")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
    from simulator.scenes import s2_single_hr
    from simulator.histogram import Simulator
    from algorithms.b1_strongest import B1StrongestEcho

    sim = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(SYSTEM_CONFIG), with_ground_truth=True)
    gt = res.ground_truth

    b2 = B2OsCfar().run(res.histogram, SYSTEM_CONFIG)
    b1 = B1StrongestEcho().run(res.histogram, SYSTEM_CONFIG)

    def rmse(fr):
        err = fr.depth_map - gt.true_distance
        m = fr.valid_mask & np.isfinite(gt.true_distance) & np.isfinite(err)
        return float(np.sqrt((err[m] ** 2).mean())) if m.any() else float("nan")

    print("[b2_oscfar.py checkpoint] B2 OS-CFAR on S2 single-HR")
    print(f"  valid fraction = {b2.valid_mask.mean():.3f} (CFAR abstains on no-detection pixels)")
    print(f"  RMSE (valid)   = B2 {rmse(b2)*100:.1f}cm   B1 {rmse(b1)*100:.1f}cm")
    print(f"  latency_us     = B2 {b2.latency_us:.0f}   B1 {b1.latency_us:.0f}  (B2 ~N_train x, sorter cost)")
    print(f"  flops          = B2 {b2.flops:,}   B1 {b1.flops:,}")

    try:
        debug_dir = get_debug_dir("b2_oscfar")
        fig, ax = plt.subplots(1, 3, figsize=(15, 5))
        for a, (data, title) in zip(ax, [
            (np.where(b2.valid_mask, b2.depth_map, np.nan), "B2 depth (m, white=abstain)"),
            (gt.true_distance, "GT true_distance (m)"),
            (b2.extra["n_detections"], "n detections / pixel"),
        ]):
            im = a.imshow(data, cmap="viridis"); a.set_title(title)
            fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_b2_s2.png")
        plt.tight_layout(); plt.savefig(out, dpi=120, bbox_inches="tight"); plt.close(fig)
        print(f"  saved -> {out}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
