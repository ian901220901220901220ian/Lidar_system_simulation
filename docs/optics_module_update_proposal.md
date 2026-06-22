# 光學模組更新提案：以「回反射(retro)通道」取代「低粗糙度鏡面 proxy」

**對象**：指導教授討論用 / 後續轉製簡報
**系統**：SPAD 單光子、1D 線掃描、ToF 直方圖式 LiDAR digital twin（monostatic coaxial）
**主張**：把高反射目標（反光標誌/反光板/反光錐）的強回波，從「低 m 鏡面 lobe」改為「獨立的回反射 (retroreflection) 通道」，並順帶修正三項 BRDF 實作不一致。

---

## 0. 一頁總結（給教授的 elevator pitch）

- **現況問題**：目前模擬用「低粗糙度 m 的 Cook-Torrance 鏡面」當反光標誌的 proxy。這只在「標誌正對雷射(θ≈0)」時近似成立；標誌一斜，鏡面回波瞬間歸零，但**真實反光標誌在 ±30~40° 入射仍把光送回光源**。對一個以 **glare（炫光）** 為主題的研究，這會讓炫光「只在正對時發生」，嚴重低估真實炫光率。
- **文獻共識**：LiDAR 文獻一致把 glare/blooming/飽和歸因於 **retroreflectance**，而非鏡面反射（見 §2）。已有物理模擬把 retroreflection 當**獨立通道**處理。
- **提議**：新增 retro 通道 `N_retro = ρ_retro · f_obs(α) · f_ent(β) · G_geo`，並修正 Fresnel(monostatic 常數化)、Smith G(改用 Beckmann 配套)、Lambertian(補 1/π) 三項。
- **可驗證**：retro 在斜入射(±40°)仍存在、specular 早歸零——這個「角度形狀」差異與校正常數無關，可用單元測試斷言（見 §5）。

---

## 1. 問題陳述：低 m 鏡面當 retroreflector 的三個物理破綻

| # | 破綻 | 說明 |
|---|---|---|
| 1 | **角度行為錯誤** | 鏡面只在「法線平分入射與觀測」時回光；monostatic 下即 θ≈0。標誌斜 30° → 鏡面 lobe 指向偏離感測器 60° → 幾乎只剩 diffuse。真實 retroreflector 在大入射角仍回光。 |
| 2 | **強度來源錯誤** | 為了讓鏡面夠亮，舊參數把 Fresnel 法線反射率 F0 設到 0.55~0.70。但 F0=0.70 反推折射率 n≈11，介電質物理上不存在（那是金屬等級）。反光膜其實是普通玻璃微珠/稜鏡(F0≈0.04)，它的亮來自**幾何回反射**，不是高 Fresnel。 |
| 3 | **與研究主題的因果錯置** | 把強回波綁在「鏡面+高 F0」上，等於把 glare 的物理源頭設錯。文獻指出 glare 源頭是 retroreflectance（§2），模型若不反映這點，後續演算法比較的前提就站不住。 |

---

## 2. 文獻證據：LiDAR 界把 glare/blooming 歸因於 retroreflectance（核心說服段）

**這一節是說服教授的重點：把強回波改成 retro 通道，不是我們的臆測，而是 LiDAR 文獻與產業的共識。**

- **SPAD LiDAR 的 blooming = 反光標誌引起的串擾**：Cheong & Ha (2024) 針對單光子(SPAD) flash LiDAR，明確將 blooming 建模為「反光標誌造成的一種串擾雜訊」，並用合成資料重現其物理特性，再用深度學習分割估計受污染像素。→ 直接把 blooming 的因果指向 retro-reflectance。
- **回反射 → 飽和 → blooming/串擾**：多份 LiDAR 產業文獻指出，雷射被 retroreflector 高效反射 → 回波**飽和偵測器** → 造成偵測器通道間**串擾(blooming)**，甚至暫時癱瘓系統；並將「偵測器飽和、blooming」明列為 retroreflector/高反射物造成的誤差類型。
- **與本系統幾何相同的先例**：有 LiDAR 文獻直接以「**1D 掃描 LIDAR 的 retro-reflector glare artefact 點雲**」為範例——與本研究的 1D 線掃描幾何一致。
- **glare spread function (GSF)**：另有方法對 retroreflective 目標推導「glare/scattered-light spread function」並從原始訊框中扣除，以還原其他物體的測距——顯示 retro glare 在系統層級是被當成一個可建模的空間擴散現象。
- **模擬端先例**：車用 LiDAR 物理模擬研究將「單次反射」與「回反射(retroreflections)」**並列為獨立反射機制**，並納入光束擴散與接收二極體靈敏度。→ 證明把 retro 當獨立通道是被學界認可的建模方式。
- **點雲後處理端佐證**：Xie et al. (2025) 在反光交通標誌點雲上同時處理 veiling、range-anomaly、blooming 三類雜訊，反映 retro 目標在實測點雲中確實造成多重幾何畸變。

