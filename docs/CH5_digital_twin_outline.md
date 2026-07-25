# 第五章 大綱（完整版）— 高保真數位孿生平台

> 目標：完整介紹我們的 digital twin（模擬平台本身），**不談演算法比較結果**（benchmark 移到 Ch.6）。
> 約 15 頁、14 張圖（多圖少字，呼應 advisor #7）。
> 圖類型：**A** 架構/方塊圖、**B** 光路/幾何示意、**C** 時序/波形示意 → draw.io；**D** 資料圖 → Python matplotlib。（見記憶 paper-figure-drawio-style / thesis-figures-drawio-only）
> **表 5.1 所有數字一律從 live `config.py` 生成，不得照 CLAUDE.md 範例或記憶**（已知舊值：bg 15→實際 28、ambient 3000→實際 4200）。

**本章定案（2026-07-24）**
- dead-time = **20 ns**（不改、不重跑；表 5.1 就寫 20 ns）。
- benchmark（S1–S6 量化比較）→ **Ch.6**；本章只做「平台 + 保真度驗證」。
- 「修正後最終深度圖」（教授要的成像圖，非紅點遮罩）＝演算法輸出 → **Ch.6**（工具已存在：`evaluation/plots.py:plot_depth_map_comparison`，畫真實深度圖 viridis；做 before/after B1 vs OURS、拿掉紅色 glare_flag 疊層）。
- 實機「往後偏移」sim-to-real 落差 → **5.9 只輕帶一句 + future work**（成因未明，不深究）。

---

## 5.1　動機與設計準則（1 頁，圖 0＝無獨立圖，用文字＋條列）

**目標**：為何需要數位孿生，並立三條設計準則（本章其餘各節都回扣這三條）。

- 實機限制（呼應 3.4）：雷射功率/眼安限制、**無 ground truth**、無法受控地掃遍多情境（不同距離/反射率/環境光/幾何）。
- 三條設計準則：
  1. **第一性原理**：由光子通量 → 觸發機率**生成直方圖**，而非在乾淨深度圖上疊高斯雜訊。
  2. **錨定外部基準**：參數校準對齊**文獻 + 實機物理量測**（walk 1–3 cm、實機 count/depth），**不對齊「演算法表現好」**。
  3. **可否證**：模型必須能產生**對本演算法不利**的情境（否則是自我實現的模擬）。
- ⚠️ 口委必問：「你怎麼知道模擬不是為了讓自己演算法好看而調的?」→ 準則 2、3 就是答案，5.7 用實機對照 + bloom-check 兌現。

---

## 5.2　平台架構與 forward model（1.5 頁，圖 5.1 主圖）

**目標**：五段管線總覽 + 全域參數表。

- 五段管線（輸入→輸出、對應物理量、對應 repo 模組）：
  1. **場景定義** `simulator/scene.py`：物件列表（type/pos/size/ρ）+ 背景牆。
  2. **幾何光線追蹤** `simulator/geometry.py`：解析求交 → `t_hit, normal, material_id`（每 pixel 2×2 子光線）。
  3. **反射光學** `simulator/optics.py`：入射能量 → 每回波 received photons（三通道）。
  4. **SPAD 物理** `simulator/spad_model.py`：photons → 觸發機率 → 每脈衝事件 → 累積。
  5. **直方圖 + GT** `simulator/histogram.py` / `ground_truth.py`：`histogram[H,W,T]` + `GroundTruth`。
- **表 5.1 系統參數**（從 config.py；當前值）：
  | 類別 | 參數 | 值 |
  |---|---|---|
  | 解析度 | H×W / T / rays_per_pixel | 128×128 / 80 bins / 4 (2×2) |
  | TDC | bin_width / max_range / (bin→m) | 2.5 ns / 30 m / 0.375 m·bin⁻¹ |
  | | jitter | 1.0 ns |
  | 雷射 | N_pulses / pulse FWHM / peak_photons | 10000 / 5.0 ns / 1×10⁶ |
  | | beam | **uniform**（beam_uniform=True） |
  | SPAD | dead-time / PDP / fill factor | **20 ns** / 0.01 / 0.3 |
  | 環境 | ambient_kcps | **4200**（28 m 牆對比 SNR=4） |
  | 場景 | background_z / FOV | 28 m / 10°×10° |
  | 光學 | optics_constant / specular_scale / retro_scale | 0.047 / 1.0 / 0.11 |
  - 註：模擬解析度 128×128；實機原型為 **32 通道 SPAD 線掃**（W=128 是模擬的通道數泛化）。在文中說明 sim↔hw 的解析度對應。
