# -*- coding: utf-8 -*-
"""
b3_udf.py - B3: UDF (Xie 2025, Applied Sciences) point-cloud post-processing (CLAUDE.md 5.4).

Role: same-domain (SPAD glare suppression), different-LEVEL (point-cloud post-processing)
representative. B3 consumes a MULTI-ECHO point cloud (the top-K returns per pixel - a real
LiDAR point cloud keeps several returns, not one collapsed depth), fits the background
geometry, removes glare/veiling/range-anomaly returns, and reprojects a cleaned depth map.
Accuracy at the cost of latency (ms-level, no real-time path).

Category : POST_PROCESSING (operates on the point cloud, not the raw histogram pipeline)
Input    : histogram[H, W, T]  (extract top-K echoes -> 3D point cloud)
Output   : cleaned depth_map[H, W]

Pipeline (Xie 2025 2.2):
  Step 0  Extract top-K echoes per pixel -> multi-echo point cloud (x, y, z, intensity).
  Step 1  Intensity threshold: an echo below thr is veiling noise (dropped from `valid`).
  Step 2  MSAC plane fit: the dominant plane = the background. Each echo is inlier (on the
          background) or outlier (a foreground/ghost return in front of it).
  Step 3  Occlusion-based recovery: a real OPAQUE object OCCLUDES the background, so its
          pixels have NO background echo. Blooming / veiling / range-anomaly returns are
          ADDED on top of a still-visible background, so those pixels DO keep a background
          echo. Therefore: a pixel with a background (on-plane) echo -> its near return is a
          ghost -> RECOVER to the background plane; otherwise keep the strongest (real) echo.
  Output  Reproject -> cleaned depth_map[H, W].

FLOPs    : O(K*H*W*T) echo extraction + O(N_points*K_msac) plane fit. Latency: ms-level.
"""

import numpy as np

from .base import (AlgorithmBase, AlgorithmCategory, FrameResult,
                   extract_top_k_echoes)
from config import ALGORITHM_CONFIG, bin_to_meter
from simulator.geometry import make_intrinsics, pixel_center_dirs, plane_range_map

_CYCLE_NS = 10.0
_K_ECHO = 4               # returns kept per pixel (the multi-echo point cloud)


def _msac_plane(P, thr, iters, rng, support_frac=0.5):
    """MSAC background-plane fit on points P (N,3): truncated cost sum(min(dist,thr)), then a
    least-squares (PCA) refit on the inliers. Returns (unit normal (3,), offset) for
    {x : normal.x = offset}.

    Selection is FARTHEST-with-support, not lowest-cost. Plain MSAC returns the modal plane,
    and under strong glare the mode is the FOREGROUND: blooming replicates a bright target's
    echo across the whole halo while the background's echo is occluded behind the target and
    dimmed inside the halo, so the near plane can genuinely own more points. Measured on S5
    with 15 px stripes, the 4.5 m stripe plane beat the 28 m wall on inliers at every roll
    angle (7545 vs 5755 at roll 0; 4609 vs 4510 at roll 90). Lowest-cost MSAC therefore
    locked onto the stripes at roll 60/90 and B3 degraded to B1 exactly - reporting nothing
    to recover - in the scenario it exists to handle. It only survived the other angles
    because random sampling happened to miss the true optimum.

    A background is the FARTHEST surface, not the most populous one, so among planes carrying
    at least support_frac of the best plane's inliers we take the most distant. This is the
    same physical ordering constraint OURS applies to peak_2 (see algorithms/ours.py
    _top2_peaks), applied at the point-cloud level, so neither method gets an advantage the
    other is denied.
    """
    N = len(P)
    cands = []                                    # (inlier_count, offset, normal)
    for _ in range(iters):
        a, b, c = P[rng.choice(N, 3, replace=False)]
        n = np.cross(b - a, c - a)
        nn = np.linalg.norm(n)
        if nn < 1e-9:
            continue
        n = n / nn
        d = n @ a
        if d < 0:                                 # orient outward before comparing offsets
            n, d = -n, -d
        cands.append((int((np.abs(P @ n - d) < thr).sum()), float(d), n))
    if not cands:
        return np.array([0.0, 0.0, 1.0]), float(np.median(P[:, 2]))
    best_support = max(c[0] for c in cands)
    keep = [c for c in cands if c[0] >= support_frac * best_support]
    _, d, n = max(keep, key=lambda c: c[1])       # farthest among the well-supported
    inl = np.abs(P @ n - d) < thr
    Q = P[inl]
    if len(Q) >= 3:
        c = Q.mean(axis=0)
        _, _, vt = np.linalg.svd(Q - c, full_matrices=False)
        n, d = vt[-1], vt[-1] @ c
    if d < 0:
        n, d = -n, -d
    return n, d


