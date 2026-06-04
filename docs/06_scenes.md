# 測試場景說明（給討論用）

> SPAD LiDAR 眩光偵測模擬 — 6 類測試場景（S1–S6），對應論文 §7 / §8。
> 圖檔：
> - 俯視示意圖（X-Z 平面）：`../results/figures/scenes_topdown_schematic.png`
> - GT 深度圖 montage：`../results/debug/scenes/debug_scenes_gt_depth.png`

![topdown schematic](../results/figures/scenes_topdown_schematic.png)
![gt depth montage](../results/debug/scenes/debug_scenes_gt_depth.png)

---

## 1. 座標系與通用設定

| 項目 | 設定 |
|---|---|
| 座標系 | 感測器於原點，**+Z 光軸（射向場景）**，+X 右，+Y 上，單位 m |
| 解析度 | 128 × 128 pixel，每 pixel 2×2 = 4 條子光線（處理混合像素） |
| 視場角 FOV | 10° × 10°（總視場，左右各 ±5°） |
| 可見半寬 | ≈ R·tan(5°) = 0.0875·R（m）；5m→0.44m、8m→0.70m、12m→1.05m、28m→2.45m |
| 單像素橫向尺寸 | ≈ R·tan(10°/128) = 0.00136·R（m）；5m→0.68cm、8m→1.1cm、12m→1.6cm、28m→3.8cm |
| 背景牆 | z = 28m，ρ=0.50（近 max_range，用滿 80 bin） |
| TDC | bin 寬 2.5ns → 0.375 m/bin，共 80 bin（最大量程 30m） |
| 雷射 | 每 frame 10000 脈衝，**水平 uniform 光束**（`beam_uniform=True`，每 channel 同峰值;取代舊高斯 DOE） |
| 物體尺寸 | 主物體按目標像素寬定尺寸（~30px，U-net 訓練 20-40px）；S5 stripe 維持 5cm 物理寬 |
| **眩光分層**（forward model,只繞 **HR** 物體） | HR 表面 → **blooming**（同深度橫向 halo ~6px）→ **veiling**（halo 外緣 4px 薄環帶,深度散 5–18m 的 range-anomalous 鬼影）。正常物體（如人體柱）不 bloom/veil |

---

## 2. 材質圖例（preset）

反射率 ρ = ρ_specular + ρ_diffuse；**is_HR 判定 ρ > 0.7**。鏡面用 Cook-Torrance（Beckmann 粗糙度 m，越小越像鏡子、眩光越強），漫反射用 Lambertian。

| Preset | ρ_spec | ρ_diff | ρ 總 | 粗糙度 m | HR? | 代表物 |
|---|---|---|---|---|---|---|
| **HR_SIGN** | 0.60 | 0.35 | **0.95** | 0.08 | ✅ | 交通標誌、HR 方塊（強眩光源） |
| **HR_CONE** | 0.55 | 0.35 | **0.90** | 0.10 | ✅ | 反光錐 |
| **MEDIUM** | 0.05 | 0.35 | 0.40 | 0.40 | ✗ | 人體柱（漫反射為主） |
| **WALL** | 0.00 | 0.50 | 0.50 | 0.50 | ✗ | 背景牆 |

> 示意圖配色：**紅 = HR**、**藍 = 非 HR**。

---

## 3. 場景總表