- **圖 5.1**（A，draw.io，⭐主圖）：五段 forward-model 管線方塊圖（scene→geometry→optics→SPAD→histogram/GT），標每段 I/O 與物理量。對應 repo 待畫清單 `stage1_forward_chain`。

---

## 5.3　場景建模與發射端幾何（2 頁，圖 5.2–5.3）

**目標**：座標系、內參、物件/材質、子光線、線形光束。

- 座標系與**針孔內參**（由 FOV 推導 fx, fy, cx, cy）；`geometry.py:unproject` / `plane_range`。
- 物件型別：**plane / box / cylinder / disk（圓·橢圓）**（`scene.py`；含平面內 roll，用於橫向解析度場景）。
- 材質參數：`ρ_spec, ρ_diff, roughness(m), ρ_retro`；`is_hr = ρ>0.7`（含 retro）。
- **每 pixel 2×2 子光線**：混合像素（前景+背景各佔部分子光線）的關鍵；附解析求交公式（平面/方塊/圓柱）。
- **線形光束**：水平能量分布（目前 beam_uniform=True，均勻；說明高斯 DOE 選項 `gaussian_sigma_normalized` 與為何本平台選 uniform——讓 HR halo 全 row 等亮、不被 dim-edge 干擾）。
- **圖 5.2**（B，draw.io）：座標系 + 光線追蹤示意（相機→FOV 錐→物件求交→t_hit/normal）。
- **圖 5.3**（B，draw.io）：子光線與混合像素成因（一 pixel 的 2×2 子光線打到前景 box 邊緣 + 背景牆 → 兩層回波）。對應待畫 `scenes_topdown_schematic` 系列可共用素材。

---

## 5.4　反射光學模型（2.5 頁，圖 5.4–5.5）★專業度關鍵

**目標**：三通道反射模型，逐一給物理與公式。`simulator/optics.py`。

總式：`received = (diffuse + specular)·geometric_term + retro_channel`

1. **Lambertian 漫反射**（能量守恆）：`diffuse = (ρ_diff/π)·cosθ`。強調 **1/π 正規化**（2026-06-15 修正，之前少了 → 背景牆偏亮 π 倍，連帶重校 optics_constant 0.01→0.047）。
2. **Cook-Torrance 鏡面**：`specular = (D·G·F)/(4·cosθ_i·cosθ_o)`
   - D＝**Beckmann**（roughness m）、G＝**Smith**、F＝**Schlick–Fresnel**（F0）。
   - 物理重點：**低 m + 近垂直時 D 暴增 → 鏡面尖峰 → 眩光的物理來源**。
3. **獨立回反射（retro）通道**：`retro = ρ_retro·f_obs(α)·f_ent(β)·geometric_term`，`f_obs=exp(-(α/α0)²)`、β 到 `retro_beta_max=40°` 才掉。
   - 為何需要它：**純鏡面在偏離法線後迅速崩塌**，無法解釋交通標誌大入射角仍強反射；retro 是「往光源方向回」的獨立機制。同軸近似 baseline=0→f_obs=1，用 `retro_scale=0.11` 吸收非同軸損失（face-on HR retro 佔比 93%→60%）。
4. **幾何項**：`geometric = peak_photons·beam_weight·(R_ref/R)²`（LiDAR 1/R² 衰減，R_ref=1 m）。
- **驗證掛鉤**：`optics.py:validate_optics()` 全斷言 PASS（頭號斷言：θ=10° retro 仍 glare、specular 已死）→ 5.7 引用。
- **圖 5.4**（D，Python）：三通道 BRDF 角度掃描（log 軸，多條 roughness）。來源：`tools/show_brdf_roughness.py`（m∈{0.04..0.8} 材質標示 + specular lobe + SPAD count + pile-up dip）。
- **圖 5.5**（D，Python）：HR 物體 vs 背景牆的**強度分解**（漫射/鏡面/回反射佔比堆疊）。來源：`tools/show_optics_channels.py` / `compare_normal_vs_hr.py`。

---

## 5.5　SPAD 接收端物理（3 頁，圖 5.6–5.8）★最需嚴謹

**目標**：從 photons 到直方圖的完整統計鏈。`simulator/spad_model.py`。口委最愛攻擊點，公式要站得住。

