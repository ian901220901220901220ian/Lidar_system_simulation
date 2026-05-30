# -*- coding: utf-8 -*-
"""
spad_model.py — SPAD 物理引擎 (CLAUDE.md §6.1 step 4,專業度關鍵)

把 optics 的「每脈衝返回光子數」轉成真實的 per-pixel ToF histogram。
這裡是 pile-up / blooming / 飽和 真正成形的地方。

物理機制 (對應 CLAUDE.md §6.2 的專業度三點):
  1. Inhomogeneous Poisson trigger (非線性,非光子數線性疊加)
       每脈衝在 bin k「首個」被偵測光子的機率 (first-photon pile-up):
           P_first(k) = (1 - exp(-λ_k)) · exp(-Σ_{j∈deadwin} λ_j)
       其中 λ_k 為該 bin 每脈衝期望偵測光子數。
  2. Non-paralyzable dead-time:觸發後 detector 被遮蔽 dead_bins,
       以「滑動視窗累積」近似 (視窗外 detector 已恢復) → 早期 bin 遮蔽晚期 bin = pile-up。
       Geiger 一次性:P_first ≤ 1,故每 bin count ≤ N_pulses (飽和)。
  3. 反射散射 (已在 optics.py)。此處再加:
       - 時間展寬:雷射脈衝寬 + jitter 的高斯 temporal profile
       - 空間光暈 (line-scan blooming):強回波經串擾向水平鄰居擴散 (PSF)
       - 環境光 ambient:每 bin 均勻底噪
       - Poisson shot noise:最終整數光子計數

單位:λ 為「每脈衝、每 bin」期望偵測數。histogram 為累積 N_pulses 後的整數 count。
ambient_kcps 視為「已偵測」計數率 (不再乘 PDP),signal 才乘 PDP×FF。
"""

import numpy as np
from scipy.ndimage import gaussian_filter

from .geometry import RaycastResult

_EPS = 1e-12


def _build_signal_volume(rc: RaycastResult, received, config):
    """
    把每條子光線的返回光子數,依其 t_hit 以高斯 temporal profile 散布到時間軸,
    子光線加總成 per-pixel 的訊號體積 signal[H, W, T] (pre-PDP 光子數)。
    時間展寬 σ = sqrt((pulse_FWHM/2.355)² + jitter²)。
    """
    H, W = config['H'], config['W']
    T = config['T']
    c = 3e8
    bin_width_ns = config['bin_width_ns']

    # 每子光線命中時刻 → bin 中心 (float);miss 的 received=0,bin 設 0 避免 inf
    t_ns = (2.0 * rc.t_hit / c) * 1e9                 # (H, W, R) 往返時間 ns
    center_bin = t_ns / bin_width_ns
    center_bin = np.where(np.isfinite(center_bin), center_bin, 0.0)

    sigma_pulse_ns = config['laser_pulse_width_ns'] / 2.355
    sigma_total_ns = np.sqrt(sigma_pulse_ns ** 2 + config['jitter_ns'] ** 2)
    sigma_bins = max(sigma_total_ns / bin_width_ns, 1e-3)

    bins = np.arange(T).reshape(1, 1, 1, T)           # (1,1,1,T)
    centers = center_bin[..., None]                   # (H,W,R,1)
    prof = np.exp(-0.5 * ((bins - centers) / sigma_bins) ** 2)
    prof /= (prof.sum(axis=-1, keepdims=True) + _EPS)  # 正規化成單位能量
    signal = (received[..., None] * prof).sum(axis=2)  # (H,W,T) 子光線加總
    return signal.astype(np.float64)