> **小結**：從感測器物理、產業專利、到物理模擬與點雲後處理，文獻一致認為 LiDAR 對反光標誌的 glare/blooming 源於 **retroreflectance**。本提案讓模擬器的物理源頭與文獻對齊。

---

## 3. 物理背景：retro / specular / diffuse 的差異與 α、β

**三種反射的角度行為（直覺）**
- **Diffuse（漫反射，如牆）**：光往四面八方均勻散開，回波隨 cosθ 緩降。
- **Specular（鏡面，如鏡子）**：只在鏡射方向強；monostatic 下只有 θ≈0 才回到感測器，離軸即崩。
- **Retro（回反射，如反光標誌）**：把光沿原路送回光源，對大入射角仍維持回波。

**兩個關鍵角（ASTM E808 定義）**
- **β＝entrance angle（入射角）**：雷射軸與標誌表面法線的夾角＝「標誌歪多少」。retro 對大 β 容忍度高。本系統 monostatic 下 β＝入射角 θ。
- **α＝observation angle（觀測角）**：雷射發射軸與「回到接收器」觀測軸的夾角＝「眼睛離手電筒多遠」，由收發口間距(baseline)決定。retro 對大 α 極敏感（回波集中在很窄的錐內）。
- **為何同軸 LiDAR 會被反光標誌閃爆**：coaxial 幾何 α≈0 → 落在 retro 回波窄峰正中心 → 收到極強回波 → 飽和 → glare。**這是同軸幾何 + retro 物理的必然結果**，也是本研究 glare 題目能成立的前提；低 m 鏡面模型表達不出這個機制。

---

## 4. 提議模型：三通道反射（公式 + 出處）

**共用量**
```
θ = 入射角 = β，monostatic；cosθ = clip(|n·(−ray_dir)|, 0, 1)
α = 觀測角 ≈ baseline / R（同軸下很小、近似固定）
m = Beckmann RMS 斜率粗糙度；F0 = ρ_spec = Fresnel 法線反射率
F = F0                                   # monostatic: 半向量 h=v → θ_d=0 → Fresnel 為常數
G_geo = peak_photons · beam_weight · (R_ref/R)² · optics_constant   # 共用幾何/距離項(含 1/R²)
```

**模組 1｜Diffuse（Lambertian，能量守恆）**
```
N_diff = (1 − F) · (ρ_diff/π) · cosθ · G_geo
```
依據：Lambert 餘弦定律；BRDF 歸一含 1/π（標準）。

**模組 2｜Specular（Cook-Torrance：Beckmann D + Beckmann 配套 Smith G）**
```
D  = exp(−tan²θ/m²) / (π·m²·cos⁴θ)                                   # Beckmann
a  = 1/(m·tanθ);  G1 = (3.535a+2.181a²)/(1+2.276a+2.577a²) if a<1.6 else 1   # Walter 2007
G  = G1²                                                              # monostatic l=v
N_spec = [D·F·G/(4·cosθ)] · G_geo · specular_scale                   # θ→0 有限：F0/(4πm²)
```
依據：Cook & Torrance (1982)；Beckmann & Spizzichino (1963)；Smith G 用 Walter et al. (2007) 配 Beckmann 的有理近似。

