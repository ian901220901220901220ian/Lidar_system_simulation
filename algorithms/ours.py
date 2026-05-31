# -*- coding: utf-8 -*-
"""
ours.py — OURS: Adaptive Glare Detection + Multi-Echo Filtering ⭐主角 (CLAUDE.md §5.3)

single-pass in-histogram pipeline。硬體友善準則:
  - no sorting (Top-2 用掃描比較,兩次 argmax)
  - no division (I_sat 用 bit-shift >>;平均用固定視窗)
  - fixed latency pipeline

四階段 (per-pixel Stage 0-2;cross-channel Stage 3):
  Stage 0  Robust Noise Floor: noise_floor = min(mean(h[:10]), mean(h[-10:]))
           echo_valid_thr = K_sig * noise_floor * cm_size
  Stage 1  Top-2 Echo Search (CoM-domain): S[b]=sum(h[b:b+cm]);找局部極大的前兩大
  Stage 2  Distance-Adaptive I_sat (LUT,bit-shift): 依 peak_1 距離分區 N>>2/>>4/>>6
  Stage 3  Conditional Glare Decision: cond_A(主峰飽和) ∧ cond_B(次峰非雜訊)
           ∧ cond_C(鄰居空間相關) → 撈回 peak_2 (背景),glare_flag=1

Category : PRE_PROCESSING
Input    : histogram[H, W, T]
Output   : depth_map[H, W], glare_flag[H, W]

註:報告距離用 CoM 視窗中心 (peak_idx + cm_size//2),對應回波中心;
    peak.bin 在 spec 中即此位置。energy_ratio 已計算保留 (Phase 2 multi-echo fusion 用)。
"""

import numpy as np

from .base import AlgorithmBase, AlgorithmCategory, FrameResult
from config import bin_to_meter, ALGORITHM_CONFIG

_CYCLE_NS = 10.0          # 100 MHz
_PIPELINE_DEPTH = 91      # §5.3 fixed pipeline ~91 cycles
_NEG = -1.0e18            # -inf 替代 (避免 nan 比較)


