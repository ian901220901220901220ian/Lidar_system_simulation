# STATUS.md — 專案進度快照（單一最新版）

> **新對話續接**:讀 `CLAUDE.md`(規格)+ 本檔(現況)即可無痛接手。模組細節/公式/驗證圖見 `docs/`(README + 01_config~06_scenes,中文)。
> **慣例**:所有 `.py` 一律**全英文**(docstring/註解/訊息);`docs/`、`.md`、與使用者對話用**中文**。每模組 `__main__` 有 debug checkpoint,輸出存 `results/debug/<module>/`。
> **git**:已是 repo;git.exe 在 `C:\Program Files\Git\cmd\git.exe`(現有 shell PATH 沒有,用完整路徑)。
> 最後更新:**2026-06-04** — B3 UDF(多重回波)完成、veiling 層、mIoU 改 depth-layer、雷射改 uniform、ambient/pdp/alpha 定案。**59 pytest 全過**。

---

## 0. 進度總覽（CLAUDE.md §11 四階段）
- **階段一 Simulator：✅ 100%**（forward model 全鏈 + 本輪新增 veiling 層 + HR-gated blooming）
- **階段二 Algorithms：🔵 5/6**：`base` + `B1` + `B2 OS-CFAR` + `OURS` + **`B3 UDF`** 完成;**`B4 PointNet` 未開始**
- **階段三 Training：🔵 dataset 框架在**(`training/dataset.py`);`data/` 是舊 config 需重生;`train_b4.py` 未寫
- **階段四 Evaluation：✅ 完成**(`metrics` + `runner` + `plots` + `report` + `sweeps`,公平 common-valid 比較)
- 測試:`pytest tests/ -q` → **59 passed**（含 6 個 B3 測試）

### 演算法定位（一句話）
| | 類別 | 吃什麼 | 一句話 |
|---|---|---|---|
| **B1** Strongest | pre | histogram | 使用者原 TDC 平台**關掉抗炫光**(CoM 抽最強回波);眩光下整片鬼影 |
| **B2** OS-CFAR | pre | histogram | 經典自適應偵測;single-target 只鎖最強峰=鬼影 → 精度≈B1 但 latency 16×/FLOPs 64× |
| **OURS** ⭐ | pre | histogram | single-pass in-histogram;Stage0-3,用第二峰即時撈回背景。**速度=B1 級** |
| **B3** UDF | **post** | **多重回波點雲** | 後處理精度天花板:top-4 回波 → MSAC 背景平面 → 遮擋判據撈回。**最準但 latency 5×B1** |
| B4 PointNet | post | 點雲 | 🔲 未做(DL 後處理) |

---

## 1. 最新 Benchmark（S1–S6,depth_rmse m,common-valid 公平比較）

| 場景 | B1 | B2 | OURS | **B3** | mIoU (B1/OURS/B3) | OURS/B3 recall |
|---|---|---|---|---|---|---|
| **S1** Flat | 0.13 | 0.07 | 0.13 | 0.13 | 1.0 / 1.0 / 1.0 | n/a（無眩光,平手）|
| **S2** Single-HR | 3.62 | 3.62 | 1.39 | **0.20** | 0.85 / 0.97 / 0.97 | 1.00 / 1.00 |
| **S3** Multi-Obj | 2.43 | 2.32 | 1.40 | **1.18** | 0.79 / 0.79 / 0.82 | 0.57 / 0.54 |
| **S4** Ambient(=20000) | 11.7 | 11.7 | 11.7 | 11.7 | 0.51 / 0.51 / 0.51 | 0 / 0（重度退化,平手）|
| **S5** Lateral | 9.63 | 9.51 | 4.50 | **0.43** | 0.53 / 0.73 / 0.76 | 0.94 / 1.00 |
| **S6** Range | 3.63 | 3.50 | 1.99 | **0.32** | 0.32 / 0.33 / 0.33 | 0.84 / 1.00 |

**Latency / FLOPs(每演算法定值)**:B1 1.3e4μs/1.3e6;**OURS 1.3e4μs/2.8e6(=B1 級)**;B2 2.1e5μs/8.4e7(16×/64×);B3 6.9e4μs/1.2e7(5.3×B1、比 B2 快 3×)。

**故事線**:含眩光場景(S2/S3/S5/S6)**B3 最準 > OURS > B1≈B2**;**OURS 用 B1 級延遲拿到接近天花板的精度**(賣點);B2 付排序器代價卻零精度增益(對照組);S1 無眩光平手、S4 重度退化全崩。一鍵重生:`python -m evaluation.runner --all` → `python -m evaluation.report --with-plots`。

---

## 2. S1–S6 場景詳述（完整版見 `docs/06_scenes.md`）

