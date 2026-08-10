# CLAUDE.md — LiDAR 眩光偵測與多重回波濾波模擬專案

> 本檔案供 Claude Code 自動讀取。所有討論用**繁體中文**;函式命名用英文,註解可中文。

---

## 1. 專案目標

建立一套 Python 模擬環境,實作並比較 **5 個演算法**在 SPAD-based 1D Line-Scan LiDAR 上對抗高反射眩光(glare / pile-up / blooming)的能力。

- **論文題目**:1D 線掃描光達平台之自適應眩光偵測與多重回波濾波硬體架構:高保真數位孿生驗證
- **本階段任務**:純 Python 模擬,產出 5 個演算法的量化比較與論文用圖表。FPGA 實作為後續階段。
- **核心賣點**:OURS 是 **single-pass in-histogram pipeline**(硬體即時,μs 級 latency),accuracy 接近 post-processing 方法(B3/B4),latency 接近 naive baseline(B1/B2),且具備獨家的 **background recall** 能力。

---

## 2. 技術棧與環境

- **語言**:Python 3.10+
- **核心套件**:NumPy(向量化優先)、SciPy、Matplotlib、Open3D(僅幾何引擎)
- **DL 套件**:PyTorch(僅 B4 訓練時用,可在 Google Colab 跑)
- **硬體目標平台**:FPGA(Xilinx / AMD)—— 因此 OURS 的所有運算必須可化約為**加法、比較、位移**,禁止浮點除法與排序(見 §5.3)。

---

## 3. 目錄結構

模組必須分離:simulator / algorithms / evaluation 各自獨立,互不依賴對方內部實作。

```
project/
├── CLAUDE.md
├── config.py                  # 全域參數(解析度、bin 數、雷射、雜訊參數)
├── simulator/
│   ├── __init__.py
│   ├── scene.py               # Scene 定義 (物體列表 + 背景)
│   ├── geometry.py            # 解析幾何 raycasting (平面/方塊/圓柱)
│   ├── optics.py              # 反射 + 散射模型 (specular + diffuse + 角度依存)
│   ├── spad_model.py          # SPAD 物理引擎 (trigger probability + dead-time + jitter)
│   ├── histogram.py           # 累積成 per-pixel histogram
│   ├── ground_truth.py        # GroundTruth dataclass + 場景轉 GT 邏輯
│   └── scenes.py              # 6 個預定義測試場景
├── algorithms/
│   ├── __init__.py
│   ├── base.py                # AlgorithmBase 抽象類別 (統一 I/O 介面)
│   ├── b1_strongest.py        # B1: Strongest-Echo (naive baseline)
│   ├── b2_oscfar.py           # B2: OS-CFAR (classic detection)
│   ├── ours.py                # OURS: Adaptive Glare Detection + Multi-Echo (主角)
│   ├── b3_udf.py              # B3: UDF (Xie 2025) point cloud post-processing
│   └── b4_unet.py             # B4: mini U-Net DL post-processing (§5.5;非 PointNet)
├── training/
│   ├── __init__.py
│   ├── dataset.py             # 訓練資料生成器 (給 B4 用)
│   ├── train_b4.py            # B4 訓練腳本 (Colab-friendly)
│   └── checkpoints/           # 訓練好的權重
├── evaluation/
│   ├── __init__.py
│   ├── metrics.py             # 所有 metric 計算
│   ├── runner.py              # 跑所有演算法 × 所有場景,收集結果
│   └── plots.py               # Matplotlib 出圖 (論文用)
├── tests/
│   ├── test_spad_model.py
│   ├── test_optics.py
│   ├── test_b1_strongest.py
│   ├── test_b2_oscfar.py
│   ├── test_ours.py
│   ├── test_b3_udf.py
│   └── test_b4_unet.py
└── results/                   # 輸出圖表與 .csv 數據
```

---

## 4. 統一資料介面

所有演算法繼承 `AlgorithmBase`,**最終輸出統一為 depth_map[H, W]**,以便公平比較。