**模組 3｜Retro（回反射，新增）**
```
f_obs(α) = exp(−(α_deg/α0_deg)²)             # 觀測角窄峰；α0≈0.3°；同軸 → ≈1
f_ent(β) = cosβ  if β ≤ β_max  else 0        # 入射角寬支撐；β_max≈40°
N_retro  = ρ_retro · f_obs(α) · f_ent(β) · G_geo     # 同一個 G_geo，同一個 1/R²
```
依據：ASTM E808/E810（回反射係數 R_A 由觀測角 α、入射角 β 決定；RT 積分含 cosβ 因子）；ASTM D4956（反光膜 Type I–XI 角度規格）；CIE 54.2。
- `ρ_retro` 為校正增益，把 ASTM 的 R_A 與「窄錐集中增益(~10⁴–10⁵)」一起吸收；校到「反光標誌在參考距離剛好觸發 SPAD 飽和」即可。
- **retro 不可免除 1/R²**：它「看似不隨距離衰」是靠 ρ_retro 內的窄錐集中增益，不是靠 R 指數。三通道共用同一個 G_geo。

**總回波**：`N_received = N_diff + N_spec + N_retro`

---

## 5. 光學模組 Before / After + 驗證

**Before / After 對比**

| 項目 | 修訂前 | 問題 | 修訂後 | 依據 |
|---|---|---|---|---|
| 反光標誌類 | 低 m 鏡面 + F0=0.55~0.70 | 鏡面只在 θ≈0 回光；F0 金屬級不合介電質 | **獨立 retro 通道**（α 窄、β 寬到 ~40°）；F0 降回 ~0.04 | ASTM E808/E810/D4956；Cheong&Ha 2024 |
| Fresnel | Schlick 用巨觀法線角 | monostatic θ_d=0 → 應為常數 F0 | `F = F0`（常數） | Schlick 1994 + monostatic 幾何 |
| Smith G | k=(m+1)²/8 (GGX 直接光照版) | 與 Beckmann D 不配套、且誤餵 m | Beckmann 配套 Smith G1 | Walter et al. 2007；Karis 2013(舊式來源) |
| Diffuse 歸一 | 漏 1/π | diffuse:specular 比例偏 π 倍 | `ρ_diff/π` | Lambertian 標準歸一 |

> 註：Fresnel/G 修正在 θ→0(glare 峰值)影響極小，誤差只在掠角累積；真正改變「斜角是否 glare」結論的是 retro 通道。

**修訂後角度行為（驗證依據，各通道對自己 θ=0 峰值正規化）**

| θ | spec(m=0.05) | spec(m=0.08) | spec(m=0.30) | diffuse=cosθ | retro(cosβ, cut@40°) |
|---|---|---|---|---|---|
| 0° | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| 5° | 0.047 | 0.302 | 0.918 | 0.996 | 0.996 |
| 10° | ~0 | 0.008 | 0.708 | 0.985 | **0.985** |
| 20° | 0 | ~0 | 0.229 | 0.940 | 0.940 |
| 30° | 0 | 0 | 0.025 | 0.866 | 0.866 |
| 40° | 0 | 0 | ~0 | 0.766 | 0.766 |
| 45° | 0 | 0 | 0 | 0.707 | **0** |
| 60° | 0 | 0 | 0 | 0.500 | **0** |

**頭號驗證斷言（整個更新的物理重點）**：在 θ=10°，對 m≤0.10 的反光材質，`specular ≈ 0` 但 `retro ≈ 0.985`。→ 同一標誌斜 10° 時，舊模型不再 glare、新模型仍 glare。這條與校正常數無關，可直接 assert。

---

## 6. 對研究主題的意義

- 本研究比較多個演算法對抗 HR 物體 glare 的能力；若 glare 只在正對時出現，演算法只會在少數像素被測試，結論的外推性受限。
- 改用 retro 通道後，glare 會在「貼近真實的入射角範圍(±40°)」發生，演算法比較才落在有代表性的條件上。
- 符合本專案「不要把假設烤進模擬器」的原則：強回波從 retro 物理導出，而非用人工拉高的 Fresnel 假裝。

---

## 7. 參考文獻