> 通用:128×128、FOV 10°×10°、背景牆 z=28m(ρ0.5)、**雷射 uniform**(每 channel 同峰值)、bin 0.375m。
> 材質:**HR_SIGN** ρ0.95 / **HR_CONE** ρ0.90（皆 HR,ρ>0.7,強眩光源）;**MEDIUM** ρ0.40（人體柱,非HR）;**WALL** ρ0.50。
> **眩光分層(forward model,只繞 HR 物體)**:HR 表面 → **blooming**(同深度橫向 halo,~6px)→ **veiling**(halo 外緣 4px 薄環帶,深度散在 5–18m 的 range-anomalous 鬼影)。

### S1 — Flat Background（健全性檢查,無眩光）
- **場景**:僅 28m 背景牆。無物體、無眩光。
- **目的**:確認無眩光時所有演算法都準 → 排除「simulator 自帶 bias」的質疑。
- **結果**:四者 depth_rmse ~0.13(B2 0.07 最低)、mIoU=1.0、blooming=0。✅ 平手符合預期。B3 不亂動乾淨背景(無回收)。

### S2 — Single HR Target（基準 glare 場景,OURS/B3 主舞台）
- **場景**:5m 處 ~30px HR 方塊(ρ0.95)+ 28m 牆。方塊周圍生 blooming halo(近距鬼影)+ 外緣 veiling 環帶。
- **目的**:測 HR blooming 抑制 + 背景撈回。
- **結果**:B1/B2=3.62(整片鬼影,recall 0);**OURS=1.39**(halo recall **1.0**、blooming 12→2);**B3=0.20**(多重回波 + 平面回收,最準)。mIoU OURS/B3=0.97。

### S3 — Multi-Object（多目標 / 不同距離 / 不同反射率）
- **場景**:①5m HR 標誌(ρ0.95)②8m 人體柱(ρ0.40,**非HR,不 bloom/veil**)③12m HR 反光板(ρ0.90,**平面**;原圓柱錐曲面傾斜→鏡面打不回→改正對平板,spec 27.7→255.8、bloom 鬼影 0→130)+ 28m 牆。
- **目的**:多目標、距離/反射率混合下的整體表現。
- **結果**:**B3=1.18 < OURS=1.40 < B2 2.32 < B1 2.43**。⚠️ mIoU OURS(0.79)≈B1 —— 背景主導稀釋 + S3 recall 僅 0.57 + **veiling 灑到人體柱讓 OURS 誤觸 glare**(待修,見 §6)。

### S4 — Ambient Light Sweep（背景光退化）
- **場景**:同 S2 幾何,掃 `ambient_kcps ∈ [100…100000]`。benchmark 取 **representative=20000**(重度退化點)。
- **目的**:界定各演算法在背景光下的退化上限。
- **結果**:完整曲線 `evaluation/sweeps.py --ambient`(`results/figures/s4_ambient_sweep.png`):牆在 **≥30000 被洗成亂碼**(SNR<0);**10000 是 OURS 優勢消失拐點**;1000–3000 OURS 領先最大。20000 處 B1=OURS=B3=11.7(全崩,平手);B2 coverage 掉到 0.08。

### S5 — Lateral Resolution Sweep（橫向解析度極限,教授要求）
- **場景**:同距離 R 上兩條垂直 HR stripe(5cm 寬,ρ0.95),邊到邊間距 d 掃描。`R∈[3,5,7.5,10,15]m × d∈[50…1]cm`(50 case)。
- **判定**:中間縫隙能否報出背景 28m(可解析)。輸出 `d_min(R)`。
- **結果(representative R=5/d=10cm)**:**B3=0.43 ≪ OURS=4.50 ≪ B1 9.63**。B3 recall 1.0、OURS 0.94。⚠️ **完整 `d_min(R)` sweep 尚未做**(只有 representative 進 benchmark)。
- **盲區**:d 小於該距離單像素橫向尺寸(5m≈2cm)即不可解析(角解析度極限)。

### S6 — Range Resolution Sweep（縱向解析度極限）
- **場景**:同水平位置,前景小方塊 ~24px @5m(HR)+ 後景大方塊 ~36px @(5+ΔR)(HR),`ΔR∈[5,3,2,1.5,1,0.5,0.3,0.1]m`(8 case)。前景半遮擋 → 邊緣 pixel 看到前後雙回波。
- **判定**:能否同時抓到前後兩物。輸出 `ΔR_min`。
- **結果(representative ΔR=1m)**:**B3=0.32 ≪ OURS=1.99 ≪ B1 3.63**。⚠️ **完整 `ΔR_min` sweep 尚未做**。mIoU 三者~0.33(堆疊雙HR 對 top-2 本難 = B3/multi-echo 該贏的場景,且 sweep 混入不可解析 case)。
- **盲區**:ΔR 小於 bin 寬(0.375m)或脈衝展寬時兩峰合併。

