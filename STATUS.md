# STATUS.md — 專案進度快照（單一最新版）

> **新對話續接**:讀 `CLAUDE.md`(規格)+ 本檔(現況)即可無痛接手。模組細節見 `docs/`(README + 01~06,中文)。
> **慣例**:`.py` 全英文;`docs/`、`.md`、對話用中文。每模組 `__main__` 有 debug checkpoint → `results/debug/<module>/`。
> **git**:`C:\Program Files\Git\cmd\git.exe`(shell PATH 沒有,用完整路徑);沿用直接 commit 到 main 的工作流。
> **PyTorch**:B4 需要。**torch 2.12 在本機 Windows DLL 載入失敗 → 已裝 `torch==2.4.1+cpu`(正常)**。CPU 即可(100 張不用 GPU)。
> 最後更新:**2026-06-04** — B4 mini U-Net 完成並進 benchmark、dataset 改 11 類結構化生成器(+disk/部分重疊/stripe)。**60 pytest 全過**。

---

## 0. 進度總覽
- **階段一 Simulator：✅** (forward model 全鏈 + HR-gated blooming + veiling 環帶 + DISK primitive)
- **階段二 Algorithms：✅ 6/6**:`base`+`B1`+`B2 OS-CFAR`+`OURS`+`B3 UDF`+`B4 mini U-Net`(全部進 runner)
- **階段三 Training：🔵 框架完成**:11 類結構化 dataset 生成器 + B4 訓練 pipeline 跑通(100 張 smoke)。**待:生 5000 + 正式訓練**
- **階段四 Evaluation：✅** (`metrics`+`runner`+`plots`+`report`+`sweeps`,common-valid 公平比較,5 演算法)
- 測試:`pytest tests/ -q` → **60 passed**

### 演算法定位
| | 類別 | 吃什麼 | 一句話 |
|---|---|---|---|
| **B1** Strongest | pre | histogram | 平台關抗炫光(CoM 抽最強回波);眩光下整片鬼影 |
| **B2** OS-CFAR | pre | histogram | 經典自適應偵測;single-target 只鎖最強峰=鬼影 → 精度≈B1、latency 16×/FLOPs 64× |
| **OURS** ⭐ | pre | histogram | single-pass in-histogram;Stage0-3 用第二峰即時撈背景。**B1 級延遲** |
| **B3** UDF | post | **多重回波點雲** | 幾何後處理天花板:top-4 回波→MSAC 背景平面→遮擋判據撈回。**最準** |
| **B4** U-Net | post | **多重回波 channels** | DL 後處理:mini U-Net(264K 參數,非 PointNet)。目前欠訓練(smoke) |

---

## 1. 最新 Benchmark（S1–S6,depth_rmse m,common-valid）

| 場景 | B1 | B2 | OURS | B3 | B4(smoke) |
|---|---|---|---|---|---|
| S1 Flat | 0.13 | 0.07 | 0.13 | 0.13 | ~0.13 |
| **S2** Single-HR | 3.62 | 3.62 | 1.39 | **0.20** | 2.18 |
| **S3** Multi-Obj | 2.82 | 2.73 | 1.56 | **1.20** | 2.36 |
| S4 Ambient(=20000) | 11.7 | 11.7 | 11.7 | 11.7 | 15.0 |
| **S5** Lateral | 9.63 | 9.51 | 4.50 | **0.43** | 4.59 |
| **S6** Range | 3.63 | 3.50 | 1.99 | **0.32** | 2.10 |

**故事**:含眩光 **B3 最準 > OURS > B1≈B2**;**OURS 用 B1 級延遲拿到接近天花板的精度**(賣點);B2 付排序代價零增益;**B4 目前 smoke(100張/25ep)只贏 B1/B2、輸 OURS/B3**(欠訓練+domain gap+絕對深度回歸抹糊背景 → ghost count 爆高)。Latency:B1≈OURS 1.3e4μs;B2 2.1e5;B3 6.9e4;B4 ~3e4(GPU 估計)。
重生:`python -m evaluation.runner --all` → `python -m evaluation.report --with-plots`(注意 Excel 別開著 csv)。

---