class OursAdaptiveGlare(AlgorithmBase):
    """OURS 自適應眩光偵測 + 多重回波濾波。"""
    name = "OURS"
    category = AlgorithmCategory.PRE_PROCESSING

    def __init__(self, config=None):
        p = ALGORITHM_CONFIG['ours']
        self.K_sig = p['K_sig']
        self.cm_size = p['cm_size']
        self.delta_T = p['delta_T_bins']
        self.zone_short_max_m = p['zone_short_max_m']
        self.zone_mid_max_m = p['zone_mid_max_m']
        # N_pulses 用於 I_sat (Stage 2);由 process 時的 config 補,預設讀全域
        self._N_pulses = None

    # ---------- Stage 0 ----------
    def _noise_floor(self, h):
        """per-pixel 穩健雜訊地板 = min(前10 bin 均值, 後10 bin 均值)。
        (硬體:視窗取 2 冪次 8/16 以 bit-shift 求均值;此處依 spec 用 10。)"""
        nf = np.minimum(h[..., :10].mean(axis=-1), h[..., -10:].mean(axis=-1))
        return nf  # (H, W)

    # ---------- Stage 1 ----------
    def _sliding_com_sum(self, h):
        """S[b] = sum(h[b:b+cm_size]),b in [0, T-cm_size]。回傳 (H,W,nb)。"""
        H, W, T = h.shape
        cm = self.cm_size
        cs = np.cumsum(h, axis=-1, dtype=np.float64)
        cs_pad = np.concatenate([np.zeros((H, W, 1)), cs], axis=-1)  # cs_pad[k]=sum h[0:k]
        nb = T - cm + 1
        S = cs_pad[..., cm:cm + nb] - cs_pad[..., 0:nb]              # (H,W,nb)
        return S

    def _top2_peaks(self, S, echo_valid_thr):
        """
        找 S 的局部極大且 > echo_valid_thr 的前兩大 (by count),不排序。
        回傳: peak1_idx, peak1_val, peak2_idx, peak2_val  (皆 (H,W));
              無有效 peak 處 val = _NEG。idx 為 S-domain 視窗起點。
        """
        H, W, nb = S.shape
        thr = echo_valid_thr[..., None]                              # (H,W,1)
        # 局部極大 (內部 b in 1..nb-2)。窄回波在 cm 視窗下會形成平頂,
        # 故用「嚴格上升、非嚴格下降」: S[b]>S[b-1] & S[b]>=S[b+1] → 平頂只取左緣一個 peak。
        is_peak = np.zeros_like(S, dtype=bool)
        inner = (S[..., 1:-1] > S[..., :-2]) & (S[..., 1:-1] >= S[..., 2:]) & (S[..., 1:-1] > thr)
        is_peak[..., 1:-1] = inner

        peak_S = np.where(is_peak, S, _NEG)                          # (H,W,nb)
        peak1_idx = np.argmax(peak_S, axis=-1)                       # (H,W)
        peak1_val = np.take_along_axis(peak_S, peak1_idx[..., None], axis=-1)[..., 0]

        # 遮蔽 peak1 後再取次大 (第二次掃描;非排序)
        peak_S2 = peak_S.copy()
        np.put_along_axis(peak_S2, peak1_idx[..., None], _NEG, axis=-1)
        peak2_idx = np.argmax(peak_S2, axis=-1)
        peak2_val = np.take_along_axis(peak_S2, peak2_idx[..., None], axis=-1)[..., 0]
        return peak1_idx, peak1_val, peak2_idx, peak2_val

    def _refine_bin(self, h, win_start):
        """在偵測到的 CoM 視窗 [win_start, win_start+cm) 內取 raw histogram 的 argmax
        當作回波實際位置 (整數 bin,無除法;平頂時也準確)。"""
        T = h.shape[-1]
        offs = np.arange(self.cm_size)
        wb = np.clip(win_start[..., None] + offs, 0, T - 1)          # (H,W,cm)
        wv = np.take_along_axis(h, wb, axis=-1)                      # (H,W,cm)
        return win_start + np.argmax(wv, axis=-1)

    # ---------- Stage 2 ----------
    def _i_sat(self, peak1_center_bin):
        """距離自適應飽和門檻 (bit-shift,對應 1/R² 衰減)。"""
        d = bin_to_meter(peak1_center_bin)                           # (H,W) m
        N = self._N_pulses
        i_short = N >> 2     # 25%
        i_mid = N >> 4       # 6.25%
        i_far = N >> 6       # 1.5%
        i_sat = np.where(d < self.zone_short_max_m, i_short,
                         np.where(d < self.zone_mid_max_m, i_mid, i_far))
        return i_sat.astype(np.float64)

    # ---------- main ----------
    def process_frame(self, histogram):
        h = histogram.astype(np.float64)
        H, W, T = h.shape
        cm_half = self.cm_size // 2
        if self._N_pulses is None:
            self._N_pulses = int(histogram.max())  # fallback;正常由 run() 前設定

        # Stage 0
        noise_floor = self._noise_floor(h)                            # (H,W)
        echo_valid_thr = self.K_sig * noise_floor * self.cm_size      # (H,W)

        # Stage 1
        S = self._sliding_com_sum(h)                                  # (H,W,nb)
        p1_idx, p1_val, p2_idx, p2_val = self._top2_peaks(S, echo_valid_thr)
        has_peak1 = p1_val > _NEG / 2
        has_peak2 = p2_val > _NEG / 2

        # 回波位置:視窗內 raw histogram 的 argmax (準確,平頂亦可)
        p1_bin = self._refine_bin(h, p1_idx)                          # (H,W)
        p2_bin = self._refine_bin(h, p2_idx)
        # energy_ratio (計算保留,Phase 2 用)
        with np.errstate(divide='ignore', invalid='ignore'):
            energy_ratio = np.where(has_peak2, p2_val / np.maximum(p1_val, 1.0), 0.0)

        # Stage 2
        i_sat = self._i_sat(p1_bin)

        # Stage 3 conditions
        cond_A = has_peak1 & (p1_val > i_sat)                         # 主峰飽和
        cond_B = has_peak2 & (p2_val > echo_valid_thr)               # 次峰非雜訊

        # cross-channel:鄰居 peak_1.bin 與本像素是否打在同一物體 (|Δbin| <= delta_T)
        left_bin = np.roll(p1_bin, 1, axis=1)
        right_bin = np.roll(p1_bin, -1, axis=1)
        left_has = np.roll(has_peak1, 1, axis=1)
        right_has = np.roll(has_peak1, -1, axis=1)
        G_left = left_has & (np.abs(p1_bin - left_bin) <= self.delta_T)
        G_right = right_has & (np.abs(p1_bin - right_bin) <= self.delta_T)
        # 邊界:最左只看右、最右只看左
        G_left[:, 0] = False
        G_right[:, -1] = False
        cond_C = G_left | G_right

        glare = cond_A & cond_B & cond_C                              # (H,W)

        # Decision
        depth_bin = np.where(glare, p2_bin, p1_bin)
        depth_map = bin_to_meter(depth_bin).astype(np.float64)
        valid_mask = has_peak1
        glare_flag = glare & valid_mask

        return FrameResult(
            depth_map=depth_map,
            valid_mask=valid_mask,
            glare_flag=glare_flag,
            extra={
                "peak1_bin": p1_bin, "peak2_bin": p2_bin,
                "peak1_val": p1_val, "peak2_val": p2_val,
                "energy_ratio": energy_ratio,
                "echo_valid_thr": echo_valid_thr, "i_sat": i_sat,
                "cond_A": cond_A, "cond_B": cond_B, "cond_C": cond_C,
            },
        )

    def run(self, input_data, config):
        self._N_pulses = int(config['laser_pulses'])
        return super().run(input_data, config)

    def estimate_latency_us(self, H, W, T):
        # single-pass:串流整個 histogram 一次 + 固定 pipeline 深度 (no data-dependent sort)
        return (H * W * T + _PIPELINE_DEPTH) * _CYCLE_NS / 1000.0

    def estimate_flops(self, H, W, T):
        # 滑動和 O(H*W*T) + top-2 掃描 O(H*W*T) + per-pixel 條件 O(H*W)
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