1. **時間展寬**：回波時間 = 雷射脈衝寬（5 ns FWHM）⊕ SPAD jitter（Gaussian σ from `jitter_ns=1.0`），高斯卷積。
2. **期望偵測率**：`λ_k = intensity_at_bin_k · PDP · FF · bin_width (+ ambient)`（PDP=0.01, FF=0.3）。
3. **觸發機率（非齊次 Poisson，first-photon + 死區窗）**：`P(k) = (1 − e^{−λ_k}) · e^{−C_k}`，其中 **`C_k = Σ_{j∈死區窗} λ_j`（只累加 k 之前 dead_bins 個 bin，非全部歷史）**。`expected = N_pulses·P(k)`，再取 Poisson。對應 `spad_model.py:143`；比純 first-photon（對全歷史求和）更貼近 non-paralyzable active quenching（一個死區窗後可再觸發）。⚠️ 修正 2026-07-24：舊版誤寫成對全歷史求和。
4. **非可癱瘓死區下的多次觸發**：`dead_time_ns=20`；配合實機 **active quenching**（一個 dead-time 窗內至多一次、之後可再觸發）→ **pile-up**（早 bin 高估、晚 bin 低估）的根因。
5. **Geiger 飽和**：每脈衝每死區窗至多一次觸發 → count 上限（近 HR 物體飽和）。
6. **空間光暈（blooming）**：`HR-gated`（只有 ρ>0.7 的 HR 物體是 bloom 源，`hr_pixel_mask`）+ `intensity-gated`（peak signal > `bloom_threshold_photons=30`）；橫向 PSF `psf_sigma_x_px=1.5`、`psf_sigma_y_px=0`（線掃只在 x 擴散）。說明**為何只繞 HR 物體**（材質 gate，非強度 gate → 暗的遠 HR 仍 bloom、亮的近 normal 不 bloom）。
- **就近驗證 callout**：single-target Lambertian walk 落在 1–3 cm（Tontini），別等到 5.7 才講。
- **圖 5.6**（A，draw.io）：SPAD 處理鏈方塊圖（photons→λ_k→trigger→dead-time→Geiger→accumulate）。
- **圖 5.7**（C，draw.io/Python）：死區與觸發機率示意（多次觸發 + `exp(−ΣλΔt)` 陰影 + dead-time 窗）。
- **圖 5.8**（C，draw.io/Python）：blooming 橫向 PSF 示意（HR 源 → x 方向擴散、y 不動）。

---

## 5.6　Ground truth 與分層資訊（1 頁，圖 5.9）

**目標**：純幾何真值，與感測器雜訊**完全解耦**（評估可信的前提）。`simulator/ground_truth.py`。

- `true_distance`（取前景）、`layer_distances[H,W,2]`（混合像素前/背景層，供 **background recall** 指標）、`surface_normal`、`object_id`。
- 材質 GT：`true_reflectivity`、`is_hr`；評估 GT：`is_glare_affected`（HR PSF 影響區）、`hr_pixel_mask`（GT 與渲染共用同一 gate）。
- **核心論述**：GT 由解析幾何直接得出、**不經過 SPAD 那條雜訊鏈** → 「量誤差」與「造誤差」互相獨立 → 評估才有意義。
- **圖 5.9**（D，Python）：一個場景的 GT 分層（true_distance / object_id / is_glare_affected / layer 背景），四小panel。

---

## 5.7　參數校準與保真度驗證（2.5 頁，圖 5.10–5.12）★可信度核心

**目標**：把「模擬像真的」講成完整的驗證，而不只是一句 bloom check。

- **校準流程**：
  - `optics_constant=0.047` 如何錨定 → 28 m 牆 walk ~+2.9 cm 對齊文獻 1–3 cm（`tools/calibrate_optics.py`）。
  - `ambient_kcps=4200` 如何設 → 28 m 牆對比 **SNR=signal/floor=4**（明訂標準）。
- **⭐ 實機對照（sim-to-real，2.889 m）**：因實機只能取「每 pixel total count + depth」（無時間直方圖），對照改為**空間分布 + 統計**：
  - count map real vs sim（同色階）+ 整幀 per-pixel count 分布直方 → 驗 optics_constant + SPAD 飽和**量級**。
  - depth map real vs sim + depth 誤差分布（對 2.889 m）→ 驗 pile-up/walk **測距**。
  - 小表：mean count / count spread / mean depth / depth std / walk error 的 real vs sim。
