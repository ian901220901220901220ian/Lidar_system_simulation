# 03 — optics.py（反射散射模型）★ 專業度關鍵

把幾何命中轉成「返回感測器孔徑的期望光子數」（per pulse，pre-SPAD）。
模型 = **Lambertian 漫反射 + Cook-Torrance 鏡面**（折衷方案）。

## 完整模型

返回反射係數 = diffuse_term + specular_term，再乘幾何項。

**入射角**（monostatic 同軸假設）：cos θ = |dot(−ray_dir, normal)|。

**Fresnel（Schlick）**，F0 = ρ_spec：

    F = F0 + (1 − F0)·(1 − cos θ)^5

**Diffuse（Lambertian，能量守恆，鏡面搶走的不重複計）**：

    diffuse_term = (1 − F)·ρ_diff·cos θ

**Specular（Cook-Torrance 微面元）**，m = roughness：

    D = exp(−tan²θ / m²) / (π·m²·cos⁴θ)            # Beckmann 分布
    G = [ cos θ / (cos θ·(1−k) + k) ]²,  k=(m+1)²/8 # Smith-Schlick 幾何遮蔽
    specular_brdf = D·F·G / (4 cos²θ)
    specular_term = specular_brdf·cos θ

**幾何項（LiDAR 1/R² + 水平高斯光束）**：

    geometric_term = peak_photons · beam_weight(j) · (R_ref/R)² · optics_constant

    received = (diffuse_term + specular_term) · geometric_term   （miss → 0）

> 低粗糙度 + 近垂直（θ→0）時 Beckmann D 暴增 → 物理上的 **glare / pile-up 來源**。
> 數值保護：cos⁴θ 分母在掠射角會爆炸，以 `cos_safe = clip(cosθ, 1e-6, 1)` 夾住，並在 cosθ≈0 時將鏡面歸零。

## 與舊 digital twin（sim_system3.py）對照

| 面向 | 本模型 | sim_system3 |
|---|---|---|
| 漫反射 | Lambertian | Oren-Nayar |
| 鏡面 | Cook-Torrance（Beckmann/Smith/Fresnel） | 同（Beckmann） |
| 向量化 | ✅ | ❌（per-ray 迴圈） |
| 數值/校正 | cos⁴ 保護、optics_constant | rx_gain/auto_scale hack |

折衷理由：鏡面用嚴謹微面元（論文可引用、是 glare 本源），漫反射保持簡單 Lambertian。

## 驗證

**角度掃描（Beckmann lobe vs roughness）**
![angle sweep](../results/debug/optics/debug_optics_angle_sweep.png)

- 鏡面（log 軸）：m 越小波瓣越窄越高（0.05→只在近垂直 ~15° 內、0.4→寬至 ~65°）→ 能量集中 vs 散開的權衡正確。
- 漫反射：四條 roughness 曲線重疊（Lambertian 不依賴 m），沿 cos θ 衰減，0° 處 = (1−F0)·ρ_diff = 0.14。

**強度分解（diffuse / specular / total）**
![intensity](../results/debug/optics/debug_optics_intensity.png)

| 物體（5m HR, 28m 背景） | diffuse | specular | 比例 |
|---|---|---|---|
| HR_cube (ρ0.95, m0.08) | 5947 | **244295（97%）** | 比背景亮 ~245× |
| 背景 (ρ0.50) | 1021 | 0（ρ_spec=0） | 1× |
| 近垂直 cosθ>0.99 | 2417 | 40980 | ← 眩光 |
| 傾斜 cosθ<0.90 | 662 | 4.6 | ← 鏡面瞬間崩塌 |

> 結論：HR 鏡面物體比漫反射背景亮數百倍，是**正常且必要**的眩光物理。

## 校正後
`optics_constant=0.01`（背景 28m 校正）：28m Lambertian walk ≈ −3cm,符合 §6.2 的 1–3cm;近距 HR 重度飽和→強 glare。校正工具 `tools/calibrate_optics.py`。