## 2. S1–S6 場景(詳見 `docs/06_scenes.md`)
通用:128×128、FOV 10°、背景牆 28m、**雷射 uniform**、bin 0.375m。眩光分層(只繞 HR):HR 表面→blooming(同深度 halo ~6px)→veiling(halo 外緣 4px 環帶,鬼影散 5–18m)。
- **S1** flat 無眩光(健全檢查) **S2** 單 HR 方塊@5m(主場) **S3** 多物:5m HR標誌+8m 人體柱(非HR)+12m HR**平板**(原圓柱錐太暗,改正對平板才炫光)
- **S4** ambient sweep(benchmark 取重度退化點 20000;完整 `sweeps.py --ambient`) **S5** 橫向 stripe 間距 d(d_min) **S6** 前後堆疊 HR ΔR(ΔR_min)
- ⚠️ S5/S6 benchmark 只放單一 representative case;**完整 d_min(R)/ΔR_min sweep 尚未做**。

---

## 3. 關鍵參數(`config.py`)
H/W 128, T 80, bin 2.5ns(0.375m/bin), max_range 30m, FOV 10°, bg 28m。
**beam_uniform=True**(雷射均勻,取代高斯)。**pdp 0.01**, fill 0.3, dead 20ns。**ambient 3000**(floor~75/bin、28m SNR~6)。
psf_sigma_x 1.5(energy-shell), **bloom_threshold 30**(現只當寬度分層,gate 改 HR 材質,見 §5)。
**veiling**: frac 0.02 / guard 5 / band 4 / dpp 1.6 / jitter 6 / σx 4 + **只灑背景**(ring & peak<bloom_thr)。
OPTICS: optics_constant 0.01, **specular_scale 1.0**。
OURS: **K_sig 2.5**, **i_sat_shifts [3,4,5]**, **zone 4/20**, cm_size 5, delta_T 2, noise_floor=ambient count(75)。
B2: **alpha 2.0**。B3 udf: I_thr 0.05, inlier 0.05m, front_tol 1.0m, msac_iters 100, K=4。

---

## 4. 重要設計決策（別推翻）
1. **echo=CoM**(`base.sliding_window_sum`+`com_bin`),對齊硬體 `TDC_platform_v5.v`,非 argmax。硬體 glare 決策(edge-deletion)使用者說錯→Python cond_A/B/C 不照硬體。
2. **B1=平台關抗炫光**(與 OURS 共用 CoM)→ 非眩光像素 B1≡OURS。B1/OURS 永遠輸出深度(無 invalid)。
3. **OURS noise_floor=已知 ambient count**(不從 bin 估)。
4. **B3 吃多重回波點雲**(非 B1 塌縮深度;B1 丟掉 halo 的背景第二峰→B3 沒它就贏不了)。**遮擋判據**:有背景回波=鬼影→撈回實測背景;不透明物體遮背景→保留。乾淨背景/物體不碰。
5. **B4=mini U-Net(grid)非 PointNet**(資料是 128×128 網格,CNN 用空間鄰域;PointNet 丟掉)。輸入=多重回波 channels(top-3 深度+強度=6ch,channel0=B1)。輸出目前=絕對深度(**待改 residual**)。
6. **mIoU=depth-layer**(同深度物體合併成層;tol=MATCH_TOL_M 0.75 吸收 pile-up walk)。完美預測天花板 ~0.97。
7. **眩光分層 gate=HR 材質**(`hr_pixel_mask`,GT 與渲染共用),非強度門檻(否則暗的遠 HR 不 bloom、近的亮 normal 會 bloom)。強度只決定 bloom 寬度。

---

## 5. Forward model 眩光分層（`spad_model.py`）
**只有 HR 物體(rho>0.7)是 bloom/veil 源**(`hr_pixel_mask`)。三層:
1. **Blooming**:HR 源同深度橫向暈開(energy-shell 亮源更廣),~6px halo。
2. **Veiling**(Xie 2025):HR halo **外緣 4px 環帶**(形態學 x-only dilation,內側 5px 免疫→OURS 照常撈背景),每像素疊 range-anomalous 鬼影(延遲∝離邊距+jitter→深度散 5–18m)。**只灑背景像素**(不污染鄰近正常物體;2026-06-04 修)。GT 標籤 `is_veil_affected`。出圖 `tools/show_veil.py`、`tools/compare_veil_beam.py`。
3. **Range anomaly**:靠 pile-up walk。

---