---

## 3. 關鍵參數快照（出處 `config.py`）

| 參數 | 值 | 備註 |
|---|---|---|
| H, W / T, bin_width | 128,128 / 80, 2.5ns | 0.375 m/bin,max_range 30m |
| **beam_uniform** | **True** | 🆕 雷射改 uniform(每 channel 同峰值),取代高斯 DOE。修掉「高斯暗邊讓 OURS halo recall 斑駁」→ S2 recall 0.997。`gaussian_sigma_normalized`(0.675)僅 False 時用 |
| fov_x/y_deg | 10 / 10 | 窄 FOV → 無背景同心圓 |
| background_z_m | 28 | 用滿 ~75/80 bin |
| dead_time_ns | 20（8 bins) | non-paralyzable pile-up |
| **pdp / fill_factor** | **0.01** / 0.3 | pdp 0.05→0.01 脫飽和;ambient 不乘 PDP(已知簡化) |
| psf_sigma_x/y_px | 1.5 / 0 | blooming base σ,energy-shell 分層放大;y 不糊(line-scan) |
| bloom_threshold_photons | 30 | signal-peak 超過才 bloom;且**只 HR 物體**(hr_mask gate,見 §4) |
| **veiling 層** | frac 0.02 / guard 5 / band 4 / dpp 1.6 / jitter 6 / σx 4 | 🆕 見 §4。HR halo 外緣 4px 薄環帶的 range-anomalous 鬼影 |
| **ambient_kcps** | **3000** | spec 乾淨值;pdp=0.01 下 floor~75/bin、28m 牆 SNR~6 |
| OPTICS optics_constant / specular_scale | 0.01 / **1.0** | 整體光學校正 / 只縮鏡面(=完整 Cook-Torrance) |
| **OURS K_sig** | **2.5** | cond_B 門檻 = K_sig×noise×cm |
| **OURS i_sat_shifts** | **[3,4,5]** | I_sat=(N>>n)+noise,真距離自適應(近1250/中625/遠312) |
| **OURS zone_short/mid_max_m** | **4 / 20** | zone_short 10→4(S2 重調):5m bloom 鬼影落 mid zone → cond_A 全觸發 → S2 recall 0.80→1.00。zone_mid 在 S2 不敏感 |
| **OURS noise_floor** | = ambient count(75) | 🔑 用已知 ambient,不從 bin 估 |
| OURS cm_size / delta_T | 5 / 2 bins | CoM 窗 / 空間相關容差(硬體 Verilog cm=4,Python 刻意維持 5) |
| **B2 oscfar alpha** | **2.0** | ambient 3000 後由 2.5 再調(S1 覆蓋回 0.995) |
| **B3 udf** | I_thr 0.05 / inlier 0.05m / front_tol 1.0m / msac_iters 100 / K=4 echoes | 多重回波 + MSAC 背景平面 + 遮擋回收 |

---

## 4. Forward Model 眩光分層（spad_model.py,本輪重點）

**只有 HR 物體(rho>0.7)是 bloom/veil 來源**(共用 `ground_truth.hr_pixel_mask`,GT 遮罩與渲染一致;正常亮物體如 8m 人體柱**不** bloom)。三層:

1. **Blooming**(intensity-gated + energy-shell + HR-gated):HR 源把能量同深度橫向暈開(~6px halo),亮源暈更廣。修 S5 弱背景虛假 echo。
2. **Veiling**(🆕 Xie 2025 §2.2.1):HR blooming halo **外緣的 4px 薄環帶**(形態學 x-only dilation,距邊界 [5,9)px)。內側 5px(HR本體+halo核心)免疫 → OURS 照常撈背景。環帶內每像素疊一 **range-anomalous 鬼影**(forward 延遲 ∝ 離邊距 + per-pixel jitter → 深度散 5–18m,非黏物體深度)。環帶「內1(3-echo:bg+bloom+veil)+外3(2-echo:bg+veil)」→ ~75% 可被 B3 幾何清除。
   - **GT 遮罩**:`GroundTruth.is_veil_affected`(同 hr_mask x-only dilation 環帶,對齊前向模型;S2=256px,B1 veil 鬼影 128/128 落其內)。
   - 出圖:`tools/show_veil.py`(簾幕四格)、`tools/compare_veil_beam.py`(beam×veil 2×2 + recall)。
3. **Range anomaly**:靠現有 pile-up walk(沿射線偏移,不加人造亂數)。

---