class B3Udf(AlgorithmBase):
    """B3 UDF multi-echo point-cloud post-processing (recovers glare/veil to the background)."""
    name = "B3_UDF"
    category = AlgorithmCategory.POST_PROCESSING

    def __init__(self, config=None):
        p = ALGORITHM_CONFIG['udf']
        self.I_thr_ratio = p['I_thr_ratio']
        self.inlier_thr = p['msac_inlier_thr_m']
        self.msac_iters = p['msac_iterations']
        self.bg_tol = p.get('plane_front_tol_m', 1.0)     # |echo - plane| <= this -> "a background echo"
        self.recover_bg_frac = p.get('recover_bg_frac', 0.85)  # bg echo must be >= this x wall brightness to recover
        self.cm_size = ALGORITHM_CONFIG['ours']['cm_size']
        self._intr = None
        self._rng = None
        self._ambient_floor = None

    def process_frame(self, histogram):
        h = histogram.astype(np.float64)
        H, W, T = h.shape
        intr = self._intr if self._intr is not None else make_intrinsics(
            {'W': W, 'H': H, 'fov_x_deg': 30.0, 'fov_y_deg': 30.0})
        rng = self._rng if self._rng is not None else np.random.RandomState(0)
        noise = self._ambient_floor if self._ambient_floor is not None else 0.0

        # Step 0: multi-echo point cloud (top-K returns per pixel)
        # echo_thr must clear the NOISE FLOOR with margin. A pure-noise CoM window sums to
        # ~noise*cm_size on average (Poisson sigma = sqrt(noise*cm_size)); thresholding at that
        # MEAN lets the per-pixel strongest noise window (max over ~T windows, over a whole
        # frame of pixels) leak through as a spurious "background" echo -> B3 then falsely
        # recovers opaque-object pixels to the background plane. A ~6-sigma margin lifts the gate
        # above the frame-wide noise extreme so only genuine echoes pass. (OURS guards the same
        # way via K_sig*noise.)
        nw = max(noise * self.cm_size, 1.0)
        echo_thr = nw + 6.0 * np.sqrt(nw)
        depth_bin, intensity, valid = extract_top_k_echoes(h, self.cm_size, echo_thr, _K_ECHO)
        depth_m = bin_to_meter(depth_bin).astype(np.float64)          # (H,W,K)
        dirs = pixel_center_dirs(intr)                                # (H,W,3)
        pts = dirs[:, :, None, :] * depth_m[..., None]                # (H,W,K,3)

        # Step 1 (intensity threshold) is folded into `valid` (echo_thr). Drop the very dimmest
        # additionally relative to the frame max (veiling haze).
        Imax = intensity[valid].max() if valid.any() else 1.0
        valid = valid & (intensity >= self.I_thr_ratio * Imax)

        # Step 2: MSAC dominant (background) plane over all valid echo points
        P = pts[valid].reshape(-1, 3)
        if len(P) >= 3:
            normal, offset = _msac_plane(P, self.inlier_thr, self.msac_iters, rng)
        else:
            normal, offset = np.array([0.0, 0.0, 1.0]), float(np.nanmedian(depth_m[..., 0]))
        plane_range = plane_range_map(normal, offset, intr)           # (H,W) background range/pixel

        # Step 3: occlusion-based recovery. Only ACT when the strongest return is a near ghost
        # (clean-background / real-object pixels are left exactly as B1 - we never overwrite an
        # accurate measurement with the fitted plane). Recover to the MEASURED background echo
        # (more accurate than the fitted plane_range).
        on_plane = valid & (np.abs(depth_m - plane_range[..., None]) <= self.bg_tol)
        has_bg = on_plane.any(axis=-1)                                # a background return exists here
        bg_int = np.where(on_plane, intensity, -np.inf)
        bg_imax = bg_int.max(axis=-1)                                 # strongest on-plane (background) echo
        bg_depth = np.take_along_axis(depth_m, bg_int.argmax(axis=-1)[..., None], axis=-1)[..., 0]
        strongest = depth_m[..., 0]                                   # B1 strongest echo
        # A genuine glare ghost sits in front of the FULLY VISIBLE wall, so its background echo is
        # ~full wall brightness. A solid object's edge only exposes a faint sub-pixel SLIVER of
        # background -> a weak bg echo; recovering it would wrongly push a real foreground surface
        # onto the wall. So gate recovery on the bg echo being a real wall return, not a sliver.
        wall_int = np.median(bg_imax[has_bg]) if has_bg.any() else 1.0
        recover = (has_bg & (strongest < plane_range - self.bg_tol)   # strongest is a near ghost
                   & (bg_imax >= self.recover_bg_frac * wall_int))    # over a genuinely visible wall
        out_depth = np.where(recover, bg_depth, strongest)            # ghost -> measured background

        valid_mask = np.isfinite(out_depth)
        glare_flag = recover
        return FrameResult(
            depth_map=out_depth,
            valid_mask=valid_mask,
            glare_flag=glare_flag,
            intensity_map=intensity[..., 0],
            extra={"plane_normal": normal, "plane_offset": offset,
                   "n_recovered": int(glare_flag.sum())},
        )

    def run(self, input_data, config):
        self._intr = make_intrinsics(config)
        self._rng = np.random.RandomState(config['random_seed'])
        self.cm_size = ALGORITHM_CONFIG['ours']['cm_size']
        # known ambient count/bin (same convention as OURS) -> echo-validity floor
        self._ambient_floor = (config['ambient_kcps'] * 1e3
                               * config['bin_width_ns'] * 1e-9 * config['laser_pulses'])
        return super().run(input_data, config)

    def estimate_latency_us(self, H, W, T):
        # BATCH latency (NOT a streaming pipeline): B3 must buffer the WHOLE frame, extract
        # the K-echo cloud (K*H*W*T), then run global MSAC plane fitting (msac_iters over N
        # points) + reprojection. No per-pixel pipelining -> latency = the full-frame compute
        # = ms-scale, orders above the streaming pre-processors (B1/B2/OURS). This is the
        # real-time cost of post-processing the point cloud.
        N = H * W
        return (_K_ECHO * H * W * T + self.msac_iters * N + N) * _CYCLE_NS / 1000.0

    def estimate_flops(self, H, W, T):
        N = H * W
        return _K_ECHO * H * W * T + self.msac_iters * N * 4 + N


if __name__ == "__main__":
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, OPTICS_CONFIG
    from simulator.scenes import s2_single_hr
    from simulator.histogram import Simulator
    from algorithms.ours import OursAdaptiveGlare

    c = dict(SYSTEM_CONFIG)
    sim = Simulator(c, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(c), with_ground_truth=True)
    gt = res.ground_truth
    b3 = B3Udf().run(res.histogram, c)
    ours = OursAdaptiveGlare().run(res.histogram, c)

    def rmse(fr):
        e = fr.depth_map - gt.true_distance
        m = fr.valid_mask & np.isfinite(gt.true_distance) & np.isfinite(e)
        return float(np.sqrt((e[m] ** 2).mean()))

    print("[b3_udf.py checkpoint] S2 single-HR (multi-echo)")
    print(f"  plane offset = {b3.extra['plane_offset']:.2f} m, recovered = {b3.extra['n_recovered']} px")
    print(f"  depth RMSE :  B3={rmse(b3)*100:.1f}cm   OURS={rmse(ours)*100:.1f}cm")