```python
# algorithms/base.py
from dataclasses import dataclass
from enum import Enum
import numpy as np

class AlgorithmCategory(Enum):
    PRE_PROCESSING = "pre"     # B1, B2, OURS - 吃 histogram
    POST_PROCESSING = "post"   # B3, B4 - 吃 depth_map (來自 B1)

@dataclass
class FrameResult:
    depth_map:   np.ndarray   # (H, W) float, 預測距離 (m)
    valid_mask:  np.ndarray   # (H, W) bool, 哪些 pixel 有有效預測
    glare_flag:  np.ndarray   # (H, W) bool, OURS 有, 其他全 0
    latency_us:  float        # 演算法跑完一張 frame 的時間 (μs)
    flops_per_frame: int      # 演算法 FLOPs 計數

class AlgorithmBase:
    name: str
    category: AlgorithmCategory
    
    def process_frame(self, input_data) -> FrameResult:
        """
        Pre-processing 演算法 input_data = histogram[H, W, T]
        Post-processing 演算法 input_data = depth_map[H, W] (來自 B1 輸出)
        """
        raise NotImplementedError
```

**單位約定**:
- 距離一律先以 `bin_idx` 表示,最後用 `bin_to_meter(bin_idx)` 轉公尺
- `d_meter = bin_idx * bin_width_ns * 1e-9 * c / 2`,`c = 3e8 m/s`
- `bin_width_ns` 從 config 讀取

---

## 5. 五個演算法規格

### 5.1 B1 — Strongest-Echo (Naive Baseline)

**定位**:工業界最低基準,證明「什麼都不做」有多糟

**Category**:PRE_PROCESSING
**Input**:histogram[H, W, T]
**Output**:depth_map[H, W]

**演算法**:
```python
def process_frame(self, histogram):
    depth_bin = np.argmax(histogram, axis=-1)  # (H, W)
    depth_map = bin_to_meter(depth_bin)
    valid_mask = np.max(histogram, axis=-1) > self.noise_threshold
    return FrameResult(depth_map, valid_mask, ...)
```

**FLOPs 估計**:O(H × W × T) 比較操作
**Latency 估計**:per pixel 一次 argmax

---

### 5.2 B2 — OS-CFAR (Classic Adaptive Detection)

**定位**:經典 detection-based 方法,展示「自適應門檻 + 多目標魯棒」仍不足以處理 glare(因為是 single-target 輸出框架)

**Category**:PRE_PROCESSING
**Input**:histogram[H, W, T]
**Output**:depth_map[H, W]

**演算法**:
```
for each pixel (i, j):
    for each CUT bin k:
        refs = histogram[i, j, k-w_half:k-guard] ∪ histogram[i, j, k+guard:k+w_half]
        sorted_refs = sort(refs)
        Z = sorted_refs[k_idx]              # 第 k 階序統計量
        threshold = alpha * Z
        detection[k] = histogram[i, j, k] > threshold
    
    # 合併連續 detection 成 clusters
    clusters = merge_consecutive_detections(detection, histogram[i, j, :])
    
    # 取最強 detection 當輸出 (single-target 框架的本質)
    if len(clusters) > 0:
        depth_map[i, j] = strongest_cluster_bin → meter
    else:
        depth_map[i, j] = invalid
```

**參數(放 config)**:
- `N_train = 16` (2 的冪)
- `N_guard = 2`
- `k_idx = 12` (3N/4)
- `alpha = 4.0` (初始,後續 ROC sweep 調整)

**注意**:OS-CFAR 用 `np.sort()` 是 OK 的(它本來就需要 sorter,正是要凸顯它的硬體成本)

---

### 5.3 OURS — Adaptive Glare Detection + Multi-Echo Filtering ⭐ 主角

**設計準則(硬體友善)**:no division, no sorting, fixed latency。除法一律用位移近似,平均用 2 的冪次 bit-shift。

**Category**:PRE_PROCESSING
**Input**:histogram[H, W, T]
**Output**:depth_map[H, W], glare_flag[H, W]

**四階段 pipeline**(per-pixel: Stage 0-2;cross-channel: Stage 3):

