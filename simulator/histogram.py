# -*- coding: utf-8 -*-
"""
histogram.py - Forward-model orchestrator (Simulator).

Chains the whole forward model behind a single entry point:
    Scene --geometry--> RaycastResult --optics--> received --spad--> histogram[H,W,T]

spad_model already accumulates N_pulses into the per-pixel histogram, so this module
does orchestration + result packaging (with optional ground truth), not re-accumulation.

Usage:
    sim = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)
    result = sim.run(scene, with_ground_truth=True)
    histogram = result.histogram          # (H, W, T) int
    gt = result.ground_truth              # GroundTruth or None
"""

from dataclasses import dataclass
from typing import Optional
import numpy as np

from .geometry import make_intrinsics, raycast_scene, RaycastResult, Intrinsics
from .optics import compute_received_photons
from .spad_model import bloom_contamination, simulate_histogram
from .ground_truth import build_ground_truth, hr_pixel_mask, GroundTruth
from .scene import Scene


@dataclass
class SimulationResult:
    """Full packaged output of one forward-model run."""
    histogram: np.ndarray                  # (H, W, T) int32, with Poisson noise
    expected: Optional[np.ndarray]         # (H, W, T) float, noiseless expected (if return_clean)
    raycast: RaycastResult                 # geometry intermediate
    received: np.ndarray                   # (H, W, R) optics returned photons
    ground_truth: Optional[GroundTruth]    # GT (if with_ground_truth)
    scene: Scene


class Simulator:
    """LiDAR forward-model simulator. Reusable across scenes (intrinsics computed once)."""

    def __init__(self, config, optics_config):
        self.config = config
        self.optics_config = optics_config
        self.intr: Intrinsics = make_intrinsics(config)

    def run(self, scene: Scene, rng=None, with_ground_truth: bool = True,
            return_clean: bool = True, debug: bool = False) -> SimulationResult:
        """
        Run the full forward model on a single scene.

        Args:
            scene             : Scene
            rng               : np.random.RandomState; if None, built from config seed
            with_ground_truth : whether to also compute GroundTruth
            return_clean      : whether to return the noiseless expected histogram
            debug             : passed through to modules to print checkpoint stats
        """
        if rng is None:
            rng = np.random.RandomState(self.config['random_seed'])

        rc = raycast_scene(scene, self.config, self.intr, debug=debug)
        received = compute_received_photons(rc, scene, self.config, self.optics_config, debug=debug)
        # HR pixel mask: blooming is gated to HR objects ONLY (a bright normal-rho near
        # object must not bloom). Same HR gate the GT masks use -> rendered halos and
        # is_glare_affected stay consistent.
        hr_mask = hr_pixel_mask(scene, rc)
        hist, expected = simulate_histogram(rc, received, self.config, rng=rng,
                                            debug=debug, return_clean=True, hr_mask=hr_mask)
        # Glare GT comes from the rendered light itself, so it tracks the same PSF the
        # histogram was built with rather than a separate geometric assumption.
        gt = None
        if with_ground_truth:
            contamination = bloom_contamination(rc, received, self.config)
            gt = build_ground_truth(scene, rc, self.config, contamination=contamination)

        return SimulationResult(
            histogram=hist,
            expected=expected if return_clean else None,
            raycast=rc,
            received=received,
            ground_truth=gt,
            scene=scene,
        )


if __name__ == "__main__":
    # ---- Debug checkpoint: full pipeline via Simulator on an HR-edge scene ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
    from simulator.scenes import s2_single_hr

    scene = s2_single_hr(SYSTEM_CONFIG)   # FOV-scaled

    sim = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)
    result = sim.run(scene, with_ground_truth=True, debug=False)

    print("[histogram.py checkpoint] Simulator.run")
    print(f"  histogram shape : {result.histogram.shape} dtype={result.histogram.dtype}")
    print(f"  received shape  : {result.received.shape}")
    print(f"  GT             : {result.ground_truth.summary()}")
    print(f"  hist peak count : max={result.histogram.max()} mean_per_px="
          f"{result.histogram.max(axis=-1).mean():.1f}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("histogram")
        intensity = result.histogram.sum(axis=-1)
        argmax_depth_bin = result.histogram.argmax(axis=-1)
        fig, axes = plt.subplots(1, 3, figsize=(16, 5))
        im0 = axes[0].imshow(np.log1p(intensity), cmap="inferno")
        axes[0].set_title("sensor intensity = sum_T hist (log)")
        fig.colorbar(im0, ax=axes[0], fraction=0.046, pad=0.04)
        im1 = axes[1].imshow(argmax_depth_bin, cmap="viridis")
        axes[1].set_title("naive argmax depth bin (shows pile-up/blooming)")
        fig.colorbar(im1, ax=axes[1], fraction=0.046, pad=0.04)
        im2 = axes[2].imshow(result.ground_truth.true_distance, cmap="viridis")
        axes[2].set_title("GT true_distance (m)")
        fig.colorbar(im2, ax=axes[2], fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_simulator_pipeline.png")
        plt.tight_layout()
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved pipeline overview -> {out}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
