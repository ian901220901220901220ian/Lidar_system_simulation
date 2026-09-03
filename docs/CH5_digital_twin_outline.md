# 第五章 大綱（完整版）— 高保真數位孿生平台

> ⚠️ **§5.7 與 §5.9 已於 2026-08-11 依實機校正全面改寫**(其餘各節仍為 2026-07-24 版)。
> 原始校正記錄見 `docs/CALIBRATION_LOG.md` —— 其**正文寫於 08-06,檔尾附錄 A 為 08-09~08-11 的
> 修正,兩者衝突處一律以附錄 A 為準**。
> 圖 5.10 已解除阻塞(實機資料已取得)。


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

## 5.7　參數校準與實機保真度驗證（3.5 頁，圖 5.10–5.12）★可信度核心

> **本節於 2026-08-11 依實機校正全面改寫。** 原始記錄:`docs/CALIBRATION_LOG.md`
> —— 正文寫於 08-06,**檔尾附錄 A 為 08-09~08-11 的修正,衝突處以附錄 A 為準**。

**目標**:把「模擬像真的」講成一條完整的驗證鏈,而且**主動交代模型被實機推翻的地方**。
被推翻卻誠實記錄,比一開始就對更有說服力。

### 5.7.1　先驗校準（實機資料之前）
- `optics_constant = 0.047` 錨定 → 28 m 牆 walk ≈ +2.9 cm,對齊文獻 1–3 cm(`tools/calibrate_optics.py`)
- `ambient_kcps = 4200` 設定準則 → 28 m 牆對比 **SNR = signal/floor = 4**
- BRDF 角度依存:`validate_optics()` 的斷言(θ=10° 時 retro 仍在、specular 已死)

### 5.7.2　實機量測設置
- 目標 **5.1 × 10.86 cm @ 2.889 m**,白屏 @ 4.547 m,32×32 SPAD
  - ⚠️ **深度讀出量化為 8 bins = 3.0 m**(步階 0.375 m);2.889/0.375 = 7.70 → 8。
    正文用物理距離 **2.889 m**,括號註明量化值 —— 順帶示範 TDC 量化效應
- 三材質同尺寸同位置:**消光黑 / 白 / 反光貼條**
- ⚠️ **本批資料只能約束 PSF 的幾何,不能約束光度鏈**(無 per-pixel count、無 N_pulses、
  無環境光實測、無暗場)→ 反射率一律用參考值,不擬合

### 5.7.3　深度圖無損還原（方法本身值得寫）
MATLAB `jet(256)`、`clim [0,25] bins` 的最近鄰渲染 → 每格精確還原成整數 bin(殘差 ≤4/255)。
**角度尺度自行推導、不依賴 Excel 記載**:黑色目標垂直零展延 → 19 列 = 真實角高
→ IFOV 1.9059 mrad/px。交叉驗證:還原背景 12 bins = 4.500 m,對上實測白屏 4.547 m ✓

### 5.7.4　⭐ 三個被實機推翻的假設
| 原假設 | 實機證據 | 結論 |
|---|---|---|
| 只有高反射物體會暈開(材質 gate) | 消光黑也暈開 1.54 px | ρ=0.7 的懸崖做不出實測的**連續斜坡** |
| 強度分層 shells | 分層倍率上限 3×,實測白/黑 = **4.25×** | 分層無法涵蓋實測動態範圍 |
| 垂直不暈(σy = 0) | 實測垂直確有展延 | σy 必須 > 0 |

→ 三者一起收斂到**單一固定高斯透鏡 PSF**:σx = 6.97 px、σy = 1.39 px,**整幀卷積、不 gate、不分層**。
**halo 隨亮度變寬是自然湧現的**(亮源有更多 PSF 尾巴壓過背景回波),不需要額外機制。

### 5.7.5　⭐ HR 的亮度不是來自 retro 通道
`roughness = 0.05` 讓 Cook-Torrance 鏡面尖峰在正對入射時暴衝 ——
**即使把 `rho_retro` 歸零,HR 仍比消光黑亮 21 倍**。亮度來自一個不該存在的鏡面尖峰。
反光膜表面是霧面覆膜,不是鏡面 → `roughness` 改 **0.30**。

通道分解(θ=0、主 config 的 HR_SIGN、含 `retro_scale = 0.11`,每單位幾何項):