```
[Stage 0] Robust Noise Floor (per-pixel)
─────────────────────────────────────────
noise_floor = min( mean(h[0:10]), mean(h[T-10:T]) )
echo_valid_thr = K_sig × noise_floor × cm_size
# K_sig = 4 (初始值, ROC sweep 後調整)
# cm_size = 5 (CoM 視窗大小)

[Stage 1] Top-2 Echo Search (per-pixel, CoM-domain)
───────────────────────────────────────────────────
S[b] = sum(h[b : b + cm_size])    # sliding CoM sum, b in [0, T-cm_size]
is_peak[b] = (S[b] > S[b-1]) ∧ (S[b] > S[b+1]) ∧ (S[b] > echo_valid_thr)
{peak_1, peak_2} = TOP-2 of {S[b] | is_peak[b]} BY COUNT
# ⚠️ peak_2 必須滿足 peak_2.bin > peak_1.bin(2026-08-11 新增)
#    背景依定義在遮蔽它的表面後面,所以更近的峰不可能是背景。
#    少了這條,寬 PSF(σx=6.97px)會讓相鄰物體的回波滲進彼此,
#    cond_B 就把「鄰居物體」當背景撈走(S3:HR 圓柱 99.4% 被撒到人體柱)。
#    硬體成本 = 一個比較器。
# peak_1.count >= peak_2.count
# peak_1.bin / peak_2.bin 各自記錄位置

[Stage 2] Distance-Adaptive I_sat (per-pixel, LUT)
──────────────────────────────────────────────────
d_first_m = peak_1.bin * bin_width_ns * 1e-9 * c / 2
if   d_first_m < 10:  I_sat = N_pulses >> 2    # 25%
elif d_first_m < 20:  I_sat = N_pulses >> 4    # 6.25%
else:                 I_sat = N_pulses >> 6    # 1.5%
# 對應 LiDAR 方程 1/R² 衰減

[Stage 3] TWO-LAYER Glare Decision (trigger, then edge-bounded region recovery)
───────────────────────────────────────────────────────────────────────────────
# 為什麼分兩層:blooming halo 不均勻,外緣較暗 -> cond_A 在那裡過不了門檻,
# 但那些像素確實是眩光。單層設計讓「偵測」和「範圍」共用一個門檻而互相打架:
# 拉高就丟掉 halo 邊緣,放低就誤撈乾淨像素。拆開後門檻可以維持嚴格
# (halo 裡有一個通道觸發就夠),範圍改由幾何連續性決定並停在真正的物體邊界。
# 「Strict conditions trigger once; continuity defines the extent.」

link[c] = |peak_1[c].bin - peak_1[c+1].bin| <= delta_T   # 通道 c 與 c+1 在同一表面

--- Layer 1: trigger (逐通道,嚴格) ---
cond_A = peak_1.count > I_sat            # 主峰飽和
cond_B = peak_2.count > echo_valid_thr   # 次峰非雜訊
cond_C = link[c-1] OR link[c]            # 至少一側鄰居在同一表面(非孤立雜訊峰)
trigger[c] = cond_A AND cond_B AND cond_C

--- Layer 2: edge-bounded region recovery ---
# 從 trigger 通道往左右展開,直到 link 斷掉(= 物體邊界)為止。
# 等價於取 link 連通分量;同一區域內多個 trigger 視為同一區,只掃一次。
region = link 連通分量中含有任一 trigger 的那些通道
for c in region:
    if cond_B[c]:  depth = peak_2.bin -> meter;  glare_flag = 1   # 撈回背景
    else:          depth = peak_1.bin -> meter
# 注意:區域內「不」重測 cond_A —— 暗的外緣正是它過不了的,而撈回它就是目的。

**Latency**:前端固定管線 91 cycles + Layer 2 有界列掃描 40 cycles = 131 cycles
@100MHz = **1.31 μs**(整列 32 通道的 peak_1 同時建好,故為固定成本,與 frame 大小無關)。

(以下為單層舊版,已被上述取代;`OursAdaptiveGlare(two_layer=False)` 仍可重現)
───────────────────────────────────────────────────────────────
# 重要: 32 channel 的 peak_1.bin 是一整個 row 同時建好的
# 所以 Stage 3 的鄰居比較不會增加 latency

for each pixel (i, j):
    # Per-pixel conditions
    cond_A = (peak_1[i,j].count > I_sat[i,j])              # 主峰飽和
    cond_B = (peak_2[i,j].count > echo_valid_thr[i,j])     # 次峰非雜訊
    
    # Cross-pixel spatial correlation (利用 row 內鄰居)
    delta_T = 2  # bins, 對應 ~0.75m 容差
    G_left  = |peak_1[i,j].bin - peak_1[i,j-1].bin| <= delta_T
    G_right = |peak_1[i,j].bin - peak_1[i,j+1].bin| <= delta_T
    cond_C  = G_left OR G_right
    # 物理意義: 至少一側鄰居跟我打在同一物體上 → 暗示我這個位置真的有大型物體
    # 如果鄰居跟我距離差很多 → 我可能是孤立的雜訊 peak, 不該觸發 glare 切換
    
    # 邊界處理: 最左/最右 channel 只看單側鄰居
    if j == 0:    cond_C = G_right
    if j == W-1:  cond_C = G_left
    
    # Decision
    if cond_A AND cond_B AND cond_C:
        depth_map[i,j]  = peak_2[i,j].bin → meter    # 撈回背景
        glare_flag[i,j] = 1
    else:
        depth_map[i,j]  = peak_1[i,j].bin → meter    # 一般 strongest
        glare_flag[i,j] = 0
```