| 場景 | 名稱 | 目的 | 物體配置（距離 / 尺寸 / 材質） | 對應 Metric | 預期結果 |
|---|---|---|---|---|---|
| **S1** | flat_background | 健全性檢查（無眩光） | 僅背景牆 28m，ρ0.5 | Depth RMSE（全） | 各演算法在中央照明區誤差小 |
| **S2** | single_hr | 基準 glare 場景 | 5m 處 ~30px HR 方塊（HR_SIGN, ρ0.95，≈0.21m）+ 背景牆 28m | Blooming Width、Background Recall、Edge MAE、Depth RMSE(mixed) | OURS blooming 最窄、Background Recall 最高 |
| **S3** | multi_object | 多目標 / 不同距離 / 不同反射率 | ①5m HR 標誌（平板 ~30px, ρ0.95）②8m 人體柱（圓柱 ~28px 寬 高2×, ρ0.40）③12m HR 反光板（**平面** ~26px, ρ0.90;原圓柱錐曲面傾斜→鏡面打不回感測器→改正對平板才會逆反射炫光）；皆置 FOV 半寬內 | mIoU、Depth RMSE、Ghost Count | OURS mIoU 領先 |
| **S4** | ambient_sweep | 背景光下退化 | 同 S2 幾何，掃描 ambient（見 §4） | Depth RMSE / Recall vs ambient | OURS 在 ~100 kcps 附近開始退化 |
| **S5** | lateral_resolution | 橫向解析度極限（教授要求） | 同距離 R 上兩條垂直 HR stripe（5cm 寬, ρ0.95），邊到邊間距 d 掃描（見 §4） | **d_min(R)** 表 × 5 演算法 | 縫隙能否報出背景 28m（可解析） |
| **S6** | range_resolution | 縱向（深度）解析度極限 | 同水平位置：前景小方塊 ~24px @5m（HR）＋ 後景大方塊 ~36px @(5+ΔR)（HR），ΔR 掃描（見 §4） | **ΔR_min** 表 | OURS 能否在 peak_1+peak_2 同時抓到前後兩物 |

---

## 4. 掃描參數明細

### S4 — Ambient Light Sweep（7 case，僅改環境光，幾何同 S2）
`ambient_kcps ∈ [100, 300, 1000, 3000, 10000, 30000, 100000]`

### S5 — Lateral Resolution Sweep（5 × 10 = 50 case）
- 距離 `R ∈ [3, 5, 7.5, 10, 15] m`
- 間距 `d ∈ [50, 30, 20, 15, 10, 8, 6, 4, 2, 1] cm`
- stripe 中心 x = ±(d/2 + 2.5cm)；判定中間縫隙是否報出背景距離
- **理論下限**：d 小於該距離的單像素橫向尺寸（見 §1）即無法解析。例：5m 處單像素≈2cm，故 d≤2cm 預期不可解析。

### S6 — Range Resolution Sweep（8 case）
- 前景固定 5m，深度差 `ΔR ∈ [5, 3, 2, 1.5, 1, 0.5, 0.3, 0.1] m`
- 前景方塊較小（半遮擋），其邊緣 pixel 同時看到前景(5m)＋後景(5+ΔR) → 深度雙回波
- **理論下限**：ΔR 小於 bin 寬對應距離（0.375m）或脈衝時間寬度展寬時，兩峰合併

**合計 benchmark case：3（靜態）＋ 7（S4）＋ 50（S5）＋ 8（S6）＝ 68**

---

## 5. 場景 ↔ 賣點對應

- **S1**：證明無眩光時大家都對 → 排除「simulator 本身有 bias」的質疑
- **S2**：OURS 核心賣點 **background recall**（眩光下撈回被蓋住的背景）主舞台
- **S3**：綜合場景證明 OURS 在真實多目標下整體領先（mIoU）
- **S4**：界定 OURS 的 L1 適用上限（~100 kcps）
- **S5 / S6**：量化系統的橫向 / 縱向解析度極限（含 OURS 的已知盲區：橫向相鄰兩 HR 物體間距小於角解析度時會合併）

---

## 6. 待與教授確認的設計點

1. S3 三物體的距離 / 反射率 / 位置是否符合想討論的情境？（目前：5m 標誌、8m 人、12m 錐）
2. S5 的 stripe 是否要改成更貼近真實的「兩塊反光標誌牌」？目前用 5cm 細長條。
3. S6 前/後景皆設為 HR；是否需要「前景 HR、後景中反射」的變體（更接近眩光遮蔽弱目標的情境）？
4. ambient 上限 100000 kcps 是否足夠涵蓋強日照情境？