**BRDF / 微表面模型**
1. Cook, R. L., & Torrance, K. E. (1982). *A Reflectance Model for Computer Graphics.* ACM Transactions on Graphics, 1(1), 7–24.
2. Torrance, K. E., & Sparrow, E. M. (1967). *Theory for Off-Specular Reflection from Roughened Surfaces.* JOSA, 57(9), 1105–1114.
3. Beckmann, P., & Spizzichino, A. (1963). *The Scattering of Electromagnetic Waves from Rough Surfaces.* Pergamon Press.
4. Walter, B., Marschner, S. R., Li, H., & Torrance, K. E. (2007). *Microfacet Models for Refraction through Rough Surfaces.* Eurographics Symposium on Rendering (EGSR). —— Beckmann 配套 Smith G 有理近似；Beckmann↔Phong 換算。
5. Schlick, C. (1994). *An Inexpensive BRDF Model for Physically-based Rendering.* Computer Graphics Forum, 13(3), 233–246.
6. Karis, B. (2013). *Real Shading in Unreal Engine 4.* SIGGRAPH Courses. —— `(roughness+1)²/8` 之 Schlick-GGX k（舊版誤用來源）。
7. Hoffman, N. (2012). *Background: Physics and Math of Shading.* SIGGRAPH Physically Based Shading Course.

**回反射標準**
8. ASTM E808 — *Standard Practice for Describing Retroreflection.* —— 觀測角 α、入射角 β 定義。
9. ASTM E810 — *Coefficient of Retroreflection of Retroreflective Sheeting (R_A).*
10. ASTM D4956 — *Retroreflective Sheeting for Traffic Control.* —— Type I–XI 角度規格。
11. CIE 54.2 (2001) — *Retroreflection: Definition and Measurement.*

**LiDAR 中 retroreflectance → glare / blooming（應用對齊）**
12. Cheong, S., & Ha, J. (2024). *LiDAR Blooming Artifacts Estimation Method Induced by Retro-Reflectance with Synthetic Data Modeling and Deep Learning.* IEEE ICCE-Asia 2024. —— SPAD flash LiDAR blooming＝反光標誌串擾。
13. Uttarkabat, S., et al. (2024). *BloomNet: Perception of Blooming Effect in ADAS using Synthetic LiDAR Point Cloud Data.* IEEE IV 2024.
14. Xie, T., Zhu, J., Wang, C., Li, F., & Meng, Z. (2025). *A Unified Denoising Framework for Restoring the LiDAR Point Cloud Geometry of Reflective Targets.* Applied Sciences, 15(7), 3904.
15. *Physically-Based Simulation of Automotive LiDAR.* (2025). arXiv:2512.05932. —— 模擬同時建模單次反射與回反射、光束擴散與二極體靈敏度。
16. 產業文獻（佐證 retro→飽和/blooming/串擾，含 1D 掃描 retro-reflector glare artefact 與 glare spread function）：US 11,536,804；US 11,592,537；CN 114729997A。

---

## 8. 事實 / 推論分界（學術誠信）

- **文獻事實**：retro 由 R_A(α,β) 描述、RT 積分含 cosβ（ASTM E808/E810）；m＝RMS 斜率、Cook-Torrance m≈0.2 光滑/0.6 粗糙；Beckmann 的 Smith G 有理近似（Walter 2007）；SPAD LiDAR blooming 文獻歸因於 retro-reflectance（Cheong&Ha 2024 等）；物理模擬將 retro 列為獨立通道（arXiv:2512.05932）。
- **本提案的推論**：各材質 m 建議範圍、retro 參數化的具體形式(α0、β_max、cosβ 截止)、ρ_retro 校正策略、以及「低 m 鏡面僅近正向等價、為 glare 保真缺口」之判斷，係基於上述事實的工程推論，需以 §5 的驗證實測確認。

---

## 附錄：建議投影片結構（給 Claude Code 製作簡報用）

1. 封面：光學模組更新——以回反射通道取代低 m 鏡面 proxy
2. 一頁總結（§0 的四個 bullet）
3. 問題：低 m 鏡面當 retroreflector 的三個破綻（§1 表）
4. 文獻證據：LiDAR glare/blooming 源於 retroreflectance（§2，重點頁，可放 2 頁）
5. 物理背景：retro vs specular vs diffuse 的角度行為（§3，建議配示意圖）
6. α 與 β 是什麼 + 為何同軸 LiDAR 會被閃爆（§3）
7. 提議模型：三通道公式與出處（§4）
8. Before / After 對比表（§5 上半）
9. 驗證計畫與頭號斷言（§5 下半的角度表 + θ=10° 斷言）
10. 對研究主題的意義（§6）
11. 參考文獻（§7）
12. 事實 vs 推論（§8，展現學術嚴謹）