**已知 multi-echo 深度**(實作時保留擴充點):
目前 Stage 3 只用到 peak_1/peak_2 的「絕對強度」與「位置關係」。實作時請在 Stage 1 末尾預留:
```python
energy_ratio = peak_2.count / peak_1.count  # 計算但暫不用於決策
```
方便 Phase 2 升級為真正的 multi-echo fusion(能量比加入 cond_B 的權重)。

**已知盲區**(在 evaluation 中量化,不是修掉):
同深度、橫向相鄰的兩個 HR 物體,當間距 d 小於系統角解析度時會被合併。這是**橫向解析度極限**,用 §7 的 resolution sweep 場景量化 `d_min(R)`。

**可調參數**(全部放 config):
- `K_sig` (**2.0**,2026-08-09 重掃裝機。窗口只有 1.2 倍寬且兩側都是同一個 PSF 造出來的:光往外漏成 halo(真牆第二峰 ~1082,**要過**)、往內漏進物體輪廓(邊緣假牆 ~894,**不能過**,否則物體邊緣被丟到背景)。thr 必須落在 (894, 1082) → K_sig ∈ (1.70, 2.06))
- `cm_size` (預設 5)
- `delta_T` (預設 2 bins;同時是 cond_C 與 Layer 2 展開的連續性判準)
- 距離 zone 切分點 (**4.125 / 11.625 m** = bin 11 / 31,見 fig4-6)
- `i_sat_shifts` (**[3, 4, 4]**,2026-08 重掃;near zone 未被 S1–S6 約束)

**FLOPs 估計**:O(H × W × T) sliding sum + O(H × W) 條件比較
**Latency 估計**:fixed pipeline 91 + 40 cycles @ 100MHz = 1.31 μs (見 Stage 3 兩層說明)

---

### 5.4 B3 — UDF (Xie 2025 Applied Sciences) Point-Cloud Post-Processing

**定位**:同領域(SPAD glare suppression)但不同處理層級(點雲後處理)的代表

**Category**:POST_PROCESSING
**Input**:histogram[H, W, T] → extract top-K(=4) echoes → **多重回波點雲** (x,y,z,intensity)。
**不是** B1 塌縮深度 —— B1 在 halo 丟掉的「背景第二峰」正是 B3 撈回的關鍵(沒它就贏不了)。
**Output**:cleaned depth_map[H, W]

**演算法**(實作見 `algorithms/b3_udf.py`):
```
Step 0: Extract top-K echoes per pixel → multi-echo point cloud (x, y, z, intensity)
Step 1: Intensity Threshold
─────────────────────────────
for each echo p:
    if p.intensity < I_thr:  drop from `valid` (dim noise points)

Step 2: MSAC Background-Plane Fit
─────────────────────────────────
MSAC over ALL echoes; 在 inlier 數 >= 0.5×最佳者的候選平面中取「最遠」的 = 背景幾何
# ⚠️ 不是取「支撐最多」(2026-08-11 修正)。眩光會製造前景點:blooming 把亮標的的
#    回波複製到整片 halo,背景回波則被遮擋+削弱 → 前景平面的 inlier 可能真的比較多
#    (實測 S5:4.5m 前景 7545 vs 28m 牆 5755)。取眾數會鎖到前景,B3 便退化成 B1。
#    背景是「最遠的表面」,與 OURS 的 peak_2 方向約束是同一條物理。
each echo → inlier (on background plane) / outlier (foreground or ghost in front of it)

Step 3: Occlusion-based Recovery (核心)
────────────────────────────────────────
# 物理判據: 不透明物體 OCCLUDES 背景 → 該像素「沒有」背景回波;
#           bloom/range-anomaly 是「疊」在仍可見的背景上 → 該像素「保有」背景回波。
#           (veiling 層已移除 2026-06-15;另:recover 需背景回波 >= recover_bg_frac×牆亮度,避免撈到前景物體邊緣的微弱背景縫,見 STATUS)
for each pixel:
    if pixel has an on-plane background echo:    # 近返回是 ghost
        recover → background-plane distance
    else:                                        # 真實不透明物體
        keep the strongest (real) echo
Output: reproject → cleaned depth_map[H, W]
```

