# -*- coding: utf-8 -*-
"""
ours.py - OURS: Adaptive Glare Detection + Multi-Echo Filtering (the star) (CLAUDE.md 5.3).

Single-pass in-histogram pipeline. Hardware-friendly rules:
  - no sorting (Top-2 via scan/argmax twice)
  - no division (I_sat via bit-shift >>; averaging via fixed windows)
  - fixed-latency pipeline

Four stages (per-pixel Stage 0-2; cross-channel Stage 3):
  Stage 0  Robust Noise Floor: noise_floor = min(mean(h[:10]), mean(h[-10:]))
           echo_valid_thr = K_sig * noise_floor * cm_size
  Stage 1  Top-2 Echo Search (CoM-domain): S[b]=sum(h[b:b+cm]); top-2 local maxima
  Stage 2  Distance-Adaptive I_sat (LUT, bit-shift): by peak_1 distance -> N>>s per zone
  Stage 3  TWO-LAYER glare detection and region recovery:
             Layer 1  trigger  = cond_A & cond_B & cond_C, evaluated per channel
             Layer 2  from a trigger channel, expand left and right while consecutive
                      peak_1 bins stay within delta_T; inside that region recover
                      wherever cond_B holds

Why two layers. A blooming halo is not uniform: its outer channels are dimmer, so
cond_A cannot clear I_sat there even though those channels are glare. With one
per-channel test, detection and extent share a single threshold and fight each other --
raise it and the halo edges are lost, lower it and clean pixels get over-recovered.
Splitting them removes the conflict: the threshold stays strict because ONE channel
in the halo is enough to trigger, and geometric continuity carries the recovery out to
the dim edges, stopping at the real object boundary. "Strict conditions trigger once;
continuity defines the extent."

Category : PRE_PROCESSING
Input    : histogram[H, W, T]
Output   : depth_map[H, W], glare_flag[H, W]

Note: echo position is refined via the raw-histogram argmax inside the detected window
(accurate even on flat tops). energy_ratio is computed and kept for Phase 2 multi-echo fusion.
"""

import numpy as np

from .base import (AlgorithmBase, AlgorithmCategory, FrameResult,
                   sliding_window_sum, com_bin)
from config import bin_to_meter, ALGORITHM_CONFIG

_CYCLE_NS = 10.0          # 100 MHz
_PIPELINE_DEPTH = 91      # 5.3 fixed front-end pipeline ~91 cycles
_ROW_SWEEP_CYCLES = 40    # Layer 2: bounded sweep over the row's 32 channels + overhead
_NEG = -1.0e18            # -inf surrogate (avoids nan comparisons)