| roughness | specular | retro | diffuse | **specular 佔比** | **retro 佔比** |
|---|---|---|---|---|---|
| 0.08(舊) | 0.4974 | 0.8800 | 0.1070 | **33.5 %** | 59.3 % |
| **0.30(新)** | 0.0354 | 0.8800 | 0.1070 | **3.5 %** | **86.1 %** |

→ 改了之後 **retro 才真正成為主導機制**,物理上才對。(出處:主 config,commit `188570c`)

### 5.7.6　留出驗證（本節可信度的核心）
- **擬合只用**:三材質 count 比 1:4:12 + **黑/白**的 halo 寬度
- **HR 完全不參與擬合**,作為預測測試
- 結果:count 比 1:4.0:12.0 ✓、halo 1.54/6.54 px ✓、
  **HR 預測 9.04 px 落在實測 6.0–≥9.1 px 區間內** ✓

### 5.7.7　哪些移植到主 config、哪些不移植
| 參數 | bench 擬合值 | 主 config | 移植? | 理由 |
|---|---|---|---|---|
| `psf_sigma_x/y` | 5.0 / 1.0 px | **6.97 / 1.39 px** | ✅ 角度換算 ×1.394 | PSF 是角度量 |
| `roughness`(HR) | 0.30 | **0.30** | ✅ | **材質物理**,與平台無關 |
| `rho_retro` | 7.18 | **8.0** | ❌ | 該樣品的**光度增益**,綁定未知 N_pulses |
| `rho_diffuse` | 0.25 | **0.35** | ❌ | 同上 |

→ **§5.4 / §5.5 / 圖 5-5 的通道佔比一律用主 config 的 HR_SIGN**
(`rho_specular 0.04 / rho_diffuse 0.35 / roughness 0.30 / rho_retro 8.0`)。

### 5.7.8　⭐ 為什麼需要孿生而不是解析估算（本節的論點收尾）
roughness 改動的**光學層**影響與**感測器輸出**影響差了一個數量級:

| 量(S2,HR 方塊 @ 4.75 m) | roughness 0.08 | 0.30 | 比值 |
|---|---|---|---|
| 光學層:物體收到的光子/脈衝 | 3091.9 | 2129.6 | **×0.689** |
| SPAD 後:物體 peak count | 6698.5 | 6563.7 | **×0.980** |

**光學層變 31%,感測器輸出只變 2%** —— 近距 HR 目標已深陷 pile-up 飽和,非線性把差異吃掉。
→ **直覺與解析估算在此失效,這正是需要高保真數位孿生的理由。**(出處同 5.7.5)

### 5.7.9　其他保真度檢查
- **bloom check**(`tools/compare_normal_vs_hr.py`):同 GT 下 normal vs HR
  → 證明眩光**來自材質與光學,不是模擬器亂加**。pre-SPAD 光強 HR ≈ normal 的 ~10×,
  但 SPAD 飽和後 count 只剩 ~1.5×(與 5.7.8 同一個非線性)
- **環境光退化趨勢**:ambient sweep 下底噪上升、SNR 下降符合 SPAD 文獻
- **⭐ 誠實揭露**:曾納入一個缺第一性原理依據的 **veiling 散射層**,
  因無法從 trigger-probability + optics 推導而**移除**(commit `ecd4acd`)

### 圖
- **圖 5.10**(D,Python):sim vs real @ 2.889 m —— 三材質 halo 寬度 real vs sim + 留出驗證標註
- **圖 5.11**(D,Python):normal vs HR 成像對照(bloom check)
- **圖 5.12**(D,Python):ambient 掃描下直方圖退化

---

## 5.8　測試場景與資料集（1.5 頁，圖 5.13–5.14）

**目標**：S1–S6 設計意圖 + B4 結構化資料集。（**量化結果不在此，在 Ch.6**）

- **表 5.2 S1–S6**：設計意圖與配置。
  - S1 flat（健全）、S2 單 HR@≈4.75 m（主場）、S3 多物（HR 標誌 + normal 人柱 + HR 圓柱）、S4 ambient sweep、S5 橫向 stripe d_min（含平面內 roll 0/30/60/90）、S6 前後堆疊 ΔR。