**參數(放 config)**:
- `I_thr_ratio` = 0.05 (5% of max intensity)
- `msac_inlier_thr_m` = 0.05
- `front_tol_m` = 1.0 (近返回比背景平面近多少才算 ghost)
- `msac_iters` = 100
- `K`(echoes / pixel) = 4

**FLOPs 估計**:O(K·H·W·T) 抽回波 + O(N_points·msac_iters) 平面擬合
**Latency 估計**:batch 後處理,per frame ms 級(無即時管線)

---

### 5.5 B4 — mini U-Net DL Post-Processing

**定位**:DL 後處理代表,跟 B3 同層級但用 learning-based

**Category**:POST_PROCESSING
**Input**:多重回波 **channel 網格** (top-3 echo × (depth, intensity) = 6ch;channel0 = B1 strongest depth)
**Output**:residual → depth_map[H, W] = clip(B1_depth + residual × max_range_m)

**架構**(**mini U-Net,grid CNN —— 非 PointNet**:資料是 128×128 line-scan 網格,
CNN 用空間鄰域;PointNet 會丟掉空間結構。實作見 `training/models.py`):
```python
class MiniUNet(nn.Module):                     # 3-level U-Net, base=24, ~0.5M params
    # in_ch = 2*K 多重回波 channels (=6), out_ch = 1, residual=True
    def forward(self, x):                      # x: (B, 6, 128, 128)
        e1 = self.e1(x); e2 = self.e2(pool(e1)); b = self.bott(pool(e2))
        d2 = self.d2(cat(up2(b), e2)); d1 = self.d1(cat(up1(d2), e1))
        return torch.tanh(self.out(d1))        # residual: 對 B1 的深度修正量 [-1,1]
        # 最終 depth = clip(B1_depth + tanh_out * max_range_m);背景修正量≈0
```

**訓練資料生成**(`training/dataset.py` + `training/b4_data.py`):
```python
# 每場景存 histogram + GT;多重回波 channels 由 histogram derive(不另存):
X = histogram_to_input(histogram, cfg, K_ECHO)      # (6, H, W), X[0] = B1 depth
target = (gt_depth - X[0] * max_range) / max_range  # residual target (背景≈0)
```

**訓練設定**(Google Colab / 本機 CPU,詳見 STATUS §7 + 記憶 b4-training-decisions):
- 訓練集 / 驗證集 / 測試集:**5000 / 1000 / 1000**(正式集 7000,已生成)
- Loss: **純 masked L1**(`--glare_weight` 預設 0.0)。residual 設計本身已解決 loss 失衡(乾淨/背景 target≈0、只有眩光像素帶修正量),純 masked L1 即可用。
- 加權版 `_weighted_masked_l1`(眩光像素加權 1+GLARE_W)為**備選**;雖一度 sweep 建議 GLARE_W=40,但**加權會在正常區 over-correct(亂抓乾淨像素)→ 否決**。
- Optimizer: Adam, lr=1e-3;residual(tanh)輸出;batch 16
- **裝機=純 masked L1 初版 `b4_unet.pt`**(只在炫光區動作、乾淨像素零損傷;`tools/compare_b4_versions.py` 比對選定,2026-06-08 使用者確認)

**訓練資料生成腳本**:`python -m training.dataset --num_scenes 7000 --output data/`

**FLOPs 估計**:~0.6 GFLOP mini U-Net forward
**Latency 估計**:batch 後處理(整幀 U-Net forward),GPU ~30 ms per frame

---

## 6. Simulator 環境

### 6.1 Forward Model