class OursAdaptiveGlare(AlgorithmBase):
    """OURS adaptive glare detection + multi-echo filtering."""
    name = "OURS"
    category = AlgorithmCategory.PRE_PROCESSING

    def __init__(self, config=None, two_layer: bool = True,
                 farther_peak2_only: bool = True,
                 disable_conds=(), fixed_isat_shift: int = None):
        p = ALGORITHM_CONFIG['ours']
        # --- ablation knobs (Section 6.8); the shipped algorithm uses the defaults ---
        # disable_conds: any of 'A','B','C' -> that Stage-3 condition is forced True.
        #   Caveat for 'B': only the Stage-3 test is removed. peak_2 itself is still found
        #   under echo_valid_thr in Stage 1 (_top2_peaks), because without ANY validity gate
        #   there is no candidate to recover onto -- so this measures the marginal value of
        #   re-testing the 2nd peak at decision time, not of the threshold as a whole.
        # fixed_isat_shift: replace the 3-zone distance LUT with one shift at every range,
        #   isolating the contribution of the distance adaptation in Stage 2.
        self._disabled = frozenset(disable_conds)
        if not self._disabled <= frozenset("ABC"):
            raise ValueError(f"disable_conds must be a subset of 'ABC', got {disable_conds}")
        self.fixed_isat_shift = fixed_isat_shift
        # two_layer=False reproduces the superseded per-channel A&B&C rule, kept only for
        # the before/after comparison.
        self.two_layer = two_layer
        # farther_peak2_only: require peak_2 to sit BEHIND peak_1 (see _top2_peaks).
        # Measured over S1/S2/S3/S5(rot0,rot90)/S6: S3 improves (rmse 3.219->2.933,
        # mIoU 0.626->0.726, ghost 2410->1932) and every other scene is bit-identical,
        # because in a single-object scene the background already IS the farther peak.
        self.farther_peak2_only = farther_peak2_only
        self.K_sig = p['K_sig']
        self.cm_size = p['cm_size']
        self.delta_T = p['delta_T_bins']
        self.zone_short_max_m = p['zone_short_max_m']
        self.zone_mid_max_m = p['zone_mid_max_m']
        self.i_sat_shifts = p.get('i_sat_shifts', [2, 4, 6])   # N>>n per distance zone (tunable)
        # N_pulses for I_sat (Stage 2); set from config in run(), else fallback
        self._N_pulses = None
        self._ambient_floor = None   # known ambient count/bin; set from config in run()

    # ---------- Stage 0 ----------
    def _noise_floor(self, h):
        """Noise floor = the (known/measured) ambient count per bin.

        A real SPAD measures its ambient/dark count rate by calibration, so the floor
        is KNOWN - we don't estimate it from histogram bins. The old first/last-10
        estimate failed at near range: a near object's echo lands at bin ~7 (inside the
        first window) and the far background at bin ~75 (inside the last window), so both
        windows are contaminated by real signal -> the floor is over-estimated -> the true
        background 2nd peak gets filtered out by cond_B (no recovery). Using the flat
        ambient count avoids that entirely.

        self._ambient_floor (= ambient_kcps*1e3*bin_width*N) is set in run(); when absent
        (e.g. process_frame called directly) fall back to the min-over-8-bin-windows
        estimate, which also picks a signal-free window."""
        H, W, T = h.shape
        if self._ambient_floor is not None:
            return np.full((H, W), self._ambient_floor, dtype=np.float64)
        nwin = T // 8
        win = h[..., :nwin * 8].reshape(H, W, nwin, 8)
        return win.mean(axis=-1).min(axis=-1)

    # ---------- Stage 1 ----------
    def _sliding_com_sum(self, h):
        """S[b] = sum(h[b:b+cm_size]), b in [0, T-cm_size]. Returns (H,W,nb).

        Shared with B1 (base.sliding_window_sum) so both extract echoes identically."""
        return sliding_window_sum(h, self.cm_size)

    def _top2_peaks(self, S, echo_valid_thr):
        """
        peak_1 = strongest CoM window, ALWAYS output (no validity gate). Real
                 hardware always emits a depth; under pure noise this is the
                 strongest fluctuation = garbage, exactly like B1's argmax.
        peak_2 = strongest OTHER local maximum ABOVE echo_valid_thr - the
                 glare / background-recovery candidate. Echo validity gates ONLY
                 peak_2 (i.e. only the glare-suppression decision), per the
                 hardware reality that there is no "invalid pixel" output.

        Returns peak1_idx, peak1_val, peak2_idx, peak2_val (each (H,W)); peak2
        val = _NEG where no valid 2nd echo exists. No sorting.
        """
        H, W, nb = S.shape
        thr = echo_valid_thr[..., None]                              # (H,W,1)

        # --- peak_1: global argmax of the CoM sum, NO threshold -> always exists ---
        peak1_idx = np.argmax(S, axis=-1)                           # (H,W)
        peak1_val = np.take_along_axis(S, peak1_idx[..., None], axis=-1)[..., 0]

        # --- peak_2: strongest local maximum above echo_valid_thr, away from peak_1 ---
        # local maxima (inner b in 1..nb-2). A narrow echo under the cm window forms a flat top,
        # so use "strict rise, non-strict fall": S[b]>S[b-1] & S[b]>=S[b+1] -> one peak at the left edge of a plateau.
        is_peak = np.zeros_like(S, dtype=bool)
        inner = (S[..., 1:-1] > S[..., :-2]) & (S[..., 1:-1] >= S[..., 2:]) & (S[..., 1:-1] > thr)
        is_peak[..., 1:-1] = inner
        peak_S = np.where(is_peak, S, _NEG)                          # (H,W,nb)
        # exclude a guard window around peak_1 so peak_2 is a DISTINCT (farther) echo
        b = np.arange(nb)
        near_peak1 = np.abs(b[None, None, :] - peak1_idx[..., None]) <= self.cm_size
        peak_S = np.where(near_peak1, _NEG, peak_S)
        if self.farther_peak2_only:
            # peak_2 exists to recover the BACKGROUND, and a background is by definition
            # BEHIND the surface that occludes it, so a nearer peak can never be one.
            # Without this the wide calibrated PSF bleeds neighbouring objects into each
            # other and cond_B recovers a pixel onto its NEIGHBOUR: on S3 it sent 99.4% of
            # the 11.8 m cylinder's lost pixels to the 7.9 m pole. One comparator in
            # hardware, so it keeps the Section 5.3 add/compare/shift budget.
            peak_S = np.where(b[None, None, :] <= peak1_idx[..., None], _NEG, peak_S)
        peak2_idx = np.argmax(peak_S, axis=-1)
        peak2_val = np.take_along_axis(peak_S, peak2_idx[..., None], axis=-1)[..., 0]
        return peak1_idx, peak1_val, peak2_idx, peak2_val

    def _refine_bin(self, h, win_start):
        """Echo position = center-of-mass within the detected window [win_start, win_start+cm).

        Matches the TDC_platform_v5 hardware (weight_sum/window_cnt -> cm_bias), not a
        single-bin argmax: the CoM is sub-bin accurate and robust on the multi-bin echo."""
        return com_bin(h, win_start, self.cm_size)

    # ---------- Stage 2 ----------
    def _i_sat(self, peak1_center_bin, noise_floor):
        """Distance-adaptive saturation threshold = (N >> n) + noise_level.

        Digital-friendly: bit-shift of the pulse count + the measured noise floor (no
        division, no arbitrary constants). 3 distance zones mirror the 1/R^2 falloff;
        the + noise_floor keeps the far-zone threshold above the ambient floor (N>>6
        alone is tiny). A peak-bin count above I_sat means '>~25% / 6.25% / 1.5% of
        pulses triggered here' -> too bright for a normal target -> halo candidate."""
        d = bin_to_meter(peak1_center_bin)                           # (H,W) m
        N = self._N_pulses
        if self.fixed_isat_shift is not None:                        # ablation: no LUT
            base = np.full(d.shape, N >> self.fixed_isat_shift)
            return base.astype(np.float64) + noise_floor
        n0, n1, n2 = self.i_sat_shifts                               # tunable per-zone shifts
        base = np.where(d < self.zone_short_max_m, N >> n0,          # near zone
                        np.where(d < self.zone_mid_max_m, N >> n1,   # mid zone
                                 N >> n2))                           # far zone
        return base.astype(np.float64) + noise_floor

    # ---------- Stage 3, Layer 2 ----------
    @staticmethod
    def _expand_regions(trigger, link):
        """Grow each trigger channel left and right until continuity breaks.

        `link[:, c]` says channels c and c+1 sit on the same surface, so a run of linked
        channels is one surface and a break is the object edge the sweep must stop at.
        Growing a trigger in both directions until it hits a break is therefore the same
        as taking the linked run containing it -- which also settles what happens when a
        run holds several triggers: it is one region, swept once.

        In hardware this is a bounded pass over the row's 32 channels, not a frame buffer:
        the whole row's peak_1 bins are produced in the same cycle set.
        """
        H, W = trigger.shape
        # Label the linked runs: a new run starts wherever the link to the left is broken.
        run_id = np.zeros((H, W), dtype=np.int64)
        run_id[:, 1:] = np.cumsum(~link, axis=1)
        n_runs = int(run_id.max()) + 1
        rows = np.arange(H)[:, None]
        flat = (run_id + rows * n_runs).ravel()
        hit = np.zeros(H * n_runs, dtype=bool)
        np.logical_or.at(hit, flat, trigger.ravel())
        return hit[flat].reshape(H, W)

    # ---------- main ----------
    def process_frame(self, histogram):
        h = histogram.astype(np.float64)
        H, W, T = h.shape
        if self._N_pulses is None:
            self._N_pulses = int(histogram.max())  # fallback; normally set in run()

        # Stage 0
        noise_floor = self._noise_floor(h)                            # (H,W)
        echo_valid_thr = self.K_sig * noise_floor * self.cm_size      # (H,W)

        # Stage 1
        S = self._sliding_com_sum(h)                                  # (H,W,nb)
        p1_idx, p1_val, p2_idx, p2_val = self._top2_peaks(S, echo_valid_thr)
        has_peak1 = p1_val > _NEG / 2
        has_peak2 = p2_val > _NEG / 2

        # echo position: raw-histogram argmax within the window (accurate, plateau-safe)
        p1_bin = self._refine_bin(h, p1_idx)                          # (H,W)
        p2_bin = self._refine_bin(h, p2_idx)
        # energy_ratio (computed and kept for Phase 2)
        with np.errstate(divide='ignore', invalid='ignore'):
            energy_ratio = np.where(has_peak2, p2_val / np.maximum(p1_val, 1.0), 0.0)

        # Stage 2: distance-adaptive I_sat = (N>>n) + noise; compare the SINGLE-BIN peak
        # count (= fraction of pulses triggered in the peak bin) so the 25%/6.25%/1.5%
        # zone semantics hold.
        p1_count = np.take_along_axis(h, p1_bin[..., None], axis=-1)[..., 0]   # (H,W)
        i_sat = self._i_sat(p1_bin, noise_floor)

        # Stage 3 conditions
        cond_A = has_peak1 & (p1_count > i_sat)                       # peak bin too bright -> halo candidate
        cond_B = has_peak2 & (p2_val > echo_valid_thr)               # 2nd peak above noise

        # cross-channel continuity: is channel c on the same surface as its neighbour?
        # link[:, c] joins channels c and c+1, and is the single relation both cond_C and
        # the Layer-2 expansion are built from.
        link = np.abs(np.diff(p1_bin, axis=1)) <= self.delta_T         # (H,W-1)
        link &= has_peak1[:, :-1] & has_peak1[:, 1:]
        G_left = np.zeros((H, W), dtype=bool); G_left[:, 1:] = link    # linked to c-1
        G_right = np.zeros((H, W), dtype=bool); G_right[:, :-1] = link  # linked to c+1
        cond_C = G_left | G_right      # at least one neighbour is on the same surface

        # ablation (Section 6.8): force a condition True to measure what it contributes.
        if "A" in self._disabled:
            cond_A = has_peak1
        if "B" in self._disabled:
            cond_B = has_peak2         # Stage-1 gate still applies; see __init__ caveat
        if "C" in self._disabled:
            cond_C = np.ones((H, W), dtype=bool)

        if self.two_layer:
            trigger = cond_A & cond_B & cond_C                         # Layer 1
            region = self._expand_regions(trigger, link)               # Layer 2

            # Inside a triggered region cond_A is deliberately NOT re-tested: the dim outer
            # halo is exactly what it cannot clear, and recovering it is the point.
            glare = region & cond_B
        else:
            trigger = cond_A & cond_B & cond_C
            region = trigger
            glare = trigger                                            # superseded rule

        # Decision
        depth_bin = np.where(glare, p2_bin, p1_bin)
        depth_map = bin_to_meter(depth_bin).astype(np.float64)
        # intensity = the SELECTED echo's CoM-window count (peak_2 when glare-recovered,
        # else peak_1); per-point intensity for the POST_PROCESSING algorithms (B3/B4).
        intensity_map = np.where(glare, p2_val, p1_val).astype(np.float64)
        # Hardware always emits a depth: no "invalid pixel". peak_1 always exists,
        # so every pixel is valid (garbage under pure noise, like B1).
        valid_mask = np.ones((H, W), dtype=bool)
        glare_flag = glare

        return FrameResult(
            depth_map=depth_map,
            valid_mask=valid_mask,
            glare_flag=glare_flag,
            intensity_map=intensity_map,
            extra={
                "peak1_bin": p1_bin, "peak2_bin": p2_bin,
                "peak1_val": p1_val, "peak2_val": p2_val,
                "energy_ratio": energy_ratio,
                "echo_valid_thr": echo_valid_thr, "i_sat": i_sat,
                "cond_A": cond_A, "cond_B": cond_B, "cond_C": cond_C,
                "trigger": trigger, "region": region,
            },
        )

    def run(self, input_data, config):
        self._N_pulses = int(config['laser_pulses'])
        # known ambient count per bin (measured device/scene calibration), used as the noise floor
        self._ambient_floor = (config['ambient_kcps'] * 1e3
                               * config['bin_width_ns'] * 1e-9 * config['laser_pulses'])
        return super().run(input_data, config)

    def estimate_latency_us(self, H, W, T):
        # PIPELINE LATENCY (CLAUDE.md 5.3): OURS is a single-pass IN-HISTOGRAM pipeline of
        # FIXED depth (_PIPELINE_DEPTH cycles = T-bin scan + Stage 0-2 + Layer 1),
        # data-INDEPENDENT (no sort, no iteration). Layer 2 adds a BOUNDED sweep over the
        # row's 32 channels, whose peak_1 bins are all available in the same cycle set --
        # so it costs a fixed _ROW_SWEEP_CYCLES, still independent of frame size. Total
        # ~1.3 us @ 100 MHz. Same order as the naive B1 baseline (0.88 us) while adding
        # background recovery, and three orders below the post-processors (B3/B4), which
        # must buffer the whole frame before emitting anything.
        cycles = _PIPELINE_DEPTH + (_ROW_SWEEP_CYCLES if self.two_layer else 0)
        return cycles * _CYCLE_NS / 1000.0

    def estimate_flops(self, H, W, T):
        # sliding sum O(H*W*T) + top-2 scan O(H*W*T) + per-pixel conditions O(H*W)
        return 2 * H * W * T + 8 * H * W