def simulate_histogram(rc: RaycastResult, received, config, rng=None,
                       debug: bool = False, return_clean: bool = False):
    """
    產生 per-pixel ToF histogram[H, W, T] (整數 count)。

    參數:
        rc        : RaycastResult (幾何)
        received  : (H,W,R) optics 返回光子數 (per pulse, pre-SPAD)
        config    : SYSTEM_CONFIG
        rng       : np.random.RandomState;None 則由 config 種子建立
        debug     : 印英文 checkpoint 統計
        return_clean : 另回傳無 Poisson 雜訊的期望 histogram (GT/分析用)
    回傳:
        histogram : (H,W,T) int32
        (若 return_clean) expected : (H,W,T) float64 期望 count
    """
    if rng is None:
        rng = np.random.RandomState(config['random_seed'])

    T = config['T']
    N_pulses = config['laser_pulses']
    bin_width_s = config['bin_width_ns'] * 1e-9

    # --- 1. 訊號 temporal profile ---
    signal = _build_signal_volume(rc, received, config)       # (H,W,T) photons/pulse

    # --- 2. 空間光暈 blooming (line-scan,水平 PSF) ---
    sx, sy = config['psf_sigma_x_px'], config['psf_sigma_y_px']
    if sx > 0 or sy > 0:
        # 只在空間 (H,W) 模糊,時間軸 (T) 不模糊
        signal = gaussian_filter(signal, sigma=(sy, sx, 0.0), mode='constant', cval=0.0)

    # --- 3. 每脈衝每 bin 期望偵測數 λ ---
    lam_signal = signal * config['pdp'] * config['fill_factor']
    lam_ambient = config['ambient_kcps'] * 1e3 * bin_width_s   # 已偵測計數率 × bin 時間
    lam = lam_signal + lam_ambient                             # (H,W,T)

    # --- 4. Non-paralyzable dead-time 滑動視窗累積 (pile-up shadowing) ---
    dead_bins = max(1, int(round(config['dead_time_ns'] / config['bin_width_ns'])))
    cum = np.cumsum(lam, axis=-1)
    cum_excl = cum - lam                                       # Σ_{0..k-1}
    C = cum_excl.copy()
    if dead_bins < T:
        C[..., dead_bins:] -= cum_excl[..., :-dead_bins]       # 只保留近 dead_bins 個 bin 的遮蔽

    # --- 5. First-photon trigger 機率 + Geiger 飽和 ---
    p_first = (1.0 - np.exp(-lam)) * np.exp(-C)                # ≤ 1
    expected = N_pulses * p_first                              # 期望 count (未加雜訊)

    # --- 6. Poisson shot noise ---
    histogram = rng.poisson(expected).astype(np.int32)

    if debug:
        _print_spad_debug(histogram, expected, lam, rc, config, dead_bins)

    if return_clean:
        return histogram, expected
    return histogram


def _print_spad_debug(histogram, expected, lam, rc, config, dead_bins):
    """印 SPAD checkpoint 統計 (英文):飽和、pile-up、ambient 底噪。"""
    N_pulses = config['laser_pulses']
    print("[spad_model.py checkpoint] simulate_histogram")
    print(f"  N_pulses={N_pulses} dead_bins={dead_bins} "
          f"ambient_floor/bin~={config['ambient_kcps']*1e3*config['bin_width_ns']*1e-9*N_pulses:.1f} counts")
    print(f"  histogram counts: min={histogram.min()} max={histogram.max()} "
          f"(saturation cap=N_pulses={N_pulses})")
    sat_frac = 100.0 * np.mean(histogram.max(axis=-1) > 0.9 * N_pulses)
    print(f"  pixels with near-saturated peak (>0.9*N): {sat_frac:.2f}%")
    print(f"  per-pixel peak count: mean={histogram.max(axis=-1).mean():.1f}")