```
1. Scene Definition (scene.py)
   - Object list: [{type, position, size, rho_specular, rho_diffuse}, ...]
   - Background wall at fixed Z

2. Geometry: Analytical Raycasting (geometry.py)
   - 平面/方塊/圓柱解析計算
   - rays_per_pixel = 4 (2×2 子光線, 處理 mixed-pixel)
   - 1D Gaussian beam profile (line-scan, 水平方向高斯能量分布)
   - 輸出: t_hit, normal, material_id per ray

3. Optics: Reflection + Scattering (optics.py) ⭐
   - Specular + diffuse 兩成分
   - 角度依存 (cosine law for diffuse, BRDF-style for specular)
   - 不是簡單線性: photon_received = laser_power × ρ
   - 而是: P_received = (ρ_spec × spec_factor + ρ_diff × cos(θ)) × geometric_term

4. SPAD Physics Engine (spad_model.py) ⭐ 核心
   - Intensity → trigger probability (不是線性疊加!)
   - Non-paralyzable dead-time model
   - Geiger saturation (每脈衝最多觸發一次)
   - Inhomogeneous Poisson process
   - Jitter (Gaussian, σ from config)
   - Ambient kcps (整張共用)
   
   Per-pulse trigger probability at bin k:
       P(trigger at bin k) = λ_k × exp(-Σ_{j<k} λ_j × Δt)
       where λ_k = intensity_at_bin_k × PDP × FF × bin_width

5. Histogram Accumulator (histogram.py)
   - 累積 N_pulses 次的觸發事件
   - 輸出 histogram[H, W, T]
```

### 6.2 為什麼這比「無腦加 Poisson noise」專業

論文 Section 4 必須說明三點(以擋住「自說自話」的質疑):

1. **Trigger probability 而非光子數線性疊加**:對應 Tontini 2024 推導的 inhomogeneous Poisson process
2. **Non-paralyzable dead-time**:造成 pile-up (早期 bin 高估、後期 bin 低估)
3. **反射散射光學模型**:不是單一反射率乘光功率,而是 specular + diffuse + 角度依存

**Simulator Validation**(在 Section 4 加小節證明):
- 在 single-target Lambertian 場景下,walk error 應在 1-3 cm 範圍(對應 Tontini 文獻)
- Blooming pattern 在 retroreflective 物體上應有 15-20 cm 橫向延伸(對應商規 LiDAR 量測)
- noise 隨 ambient_kcps 增加的 degradation 趨勢應符合 SPAD 文獻

### 6.3 系統參數(config.py)

```python
SYSTEM_CONFIG = {
    # --- Resolution ---
    'H': 128,                    # vertical pixels
    'W': 128,                    # horizontal pixels  
    'T': 80,                     # time bins per histogram
    'rays_per_pixel': 4,         # 子光線數, 2×2 grid
    
    # --- TDC / Timing ---
    'bin_width_ns': 2.5,         # TDC LSB
    'max_range_m': 30.0,         # T × bin_width × c / 2
    'jitter_ns': 1.0,            # SPAD timing jitter (Gaussian)
    
    # --- Laser ---
    'laser_pulses': 10000,       # N_pulses per frame
    'laser_pulse_width_ns': 5.0, # FWHM
    'peak_photons': 1e6,         # 中心 pixel 的 peak photons
    'beam_divergence_deg': 0.1,
    'gaussian_sigma_normalized': 0.4,  # DOE 高斯分布 sigma
    
    # --- SPAD ---
    'dead_time_ns': 20.0,        # non-paralyzable dead-time
    'pdp': 0.01,                 # photon detection probability (lowered 0.05->0.01 for de-saturation; see STATUS)
    'fill_factor': 0.3,
    # --- Lens PSF (2026-08 實機校正;單一固定高斯,不 gate 不分層) ---
    'psf_sigma_x_px': 6.97,      # 9.53 mrad
    'psf_sigma_y_px': 1.39,      # 1.91 mrad(舊值 0 已被實機推翻)
    'bloom_threshold_photons': 0.0,   # 0 = 整幀一次卷積
    'glare_contamination_frac': 0.20, # GT is_glare_affected 門檻
    
    # --- Ambient ---
    'ambient_kcps': 3000.0,
    
    # --- Scene ---
    'background_z_m': 15.0,
    'fov_x_deg': 30.0,
    'fov_y_deg': 30.0,
    
    # --- Reproducibility ---
    'random_seed': 42,
}

ALGORITHM_CONFIG = {
    'ours': {
        'K_sig': 2.0,             # 2026-08-09 重掃裝機(thr=1050;窗口 (894,1082) 見 §5.3)
        'cm_size': 5,
        'delta_T_bins': 2,        # 同時是 Stage 3 Layer 2 展開的連續性判準
        'zone_short_max_m': 4.125,   # bin 11
        'zone_mid_max_m': 11.625,    # bin 31
        'i_sat_shifts': [3, 4, 4],
    },
    'oscfar': {
        'N_train': 16,
        'N_guard': 2,
        'k_idx': 12,
        'alpha': 4.0,
    },
    'udf': {
        'I_thr_ratio': 0.05,
        'msac_inlier_thr_m': 0.05,
        'ellipse_sigma_mult': 2.5,
        'knn_neighbors': 20,
    },
    'b4_pointnet': {   # key 名沿用歷史,實際模型是 mini U-Net(§5.5)
        'hidden_dim': 256,
        'lr': 1e-3,
        'epochs': 50,
        'batch_size': 16,
    },
}
```

