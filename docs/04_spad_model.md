# 04 — spad_model.py（SPAD 物理引擎）★ 專業度關鍵

把 optics 的「每脈衝返回光子數」轉成真實 per-pixel ToF histogram。
**pile-up / blooming / 飽和 在此成形。** 對應 CLAUDE.md §6.2 的專業度三點。

## 處理鏈與公式

**1. 訊號 temporal profile**：每子光線返回光子依 t_hit 散布為高斯，子光線加總成 `signal[H,W,T]`。
時間展寬 σ = √((pulse_FWHM/2.355)² + jitter²)（≈0.94 bin）。

**2. 空間光暈 blooming + veiling（line-scan,只繞 HR 物體）**：眩光只由 **HR 物體（ρ>0.7,`hr_mask`,與 GT 共用 `hr_pixel_mask`）** 產生 —— 亮但正常的近物體（如 8m 人體柱）**不**暈。兩層:
- **Blooming**:intensity-gated（signal-peak > `bloom_threshold`=30 才暈）+ energy-shell（亮源暈更廣,σ 分層放大）+ HR-gated。同深度橫向擴散（σ_x=1.5、σ_y=0），形成 ~6px halo。
- **Veiling（🆕 Xie 2025 §2.2.1）**:HR blooming halo **外緣的 4px 薄環帶**（形態學 x-only `binary_dilation`,距 HR 邊界 `[guard, guard+band)=[5,9)`px）。內側 5px 免疫（OURS 照常撈背景）。環帶內每像素疊一 **range-anomalous 鬼影**:位移疊加保留完整振幅 + **forward 時間延遲 ∝ 離邊距**（`veil_delay_per_px`）+ **per-pixel 隨機 jitter**（`veil_jitter_bins`）→ 鬼影深度**散在 5–18m**（非黏物體深度）。環帶「內1（3-echo:bg+bloom+veil）+外3（2-echo:bg+veil）」→ ~75% 可被 B3 幾何清除。GT 標籤 `is_veil_affected`。

**3. 每脈衝每 bin 期望偵測數 λ**：

    λ_signal = signal · PDP · FF
    λ_ambient = ambient_kcps · 1e3 · bin_width_s     # ambient 視為「已偵測」計數率
    λ = λ_signal + λ_ambient

**4. Non-paralyzable dead-time（pile-up shadowing）**：dead_bins = round(20ns/2.5ns)=8。
以滑動視窗累積近似（觸發後僅遮蔽 dead_bins，之後 detector 恢復）：

    C_k = Σ_{j = k−dead_bins}^{k−1} λ_j      （用 cumsum 向量化）

**5. First-photon trigger + Geiger 飽和**：

    P_first(k) = (1 − exp(−λ_k)) · exp(−C_k)    ≤ 1   （每脈衝每 bin）
    expected_counts(k) = N_pulses · P_first(k)         （≤ N_pulses，飽和上限）

**6. Poisson shot noise**：`histogram = Poisson(expected_counts)`（整數 count，用 config 種子）。

> 物理意義：強回波早期 bin 把後續觸發機會「吃掉」→ 偵測落在**上升緣**→ 測得峰值偏早 = walk error / pile-up。每脈衝最多一次觸發（Geiger）→ count ≤ N_pulses 飽和。

## 對應 §6.2 專業度三點
1. **Trigger probability 而非光子線性疊加** → first-photon `(1−e^{−λ})·e^{−C}`（inhomogeneous Poisson）
2. **Non-paralyzable dead-time** → 滑動視窗遮蔽，造成 pile-up
3. **反射散射** → 已在 optics（+此處 temporal 展寬、blooming、ambient）

## 驗證（永久固化於 checkpoint）

![histograms](../results/debug/spad/debug_spad_histograms.png)

（optics_constant=0.01、背景 28m 校正後）

| pixel | 現象 | walk（clean CoM vs 幾何真值） |
|---|---|---|
| 背景 28m（弱 Lambertian） | 正常回波 | **≈ −3cm** ✅ 達標 1–3cm |
| HR 中心 5m | pile-up | 大負值（近距重度飽和，naive B1 失敗證據） |
| mixed/glare 邊緣 | blooming 鬼影 | 近距鬼影峰(強) + 真背景峰(弱) 雙峰，naive 報 ~5m（真值 28m）← OURS 主戰場 |

飽和上限 = N_pulses；count ≤ 10000 驗證通過。walk 隨距離/反射率變化（近物 1/R² 變亮→pile-up 加劇），校正細節見 `tools/calibrate_optics.py`。pytest:`tests/test_spad_model.py`。

## 單位約定
- `ambient_kcps` 視為**已偵測**計數率（不再乘 PDP）；signal 才乘 PDP×FF。

## 待辦
- blooming PSF 的 15–20cm 橫向延伸（§6.2）量化驗證（待 evaluation/metrics 的 Blooming Width）。
- ✅ `optics_constant` 已校正為 0.01（背景 28m 為主要 Lambertian 參考）。