if __name__ == "__main__":
    # ---- Debug checkpoint: full forward model on a single-HR test scene ----
    import os
    import sys
    sys.path.insert(0, "..")
    from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir, bin_to_meter
    from simulator.scene import Scene, Background, make_box
    from simulator.geometry import raycast_scene
    from simulator.optics import compute_received_photons

    scene = Scene(name="debug_spad",
                  background=Background(z_m=SYSTEM_CONFIG['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    scene.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[0.5, 0.5, 0.5],
                       rho_specular=0.6, rho_diffuse=0.35, roughness=0.08, name="HR_cube"))

    from config import meter_to_bin

    rc = raycast_scene(scene, SYSTEM_CONFIG)
    received = compute_received_photons(rc, scene, SYSTEM_CONFIG, OPTICS_CONFIG)
    hist, expected = simulate_histogram(rc, received, SYSTEM_CONFIG, debug=True, return_clean=True)

    H, W = SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W']
    true_depth = rc.nearest_depth_map()       # (H,W) 幾何真值距離

    def _com_bin(h1d, peak, half=3):
        """以 peak 為中心 ±half bin 算質心 (CoM),抗 Poisson 抖動。"""
        a = max(0, peak - half); b = min(len(h1d), peak + half + 1)
        w = h1d[a:b]; idx = np.arange(a, b)
        return float((idx * w).sum() / (w.sum() + 1e-9))

    def _walk_report(label, y, x):
        """印 walk error:noisy argmax / clean argmax / clean CoM 對比幾何真值。"""
        true_bin = meter_to_bin(true_depth[y, x])
        n_pk = int(np.argmax(hist[y, x]))
        c_pk = int(np.argmax(expected[y, x]))
        com = _com_bin(expected[y, x], c_pk)
        walk_cm = (bin_to_meter(com) - true_depth[y, x]) * 100.0
        print(f"  {label:18s} true={true_depth[y,x]:.2f}m(bin{true_bin:.1f}) | "
              f"noisy_argmax=bin{n_pk}({bin_to_meter(n_pk):.2f}m) "
              f"clean_argmax=bin{c_pk} clean_CoM=bin{com:.1f} "
              f"=> walk={walk_cm:+.1f}cm")

    # 動態挑出「最佳雙峰」的 glare/mixed pixel:中心列中近峰與遠峰皆強者
    center_row = hist[H // 2]                  # (W, T)
    near = center_row[:, 5:25].max(axis=1)
    far = center_row[:, 30:50].max(axis=1)
    glare_x = int(np.argmax(np.minimum(near, far)))

    print("[spad_model.py walk-error diagnostic] (folded into checkpoint, persistent)")
    _walk_report("HR center (5m)", H // 2, W // 2)
    _walk_report("background (15m)", 10, 10)
    _walk_report(f"mixed/glare col{glare_x}", H // 2, glare_x)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        debug_dir = get_debug_dir("spad")

        # 三個代表性 pixel:HR 中心 / 背景 / 動態挑選的 glare/mixed 邊緣
        px = {"HR center (5m)": (H // 2, W // 2),
              "background (15m)": (10, 10),
              f"mixed/glare col{glare_x}": (H // 2, glare_x)}
        time_bins = np.arange(SYSTEM_CONFIG['T'])

        fig, axes = plt.subplots(2, 2, figsize=(13, 9))
        # 強度圖 (sum over T,log)
        im = axes[0, 0].imshow(np.log1p(hist.sum(axis=-1)), cmap="inferno")
        axes[0, 0].set_title("intensity = sum_T histogram (log)")
        fig.colorbar(im, ax=axes[0, 0], fraction=0.046, pad=0.04)
        for (y, x) in px.values():
            axes[0, 0].plot(x, y, 'c+', markersize=12)

        ax_list = [axes[0, 1], axes[1, 0], axes[1, 1]]
        for ax, (label, (y, x)) in zip(ax_list, px.items()):
            ax.bar(time_bins, hist[y, x, :], width=1.0, color='steelblue', label='noisy count')
            ax.plot(time_bins, expected[y, x, :], 'r-', lw=1.2, label='expected (clean)')
            ax.set_title(f"histogram @ {label} (i={y},j={x})")
            ax.set_xlabel(f"time bin  (bin*{SYSTEM_CONFIG['bin_width_ns']}ns -> "
                          f"{bin_to_meter(1):.3f}m/bin)")
            ax.set_ylabel("photon count")
            ax.legend(fontsize=8)
        plt.tight_layout()
        out = os.path.join(debug_dir, "debug_spad_histograms.png")
        plt.savefig(out, dpi=120, bbox_inches="tight")
        plt.close(fig)
        print(f"  saved histograms -> {out}")
    except Exception as e:
        print(f"  [warn] figure not saved: {e}")