### 6.4 Ground Truth 結構(ground_truth.py)

```python
from dataclasses import dataclass
import numpy as np

@dataclass
class GroundTruth:
    # --- 幾何 GT ---
    true_distance:        np.ndarray   # (H, W) 真實距離 (m)
    surface_normal:       np.ndarray   # (H, W, 3)
    object_id:            np.ndarray   # (H, W) 0=background, 1, 2, ...
    
    # --- 材質 GT ---
    true_reflectivity:    np.ndarray   # (H, W) ρ
    is_hr:                np.ndarray   # (H, W) bool, ρ > 0.7
    
    # --- Mixed-pixel 結構 ---
    is_mixed_pixel:       np.ndarray   # (H, W) bool
    n_layers:             np.ndarray   # (H, W) int, 1 or 2
    layer_distances:      np.ndarray   # (H, W, 2) fg / bg
    layer_reflectivities: np.ndarray   # (H, W, 2)
    
    # --- 評估專用 ---
    is_glare_affected:    np.ndarray   # (H, W) bool, HR PSF 影響區
    
    # --- 環境參數 ---
    ambient_kcps:         float
    laser_pulses:         int
```

---

## 7. 測試場景(6 個)

### S1: Flat Background(健全性檢查)
- 場景:只有 15 m 遠的牆,ρ=0.5,無 HR 物體
- 目的:確認無 glare 時所有演算法都正常
- 預期:5 個演算法 Depth RMSE 都 < 1 cm

### S2: Single HR Target(基準 glare 場景)
- 場景:15 m 牆 + 5 m 處 50×50 cm HR 方塊 (ρ=0.95)
- 目的:測試 HR 物體 blooming 抑制能力(邊緣自然會有 mixed-pixel)
- 預期:OURS blooming 最窄,Background Recall 最高

### S3: Multi-Object Scene(複雜場景)
- 場景:15 m 牆 + 三個物體
  - 5 m 處 HR 交通標誌 (ρ=0.95)
  - 8 m 處 中等反射人體柱 (ρ=0.4)
  - 12 m 處 HR 反光錐 (ρ=0.9)
- 目的:測試多目標、不同距離、不同反射率
- 預期:OURS mIoU 領先

### S4: Ambient Light Sweep
- 場景:S2 + ambient_kcps 從 100 → 100000
- 目的:測試各演算法在背景光下的退化
- 預期:OURS 在 ~100 kcps 開始退化(L1 limitation)

### S5: Lateral Resolution Sweep ★(教授要求)
- 場景:同距離 R 上放兩條 HR stripe (5 cm 寬, ρ=0.95),間距 d 變化
- Sweep:
  - R ∈ [3, 5, 7.5, 10, 15] m
  - d ∈ [50, 30, 20, 15, 10, 8, 6, 4, 2, 1] cm
- 判定:中間區域 depth 是否報出背景距離(可解析)
- 輸出:`d_min(R)` 表格 × 5 個演算法

### S6: Range Resolution Sweep
- 場景:同水平位置前後兩個 HR 方塊,深度差 ΔR 變化
- Sweep:
  - 前景距離固定 5 m
  - ΔR ∈ [5, 3, 2, 1.5, 1, 0.5, 0.3, 0.1] m
- 判定:OURS 是否能在 peak_1 + peak_2 中同時抓到兩個物體
- 輸出:`ΔR_min` 表

---

## 8. Performance Metrics

| 指標 | 計算方式 | 優先級 |
|---|---|---|
| **Depth RMSE (全 pixel)** | sqrt(mean((d_pred - d_gt)²)) | ⭐⭐⭐ |
| **Depth RMSE (mixed-pixel only)** | 只算 is_mixed_pixel=True | ⭐⭐⭐ OURS 主場 |
| **Background Recall** | OURS 切換到 peak_2 後與背景距離吻合率 | ⭐⭐⭐ OURS 獨家 |
| **mIoU (object segmentation)** | IoU vs GT object_id | ⭐⭐⭐ |
| **Latency (μs / frame)** | sequential operation count × cycle time | ⭐⭐⭐ OURS 賣點 |
| **FLOPs (per frame)** | 演算法執行的浮點/整數運算總數 | ⭐⭐⭐ |
| **Ghost Point Count** | depth error > 50cm 的 pixel 數 | ⭐⭐ |
| **Blooming Width** | HR 邊緣外側假物體像素橫向延伸 | ⭐⭐ |
| **Edge MAE** | HR 邊緣 ±3 pixel 的距離誤差 | ⭐⭐ |