## 6. Dataset（11 類結構化生成器,2026-06-04 改版）
`training/scene_factory.py`(11 類,每類**強制不變量**)+ `training/dataset.py`(每類各自子資料夾、T0 少、train/val/test、manifest 記 factors、per-type montage)。`.npz` 存 **histogram(超集)+GT(含 is_veil_affected)**;**多重回波點雲 derive 不存**。
類型:T0 flat / T1 單HR / T2 單normal / T3 2HR重疊 / T4 HR前+normal後重疊(眩光遮弱目標⭐) / T5 2normal重疊 / T6 多物 / T7 2HR橫向stripe / T8 2normal橫向 / T9 HR+normal橫向 / T10 開放道路。
不變量:重疊型=前物對齊後物影像欄+**部分重疊**(overlap_frac 0.35–1.0,非總是大包小);橫向型=細高 **stripe**+間距(含次像素=解析度極限);HR 型必含 HR。
形狀:**box / disk(圓/橢圓,新增 DISK primitive)/ cyl**。**旋轉(roll/tilt)未加**(需升級 raycaster,待辦)。
指令:`python -m training.dataset --num_scenes 100 --viz`。目前 `data/` 有 100 張(驗證用);結構圖 `data/dataset_structure.png`(v3)。**data/ 已 gitignore**。

---

## 7. B4 mini U-Net（`training/` + `algorithms/b4_unet.py`）
- `models.py` `MiniUNet`(3 層,base 24,264K 參數)。`b4_data.py`(histogram→多重回波 channels + GT target/mask)。`train_b4.py`(masked-L1,報 val depth RMSE vs B1)。
- weights:**`training/checkpoints/b4_unet.pt`**(gitignore)。`algorithms/b4_unet.py` 載入推論→FrameResult,runner 有保護式註冊(torch+ckpt 在才註冊)。
- **smoke 結果**:100 張/25ep,val RMSE 1126→186cm(贏 B1 254)。但 benchmark 上欠訓練(見 §1)。
- **改善 B4(下一步)**:① **改預測 residual**(對 B1 修正量,背景≈0,修掉 ghost 爆高/背景抹糊)② 生 5000 + 多 epochs ③ 選配 glare-mask 輔助輸出。

---

## 8. 已知問題 / 待修
1. ✅ veiling-on-pillar(已修:veil 只灑背景)。✅ S3 遠 HR 不 bloom(已修:錐→平板)。✅ bloom gate 改 HR 材質。
2. **B4 欠訓練**:smoke 100張 → 輸 OURS/B3;需 §7 的 residual+5000+重訓。
3. **OURS↔B3 差距大**(B3 0.20 vs OURS 1.39):非「OURS 接近 B3」;待決定強化 OURS or 接受 B3=ceiling。
4. **latency model**:OURS 報 13ms(序列估計)與 §1「μs 級 pipelined」賣點對不上 → 需改 latency model 反映平行/管線。
5. **REPORT.md §3 散文**寫死舊數字(表格正確)。**CLAUDE.md §5.4 仍寫「B3 吃 B1」、§5.5 寫 PointNet** → 待同步(實際 B3 多重回波、B4 U-Net)。
6. **sim-tuning attack 風險**:大量手調旋鈕;補 blooming-width 對齊文獻、別在評估場景調參。

---

## 9. 下一步(建議序)
1. **改 B4 residual + 生 5000 + 重訓 + 重生 benchmark**(拿正式 B4 數字)。
2. **rotation geometry**(roll/tilt;raycaster 轉物體座標系)→ dataset 更豐富後再重生 5000。
3. **S5/S6 完整 d_min(R)/ΔR_min sweep**(教授交付物;仿 `sweeps.py --ambient`)。
4. 修 latency model;同步 CLAUDE.md §5.4/5.5、REPORT 散文。

---

## 10. 檔案
**simulator/**:scene(+DISK/make_disk)、geometry(raycast+DISK intersect+unproject/plane_range)、optics(Lambertian+Cook-Torrance)、spad_model(pile-up+dead-time+Geiger+HR-gated bloom+veiling)、histogram(+hr_mask)、ground_truth(+is_veil_affected+hr_pixel_mask)、scenes(S1-S6)
**algorithms/**:base(+extract_top_k_echoes)、b1_strongest、b2_oscfar、ours、b3_udf(多重回波)、b4_unet(U-Net wrapper)
**training/**:scene_factory(11類)、dataset(結構化+montage)、b4_data、models(MiniUNet)、train_b4、checkpoints/(gitignore)
**evaluation/**:metrics(depth-layer mIoU)、runner(5 演算法,b4 保護式)、plots、report、sweeps
**tools/**:show_veil、compare_veil_beam、sweep_isat_zones、sweep_specular_isat、tune_oscfar_alpha、dataset_structure_diagram(v3)、calibrate_optics、probe_*
**tests/**(60):geometry/optics/spad_model/ground_truth/b1/b2/ours/b3/dataset
