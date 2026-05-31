# -*- coding: utf-8 -*-
"""
config.py — LiDAR 眩光偵測與多重回波濾波模擬專案 全域參數設定

所有可調參數集中於此,禁止在各模組 hard-code 魔術數字 (CLAUDE.md §9.6)。
參數分為三大區塊:
    PHYSICAL_CONSTANTS — 物理常數 (光速等)
    SYSTEM_CONFIG      — LiDAR 系統 / 感測器 / 場景參數
    ALGORITHM_CONFIG   — 五個演算法各自的可調參數

單位約定 (CLAUDE.md §4):
    距離一律先以 bin_idx 表示,最後用 bin_to_meter() 轉公尺
    d_meter = bin_idx * bin_width_ns * 1e-9 * c / 2
"""

import os
import numpy as np

# =============================================================================
# 輸出路徑 (集中管理,各模組勿 hard-code 路徑 — CLAUDE.md §9.6)
# =============================================================================
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(PROJECT_ROOT, "results")
FIGURES_DIR = os.path.join(RESULTS_DIR, "figures")   # 論文正式圖表 (CLAUDE.md §8)
DEBUG_DIR = os.path.join(RESULTS_DIR, "debug")        # 各模組 debug checkpoint 輸出


def get_debug_dir(module_name):
    """回傳 results/debug/<module_name> 並確保存在 (debug checkpoint 用)。"""
    d = os.path.join(DEBUG_DIR, module_name)
    os.makedirs(d, exist_ok=True)
    return d


def get_figures_dir():
    """回傳 results/figures 並確保存在 (論文正式圖表用)。"""
    os.makedirs(FIGURES_DIR, exist_ok=True)
    return FIGURES_DIR


# =============================================================================
# 物理常數
# =============================================================================
PHYSICAL_CONSTANTS = {
    'c': 3e8,          # 光速 (m/s)。ToF 距離換算用,d = t * c / 2 (往返除以 2)
}

# =============================================================================
# 系統參數 (感測器 / 雷射 / SPAD / 環境 / 場景)
# =============================================================================
SYSTEM_CONFIG = {
    # --- Resolution / 影像解析度 ---
    'H': 128,                    # 垂直方向 pixel 數 (line-scan 的掃描行數)
    'W': 128,                    # 水平方向 pixel 數 (單行內的 channel 數,本專案以 32-ch SPAD line 為硬體原型)
    'T': 80,                     # 每個 histogram 的時間 bin 數 (TDC 量化深度)
    'rays_per_pixel': 4,         # 每 pixel 子光線數 (2×2 grid),用於模擬 mixed-pixel 邊緣混合

    # --- TDC / Timing / 時間量化 ---
    'bin_width_ns': 2.5,         # TDC 最小解析度 (LSB),單一時間 bin 的寬度 (ns)
    'max_range_m': 30.0,         # 最大量測距離 (m) = T * bin_width_ns * 1e-9 * c / 2
    'jitter_ns': 1.0,            # SPAD 時間抖動 (Gaussian σ),觸發時刻的隨機展寬,影響深度精度

    # --- Laser / 雷射發射 ---
    'laser_pulses': 10000,       # 每張 frame 累積的雷射脈衝數 N_pulses (histogram 累積次數)
    'laser_pulse_width_ns': 5.0, # 雷射脈衝時間寬度 FWHM (ns),決定回波在時間軸上的展寬
    'peak_photons': 1e6,         # 中心 pixel 的峰值光子數 (能量標定基準)
    'beam_divergence_deg': 0.1,  # 光束發散角 (度),決定遠距離光點橫向擴張
    'gaussian_sigma_normalized': 0.675,  # DOE 高斯能量分布 σ。σ=0.675 → 中央/邊緣 intensity ≈ 3:1 (exp(0.5/σ²)=3)

    # --- SPAD / 感測器物理 ---
    'dead_time_ns': 20.0,        # non-paralyzable 死區時間 (ns)。觸發後此期間 detector 被遮蔽 → pile-up 根因
    'pdp': 0.05,                 # Photon Detection Probability,單光子被偵測到的機率
    'fill_factor': 0.3,          # 填充因子 FF,SPAD 主動感光面積佔比
    # 空間光暈 (line-scan blooming):強回波經光學/感測器串擾向鄰近 pixel 擴散
    'psf_sigma_x_px': 1.5,       # 水平方向 blooming PSF sigma (pixels),line-scan 主要在水平展開
    'psf_sigma_y_px': 0.0,       # 垂直方向 (各掃描行獨立,故為 0)

    # --- Ambient / 環境光 ---
    'ambient_kcps': 3000.0,      # 背景光觸發率 (kilo-counts per second),整張共用的環境光雜訊強度

    # --- Scene / 場景幾何 ---
    'background_z_m': 28.0,      # 預設背景牆距離 (m)。放近 max_range(30m)以用滿 80 個 time bin(15m 只用一半)
    'fov_x_deg': 10.0,           # 水平總視場角 (度) = 左右各 ±5°。窄 FOV:背景 15/cos(θ) 變化僅 ~6cm → 無同心圓
    'fov_y_deg': 10.0,           # 垂直總視場角 (度) = ±5°

    # --- Reproducibility / 可重現性 ---
    'random_seed': 42,           # 全域亂數種子,所有隨機過程用 np.random.RandomState(seed) (CLAUDE.md §9.7)
}