if __name__ == "__main__":
    # ---- Debug checkpoint: OURS vs B1 on S2 single-HR (background recall) ----
    import os
    import sys
    sys.path.insert(0, "..")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
    from simulator.scenes import s2_single_hr
    from simulator.histogram import Simulator
    from simulator.geometry import horizontal_beam_profile
    from algorithms.b1_strongest import B1StrongestEcho

    sim = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(SYSTEM_CONFIG), with_ground_truth=True)
    gt = res.ground_truth

    fr_ours = OursAdaptiveGlare().run(res.histogram, SYSTEM_CONFIG)
    fr_b1 = B1StrongestEcho().run(res.histogram, SYSTEM_CONFIG)

    beam = horizontal_beam_profile(SYSTEM_CONFIG)
    central = (beam > 0.1)[None, :] & np.ones((SYSTEM_CONFIG['H'], 1), bool)

    def rmse(fr, mask):
        err = fr.depth_map - gt.true_distance
        m = fr.valid_mask & np.isfinite(gt.true_distance) & np.isfinite(err) & mask
        return float(np.sqrt((err[m] ** 2).mean())) if m.any() else float('nan')

    halo = gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel) & central

    print("[ours.py checkpoint] OURS vs B1 on S2 (central region)")
    print(f"  glare_flag pixels = {int(fr_ours.glare_flag.sum())}")
    print(f"  RMSE all-central :  OURS={rmse(fr_ours, central)*100:.1f}cm  B1={rmse(fr_b1, central)*100:.1f}cm")
    print(f"  RMSE glare-halo  :  OURS={rmse(fr_ours, halo)*100:.1f}cm  B1={rmse(fr_b1, halo)*100:.1f}cm")
    print(f"  latency_us OURS={fr_ours.latency_us:.1f}  B1={fr_b1.latency_us:.1f}")

    try:
        debug_dir = get_debug_dir("ours")
        fig, ax = plt.subplots(2, 2, figsize=(12, 10))
        for a, (data, title, cmap, kw) in zip(ax.ravel(), [
            (fr_b1.depth_map, "B1 depth (ghosts in halo)", "viridis", {}),
            (fr_ours.depth_map, "OURS depth (background recovered)", "viridis", {}),
            (fr_ours.glare_flag.astype(float), "OURS glare_flag", "hot", {}),
            (gt.true_distance, "GT true_distance", "viridis", {}),
        ]):
            im = a.imshow(data, cmap=cmap, **kw); a.set_title(title)
            fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)
        out = os.path.join(debug_dir, "debug_ours_vs_b1_s2.png")
        plt.tight_layout(); plt.savefig(out, dpi=120, bbox_inches="tight"); plt.close(fig)
        print(f"  saved -> {out}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