## 5. 重要設計決策（別推翻）
1. **echo 抽取 = 質心法 CoM**(`base.sliding_window_sum` + `com_bin`),對齊硬體 `TDC_platform_v5.v`,非 argmax。硬體的 glare 決策(edge-deletion)使用者明確說錯 → Python cond_A/B/C 不照硬體。
2. **B1 = 平台關掉抗炫光**,與 OURS 共用 CoM → 非眩光像素 B1≡OURS,差異純來自抗炫光。
3. **OURS noise_floor = 已知 ambient count**(不從 bin 估;近距吃訊號、亮物 dead-time 陰影會騙)。
4. **B1/OURS 永遠輸出深度**(valid_mask 全 True);硬體無「invalid pixel」。
5. **B3 吃多重回波點雲**(非 B1 塌縮深度)—— 點雲本就該多重回波,否則退化成深度圖。B1 塌縮丟掉 halo 的背景第二峰,B3 沒它資訊就少於 OURS、永遠贏不了。**遮擋判據**:不透明物體遮住背景→無背景回波→保留;blooming/veil 是疊加→背景回波仍在→撈回實測背景深度。
6. **mIoU = depth-layer**(同深度物體合併成一層;tol=MATCH_TOL_M=0.75 吸收 pile-up walk)。修掉「同深度物體互相抵消把完美預測天花板壓到 0.45」+「tol 0.5<walk 0.6 誤判」兩個 bug。
7. **i_sat cond_A 非 CFAR**:它是相對脈衝數的絕對飽和門檻,非局部噪聲自適應;OURS↔CFAR 真正區隔在 cond_B/C + 多回波背景撈回。

---

## 6. 已知問題 / 待修（按優先）
1. ~~veiling 灑到正常前景物體~~ **✅ 已修(2026-06-04)**:veil 沉積環帶 gate 掉有強回波的像素(`ring &= peak<bloom_thr`)→ 只灑背景。S3 OURS mIoU 翻回 **0.800 > B1 0.788**(修前 0.786<0.788)。**殘餘(物理性,未修)**:HR 標誌(5m,cols24-53)與人體柱(8m,cols50-77)欄位重疊,標誌的 **blooming halo(~6px)蔓延到柱左緣(cols54-59)→ 柱像素長 5m bloom 鬼影 → OURS 誤觸 glare ~65px**(撈到 4.9m)。這是真實雜散光打到鄰近像素,屬 OURS 對「緊鄰 HR 源的真實物體」的固有極限,小量且 OURS 仍贏 B1;若要更乾淨可比照 gate bloom 沉積(但 bloom 蔓延比 veil 更具物理性,建議留作 OURS 已知 failure mode)。
2. **OURS ↔ B3 差距過大**:B3(0.20)遠勝 OURS(1.39),非論文「OURS 接近 B3」。需決定:強化 OURS / 接受 B3 為 ceiling。
3. **REPORT.md §3 散文是寫死的舊數字**(表格已正確,prose 沒隨表更新)。
4. **docs/04_spad/01_config 部分數字**已大致同步(本輪更新),veiling/HR-gating 段落已補。

---

## 7. 下一步
1. **B4 PointNet**(最後一個演算法,DL 後處理,Colab 訓練)。
2. **S5/S6 完整 `d_min(R)` / `ΔR_min` resolution sweep**(目前只有 representative 進 benchmark;仿 `evaluation/sweeps.py --ambient` 模式)。
3. **修 §6 的 veiling-on-pillar**(快速,gate veil 沉積)。
4. **dataset 改版 + 重生**(基本圖形 + 旋轉/傾角/距離,重點 resolution;生成器未寫)。`data/` 目前是舊 config。

---

## 8. 已完成檔案
**simulator/**:`scene`(+roughness)、`geometry`(raycasting+內參+beam profile+**unproject/plane_range**)、`optics`(Lambertian+Cook-Torrance)、`spad_model`(first-photon pile-up + dead-time + Geiger 飽和 + **HR-gated blooming + veiling 環帶**)、`histogram`(Simulator + **hr_mask**)、`ground_truth`(§6.4 + **is_veil_affected** + `hr_pixel_mask`)、`scenes`(S1~S6 + random + 材質庫)
**algorithms/**:`base`(+ `extract_top_k_echoes` 多重回波)、`b1_strongest`、`b2_oscfar`、`ours`、**`b3_udf`(多重回波 UDF)**
**evaluation/**:`metrics`(+ depth-layer mIoU)、`runner`(B1/B2/OURS/B3)、`plots`、`report`、`sweeps`
**tools/**:`show_veil`、`compare_veil_beam`、`sweep_isat_zones`、`sweep_specular_isat`、`tune_oscfar_alpha`、`calibrate_optics`、`probe_*`、`inspect_*`
**tests/**(59):geometry/optics/spad_model/ground_truth/b1/b2/ours/**b3**/dataset
**docs/**(7,中文):README + 01~06