# =============================================================================
# 演算法參數 (五個演算法各自的可調參數)
# =============================================================================
ALGORITHM_CONFIG = {
    # --- OURS: Adaptive Glare Detection + Multi-Echo (主角) ---
    'ours': {
        'K_sig': 1.5,            # noise floor 倍率 (原 spec 4.0;校正後降為 1.5 以偵測到較弱背景次峰,見 tools/inspect_ours.py)
        'cm_size': 5,            # Center-of-Mass 滑動視窗大小 (bins),Top-2 peak search 的積分窗寬
        'delta_T_bins': 2,       # 空間相關容差 (bins),~0.75m,判斷鄰居是否打在同一物體
        'zone_short_max_m': 10.0,# Stage 2 距離分區:近區上界 (m),< 此值用 I_sat = N_pulses >> 2
        'zone_mid_max_m': 20.0,  # Stage 2 距離分區:中區上界 (m),< 此值用 >> 4,>= 用 >> 6
    },

    # --- B2: OS-CFAR (classic adaptive detection) ---
    'oscfar': {
        'N_train': 16,          # 訓練單元數 (參考窗,取 2 的冪),估計局部雜訊水平
        'N_guard': 2,           # 保護單元數,CUT 兩側排除以免目標能量洩漏進參考窗
        'k_idx': 12,            # 序統計量階數 (3N/4),排序後取第 k 個值當雜訊估計 Z
        'alpha': 4.0,           # 門檻倍率,threshold = alpha * Z (初始,後續 ROC sweep 調整)
    },

    # --- B3: UDF (Xie 2025) point-cloud post-processing ---
    'udf': {
        'I_thr_ratio': 0.05,        # intensity 門檻 = 5% of max intensity (場景間自適應),移除 veiling noise
        'msac_inlier_thr_m': 0.05,  # MSAC 平面擬合 inlier 距離門檻 (m)
        'ellipse_sigma_mult': 2.5,  # 自適應誤差橢圓大小 (× 局部密度 σ),移除 blooming 外點
        'knn_neighbors': 20,        # k-NN 鄰域點數,局部平面擬合用
        'msac_iterations': 50,      # MSAC 迭代次數 K (FLOPs 主導項)
    },

    # --- B4: PointNet-based DL post-processing ---
    'b4_pointnet': {
        'hidden_dim': 256,      # 共享 MLP 隱藏層維度
        'lr': 1e-3,             # Adam learning rate
        'epochs': 50,           # 訓練 epoch 數 (50-100)
        'batch_size': 16,       # batch 大小
        # 訓練 / 驗證 / 測試 場景數 (測試集必須是 OURS 從沒看過的) — CLAUDE.md §5.5
        'n_train_scenes': 5000,
        'n_val_scenes': 500,
        'n_test_scenes': 1500,
    },
}

# =============================================================================
# 光學參數 (反射散射模型,optics.py 使用)
# =============================================================================
# 反射模型 (CLAUDE.md §6.1 step 3):
#   P_received = (rho_spec * spec_factor + rho_diff * cos θ) * geometric_term
#   spec_factor    = (cos θ)^specular_shininess   鏡面反射波瓣
#   geometric_term = peak_photons * beam_weight * (R_ref / R)^2   LiDAR 1/R² 衰減
OPTICS_CONFIG = {
    'specular_shininess': 50.0,   # 鏡面波瓣指數 n,(cosθ)^n。n 越大波瓣越窄 (越接近理想鏡面/正向才強)
    'optics_constant': 0.01,      # 整體光學校正常數 C_opt。經 §6.2 校正 (背景 28m 為主要 Lambertian 參考):28m walk≈-3cm (Tontini 1-3cm)、峰值≫ambient 全畫面可靠;近距 HR 重度飽和→強 glare (真實 1/R² 動態範圍)。見 tools/calibrate_optics.py
    'reference_distance_m': 1.0,  # 1/R² 的參考距離 R_ref (m),R 以此正規化避免數值過大/過小
}


# =============================================================================
# 衍生參數與單位換算 helper
# =============================================================================
def bin_to_meter(bin_idx, config=SYSTEM_CONFIG):
    """
    將時間 bin index 轉換為距離 (公尺)。

    d_meter = bin_idx * bin_width_ns * 1e-9 * c / 2
    (光往返一趟,故除以 2)

    參數:
        bin_idx : int 或 np.ndarray,時間 bin 索引
    回傳:
        距離 (m),型別同 bin_idx
    """
    c = PHYSICAL_CONSTANTS['c']
    bin_width_ns = config['bin_width_ns']
    return bin_idx * bin_width_ns * 1e-9 * c / 2.0


def meter_to_bin(distance_m, config=SYSTEM_CONFIG):
    """
    將距離 (公尺) 轉換為 (浮點) 時間 bin index,bin_to_meter 的逆運算。
    回傳浮點 bin,呼叫端視需要自行 round / floor 成整數。
    """
    c = PHYSICAL_CONSTANTS['c']
    bin_width_ns = config['bin_width_ns']
    return distance_m / (bin_width_ns * 1e-9 * c / 2.0)


def get_max_range_m(config=SYSTEM_CONFIG):
    """由 T 與 bin_width 推算理論最大量測距離 (m),供 sanity check。"""
    return bin_to_meter(config['T'], config)


def make_rng(config=SYSTEM_CONFIG):
    """建立可重現的亂數產生器 (CLAUDE.md §9.7),所有隨機過程統一從此取得。"""
    return np.random.RandomState(config['random_seed'])


# 模組載入時做一次一致性檢查:config 的 max_range_m 應與 T*bin_width 推算值相符
_derived_max_range = get_max_range_m()
assert abs(_derived_max_range - SYSTEM_CONFIG['max_range_m']) < 1e-6, (
    f"max_range_m ({SYSTEM_CONFIG['max_range_m']}) 與 T*bin_width 推算值 "
    f"({_derived_max_range}) 不一致,請檢查 T / bin_width_ns / max_range_m。"
)