**Latency 計算規則**:
- 不要只用 Python wall-clock(NumPy 向量化會誤導)
- 用「每 pixel 所需的 sequential 運算步數 × 模擬 cycle time」計算
- 同時也記錄 wall-clock 供參考

**所有結果輸出**:
- 數值:`results/benchmark.csv`
- 圖表:`results/figures/*.png`(每個場景一張對比圖)

---

## 9. 程式撰寫規則

1. **模組化**:simulator / algorithms / evaluation 嚴格分離
2. **向量化優先**:NumPy 向量運算取代 for loop(除非模擬硬體 sequential 行為時刻意保留)
3. **函式英文命名,註解中文**
4. **每模組都要有 `tests/` 下的單元測試**(pytest)
5. **OURS 硬體約束要在程式中體現**:除法寫成 `>> n`、平均用 2 冪次、不用 `np.sort()`
6. **可調參數集中在 `config.py`**,禁止 hard-code 魔術數字
7. **可重現性**:所有隨機過程用 `np.random.RandomState(seed)`,seed 從 config 讀
8. **圖表**:Matplotlib,每張獨立函式、可單獨呼叫、存 `results/figures/`

---

## 10. 常用指令

```bash
# 跑全部測試
pytest tests/ -v

# 跑單一演算法 × 單一場景(debug 用)
python -m evaluation.runner --algo ours --scene s2_single_hr

# 跑完整 benchmark(5 演算法 × 6 場景)
python -m evaluation.runner --all

# 生成 B4 訓練資料
python -m training.dataset --num_scenes 7000 --output data/

# 訓練 B4(建議 Colab)
python -m training.train_b4 --data data/ --epochs 50

# 生成論文圖表
python -m evaluation.plots --from results/benchmark.csv
```

---

## 11. 實作順序(給 Claude Code)

階段一:Simulator 基礎(必須先完成,後續演算法都依賴)
1. `config.py` 
2. `simulator/scene.py` + `simulator/geometry.py`(解析 raycasting)
3. `simulator/optics.py`(反射散射模型,**這是專業度關鍵**)
4. `simulator/spad_model.py`(SPAD trigger physics,**這是專業度關鍵**)
5. `simulator/histogram.py` + `simulator/ground_truth.py`
6. `simulator/scenes.py`(6 個場景)
7. `tests/test_optics.py` + `tests/test_spad_model.py`(物理驗證,跑 §6.2 三個檢查)

階段二:演算法(依複雜度排序)
8. `algorithms/base.py`
9. `algorithms/b1_strongest.py` + `tests/test_b1_strongest.py`(最簡單,先用來測 simulator)
10. `algorithms/ours.py` + `tests/test_ours.py`(主角,Stage 0-3 完整)
11. `algorithms/b2_oscfar.py` + `tests/test_b2_oscfar.py`
12. `algorithms/b3_udf.py` + `tests/test_b3_udf.py`(需 point cloud)
13. `algorithms/b4_unet.py`(架構先寫好,訓練放後面)

階段三:訓練 B4
14. `training/dataset.py`(用 simulator 生成訓練資料)
15. `training/train_b4.py`(Colab notebook 或本地 PyTorch)

階段四:Evaluation
16. `evaluation/metrics.py`(所有 metric 計算)
17. `evaluation/runner.py`(跑 5×6 矩陣)
18. `evaluation/plots.py`(論文圖表)

**重要原則**:
- 每完成一個模組,先確保單元測試通過再進下一個
- 不要一次寫完全部才測試
- Simulator 階段一完成後,先用 B1 跑一張圖確認 forward model 合理(GT vs Real 對比圖)

---

## 12. 與使用者互動規則

1. 所有討論用**繁體中文**
2. 程式碼註解可中文,但函式/變數名英文
3. 不確定的物理參數或 corner case,**主動問使用者**,不要自己 hard-code
4. 每完成一個階段,主動展示產出(test 結果、範例輸出圖),等使用者確認再進下一階段
5. 遇到「OURS 演算法的設計決策」相關問題,優先以本檔案 §5.3 為準,有疑問再問