- **結構化資料集（供 B4）**：`training/scene_factory.py`（**12 類 T0–T11**，每類強制不變量）+ `training/dataset.py`；正式集 **7703 張**（train/val/test = 5502/1100/1101）；`.npz` 存 histogram（超集）+ GT，多重回波點雲 derive 不存。
- **圖 5.13**（B，draw.io）：六場景俯視示意（六格）。對應待畫 `scenes_topdown_schematic`。
- **圖 5.14**（D，Python）：GT 深度圖 montage（六場景）。**色階/範圍要與 Ch.6 修正後深度圖一致**,便於 GT↔修正後對照。

---

## 5.9　平台適用範圍與效度威脅（1.5 頁，無獨立圖）

> **2026-08-11 改寫。**

**目標**:只談平台本身,誠實界定邊界。

### 已建模 / 刻意未建模
- **已建模**:pile-up、blooming(單一固定透鏡 PSF)、三通道反射(diffuse / specular / retro)、
  ambient、混合像素、死區時間
- **刻意未建模**:大氣散射、多次反射(inter-reflection)、溫度漂移、光學鏡組內部反射

### ⭐ 效度威脅 1:孿生的保真度會改變演算法結論（最有力的一條）
受控實驗:**同一組場景、同一組 B4 權重**,只切換前向模型 ——

| 場景 | 舊模型(校正前) | 新模型(校正後) |
|---|---|---|
| S2 | **0.154 m** ← 三者最準 | **2.919 m** ← 三者最差 |
| S6 | **0.163 m** ← 三者最準 | **2.917 m** ← 三者最差 |

退化幅度約為同場景 B3 的 **2.6 倍**。

**結論的正確範圍**:這證明「用**校正前**的孿生訓練出來的模型,在**校正後**的世界會從最佳掉到最差」,
即**孿生保真度不是錦上添花,它決定結論**。

**⚠️ 寫作紅線**(務必遵守):
1. 這是**方法學效度威脅**,**不是 benchmark 結果**,不可用來比較 B4 與其他方法的優劣
2. 它**不是**在說 B4 這個方法差
3. 必須註明:**B4 已於 2026-08-11 在校正後的資料集重訓**,重訓後 S2 為 **0.196 m**、全場景精度最佳;
   **完整且公平的比較見第六章**

同一個道理的第二個例子(可一併寫,更短):OURS 的 `peak_2` 缺少「必須比 `peak_1` 遠」的約束,
在**校正前的窄 PSF 下永遠不會發作**,是 PSF 加寬 4.6 倍後才暴露成真實故障。
→ **在理想化模型上驗證過的邏輯,不保證在校正後的模型上仍成立。**

### 效度威脅 2:已識別但未建模的機制
- **HR 垂直 halo**:實測 7 px,模型只有 2 px。水平服從高斯律、垂直不服從
  → 疑似高通量下的**列間串擾**,是另一個機制。三個資料點不足以擬合 → future work
- **`beam_uniform = True`**:非均勻光束**刻意不從本批資料擬合** ——
  深度圖對光束剖面只有弱約束,且與 PSF 寬度互相補償。需 per-pixel count 資料才能定
- **σ 的角度換算 vs 像素換算歧義**:目前用角度換算(×1.394)。
  但強烈的各向異性(σy ≪ σx)反而暗示水平展延可能是 32 通道間的**電性串擾**
  (那就該按像素換算)。本批資料無法區分,兩者的下游差異已量化
- **`dead_time = 20 ns`** 為設定值,非實測
- **ρ_black 未定**:實機黑目標比白屏亮,模型裡比白屏暗 → 需 per-pixel count 才能定

### 效度威脅 3:實機驗證的覆蓋範圍
- 實機僅驗證**單一距離(2.889 m)、三種材質、無 per-pixel count**
- **近距(< 4.1 m)在模擬的測試場景中完全沒有像素落入** → `I_sat` 的 near zone 為物理外推、未驗證
- 模擬的 CoM 讀出比實機早約 1 bin(白屏:模擬 11、實機 12、真值 12.13)→ 屬深度偏差,非 PSF

### 收束
本平台定位 = **演算法的受控比較環境**,非取代實機驗證。
其價值在於:能在同一組 ground truth 下對五個方法做公平比較,並讓**物理極限**可被量測
(見第六章 §6.2)—— 這是實機做不到的。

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
