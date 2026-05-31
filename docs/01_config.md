# 01 — config.py（全域參數）

> 所有可調參數集中於此，禁止各模組 hard-code 魔術數字。三大區塊 + 衍生 helper。

## 系統參數 SYSTEM_CONFIG

| 參數 | 預設 | 物理意義 |
|---|---|---|
| `H`, `W` | 128, 128 | 垂直 / 水平 pixel 數（128×128 line-scan） |
| `T` | 80 | 每 histogram 時間 bin 數 |
| `rays_per_pixel` | 4 | 每 pixel 子光線（2×2，處理混合像素） |
| `bin_width_ns` | 2.5 | TDC LSB（→ 0.375 m/bin） |
| `max_range_m` | 30.0 | = T × bin_width × c/2 |
| `jitter_ns` | 1.0 | SPAD 時間抖動（Gaussian σ） |
| `laser_pulses` | 10000 | 每 frame 累積脈衝數 N_pulses |
| `laser_pulse_width_ns` | 5.0 | 脈衝寬 FWHM |
| `peak_photons` | 1e6 | 中央 pixel 峰值光子（能量基準） |
| `gaussian_sigma_normalized` | 0.675 | 水平 1D 高斯光束 σ（中央/邊緣 intensity = 3:1） |
| `dead_time_ns` | 20.0 | non-paralyzable 死區（→ 8 bin） |
| `pdp` | 0.05 | 光子偵測機率（元件常數） |
| `fill_factor` | 0.3 | 填充因子 FF |
| `psf_sigma_x_px` | 1.5 | 水平 blooming PSF σ（line-scan） |
| `psf_sigma_y_px` | 0.0 | 垂直 blooming（各行獨立 → 0） |
| `ambient_kcps` | 3000 | 環境光（已偵測計數率，kcps） |
| `background_z_m` | 28.0 | 背景牆距離（近 max_range 用滿 80 bin） |
| `fov_x_deg`, `fov_y_deg` | 10, 10 | 總視場角（左右各 ±5°） |
| `random_seed` | 42 | 全域亂數種子（可重現） |

## 光學參數 OPTICS_CONFIG

| 參數 | 預設 | 意義 |
|---|---|---|
| `specular_shininess` | 50 | （舊 Phong 用，現以 Cook-Torrance roughness 為主） |
| `optics_constant` | 0.01 | 整體光學校正常數 C_opt（§6.2 校正:背景 28m Lambertian walk≈−3cm） |
| `reference_distance_m` | 1.0 | 1/R² 參考距離 R_ref |

## 演算法參數 ALGORITHM_CONFIG
`ours`（K_sig=4, cm_size=5, delta_T=2, zone 10/20m）、`oscfar`（N_train=16, N_guard=2, k_idx=12, alpha=4）、`udf`、`b4_pointnet`。

## 衍生 helper
- `bin_to_meter(bin)` / `meter_to_bin(m)`：`d = bin × bin_width_ns × 1e-9 × c/2`
- `get_max_range_m()`、`make_rng()`（可重現亂數）
- `get_debug_dir(module)` / `get_figures_dir()`：輸出路徑集中管理
- 模組載入時 assert `max_range_m` 與 `T×bin_width` 一致