- **bloom check（同一 GT 下 normal vs HR）**：`tools/compare_normal_vs_hr.py` → 證明模擬器**只在 HR 情況**產生光暈/鬼影,正常物體不會 → 「眩光不是模擬器亂加的」。關鍵數字：pre-SPAD 光強 HR≈normal 的 ~10×,但 SPAD 飽和後 count 只剩 ~1.5×。
- **BRDF 角度依存驗證**：引 `validate_optics()` 斷言。
- **環境光退化趨勢**：ambient sweep 下直方圖底噪上升、SNR 下降符合 SPAD 文獻（`evaluation/sweeps.py --ambient`）。
- **⭐ 誠實揭露**：先前曾納入一個**缺第一性原理依據的 veiling 散射層**,因無法從 trigger-probability+optics 推導而**移除**（commit `ecd4acd`；`tools/verify_veiling_removed.py`）。主動寫是加分。
- **圖 5.10**（D，Python，NEW，需實機資料）：sim vs real @2.889 m（count map + depth + 分布）。← 等使用者資料。
- **圖 5.11**（D，Python）：normal vs HR 成像對照（bloom check），`compare_normal_vs_hr.py`。
- **圖 5.12**（D，Python）：ambient 掃描下直方圖退化。

---

## 5.8　測試場景與資料集（1.5 頁，圖 5.13–5.14）

**目標**：S1–S6 設計意圖 + B4 結構化資料集。（**量化結果不在此，在 Ch.6**）

- **表 5.2 S1–S6**：設計意圖與配置。
  - S1 flat（健全）、S2 單 HR@≈4.75 m（主場）、S3 多物（HR 標誌 + normal 人柱 + HR 圓柱）、S4 ambient sweep、S5 橫向 stripe d_min（含平面內 roll 0/30/60/90）、S6 前後堆疊 ΔR。
- **結構化資料集（供 B4）**：`training/scene_factory.py`（**12 類 T0–T11**，每類強制不變量）+ `training/dataset.py`；正式集 **7703 張**（train/val/test = 5502/1100/1101）；`.npz` 存 histogram（超集）+ GT，多重回波點雲 derive 不存。
- **圖 5.13**（B，draw.io）：六場景俯視示意（六格）。對應待畫 `scenes_topdown_schematic`。
- **圖 5.14**（D，Python）：GT 深度圖 montage（六場景）。**色階/範圍要與 Ch.6 修正後深度圖一致**,便於 GT↔修正後對照。

---

## 5.9　平台適用範圍與效度威脅（1 頁，無獨立圖）

**目標**：只談平台本身，誠實界定邊界。

- 已建模：pile-up、blooming、三通道反射、ambient、混合像素。
- **刻意未建模**：大氣散射、多次反射（inter-reflection）、溫度漂移、光學鏡組內部反射。
- **sim-to-real 已知落差（輕帶）**：實機在 HR 物體上觀察到的偏移方向與模擬預測不完全一致 → 暗示接收端仍有未建模機制 → **列為 future work（成因未明，不深究）**。
- 收束：本平台定位＝**演算法的受控比較環境**,非取代實機驗證。

---

## 圖清單總表（14 張）

| 圖 | 標題 | 類型 | 工具/來源 | 狀態 |
|---|---|---|---|---|
| 5.1 | Forward-model 五段管線 | A draw.io | 待畫（stage1_forward_chain） | 🔴 |
| 5.2 | 座標系與光線追蹤 | B draw.io | 待畫 | 🔴 |
| 5.3 | 子光線與混合像素 | B draw.io | 待畫 | 🔴 |
| 5.4 | 三通道 BRDF 角度掃描 | D Python | show_brdf_roughness.py | 🟡 改 |
| 5.5 | HR vs 牆 強度分解 | D Python | show_optics_channels.py / compare_normal_vs_hr.py | 🟡 改 |
| 5.6 | SPAD 處理鏈方塊圖 | A draw.io | 待畫 | 🔴 |
| 5.7 | 死區與觸發機率 | C | 待畫/Python | 🔴 |
| 5.8 | blooming 橫向 PSF | C | 待畫/Python | 🔴 |
| 5.9 | GT 分層 | D Python | 待寫小工具 | 🔴 |
| 5.10 | sim vs real @2.889 m | D Python | **NEW，需實機資料** | 🔴 阻塞 |
| 5.11 | normal vs HR bloom check | D Python | compare_normal_vs_hr.py | 🟢 有 |
| 5.12 | ambient 直方圖退化 | D Python | sweeps.py --ambient | 🟡 改 |
| 5.13 | 六場景俯視 | B draw.io | 待畫（scenes_topdown_schematic） | 🔴 |
| 5.14 | GT 深度 montage | D Python | 待寫小工具 | 🔴 |

> 撰寫順序建議：先寫文字定稿（5.1→5.9），圖的 draw.io prompt / Python 腳本等對應節內文定稿後再一起產（避免圖文漂移）。
