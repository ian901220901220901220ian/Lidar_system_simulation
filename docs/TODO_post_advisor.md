# TODO — 專案待辦（唯一優先序清單；源自 2026-06-10 教授討論，進度更新 2026-08-07）

> 來源:與教授討論報告後的 8 點結論。
> 每點:**結論** → **具體 TODO** → **我的想法**(含風險與作法建議)→ **影響範圍**。
> 優先序標記:🔴 高(改變 benchmark 數字或可信度核心)/ 🟡 中(報告/圖表強化)/ 🟢 低(術語/小修)。

---

## 🔜 下一步主線（更新 2026-08-28）

> **本節是唯一的優先序清單。**
> ✅ **benchmark 重建鏈已全部完成**(2026-08-11):forward model 校正定案、四演算法同規則重調、
> B4 重訓裝機、S5 場景與判定準則修正、B3 平面選取修正 → `results/benchmark.csv`(45 列)、
> 24 圖、d_min sweep、120 張分布評估**全部是最新且可引用**。數字見 STATUS §1 + 記憶
> [[benchmark-2026-08-final]]。**主線現在轉到論文寫作。**

### 🔴 P0 — 收尾（很短，先做完）
1. ✅ **tag `digital-twin-v2` 已打**。(✅ `CALIBRATION_LOG.md` 已補附錄 A **與附錄 B**;
   **正文與附錄衝突處以附錄為準**)
1b. 🔜 **把兩張保真度圖升格成 Ch5 正式圖 5-15 / 5-16**:目前是 `results/debug/real_calibration/`
   下的除錯字級,且 `results/` 是 **gitignored**(圖與 CSV 都不進版控,只能由 tools 重生)。
   要進論文需套 `plots/ch5_style.py` 出大字版、移到 `figures/`、登記 `FIGURES.md`。
   生成器:`tools/twin_fidelity_miou.py`、`tools/twin_vs_real_hr_panel.py`。
1c. 🔜 **`FIGURES.md` 補登記 Ch6 的 13 張圖 + 新的 fig6-14**(除眩光成果圖),
   並把 fig5-10 的 🟡 改成 🟢。目前追蹤表完全沒有 Ch6 的條目。
2. ✅ **S4 完整環境光退化曲線已跑**(2026-08-11)。**揭露一個必須誠實處理的結果**:
   OURS 在 10000 kcps 乾淨崩潰(rmse 7.150 = B1),且 **OURS 與 B4 對環境光非單調、
   都在 3000 最佳 = 各自被調校的點附近**。成因結構性:`echo_valid_thr ∝ ambient`。
   B3 因閘門是相對量而最穩健。→ 論文寫成「絕對 vs 相對門檻的架構取捨」+ 明確 future work
   (硬體即時量測 ambient 更新 noise_floor)。詳見 STATUS §1 與 CH6 §6.5.2。
2b. **(選用)補跑 S4 的 recall/mIoU**:目前 `s4_ambient_sweep.csv` 只有 `depth_rmse`
   與 `valid_fraction`。

### 🔴 P1 — 論文寫作（主線）
3. 🔜 **正在進行:用 Claude chat 生成 Ch5/Ch6/Ch7 內文**(工作流見 [[thesis-generation-workflow]])。
   三個對話 A=Ch5、B=Ch6、**C=Ch7 必須等 A/B 正文完成**。每章生完**拿 `results/*.csv` 逐格核對數字**。
   ✅ Ch5 大綱 §5.7/§5.9 已改寫成校正後版本;Ch6 大綱含全部最終數字。
3b. **寫 Ch6 內文**,大綱已備妥 `docs/CH6_results_outline.md`(三層架構:案例→分布→極限)。
   **§6.1 / §6.2 / §6.10 / §6.11 現在就能寫**(方法、物理層、失效模式、效度威脅,不依賴新數字)。
   頭牌 = **§6.2 回波存活的共同極限 + 2σ 定律**([[echo-survival-shared-limit]]、
   [[two-sigma-resolution-law]]):把「我調了參數」升級成「我量出了系統的物理極限」。
4. **寫 Ch5 內文**(`docs/CH5_digital_twin_outline.md`,14 圖已完成)。§5.7 加校正一節 + 效度威脅
   (P2 的 #8/#9/#10)。**B4 已重訓,原本「沿用校正前權重」的威脅條目要改寫成正面證據**:
   用校正前孿生訓練的模型在校正後世界從最佳掉到最差(2.919 vs 0.196)→ 孿生保真度確實影響結論。
5. 🟡 **消融實驗:數據 ✅ 已跑完,但還沒寫進 Ch6 §6.8**(`tools/ablation_ours.py`
   → `results/ablation_ours.csv`;⚠️ `CH6_results_outline.md` §6.8 仍寫「目前沒有」,要改)。
   結果:兩層 Stage 3 有效(眩光場景 mean rmse 2.36 vs 單層 3.41、recall 0.883 vs 0.780)、
   distance-adaptive I_sat 有效(固定 N>>2 掉到 3.37);但 **cond_A/B/C 移除後逐位元不變**
   (no_condA 甚至略好),`peak_2` 順序約束只在 S3 發作 → **五個設計元素有三個沒被 S1–S6 考驗到**。
   **這件事要照實寫**,並補一張消融圖(fig6-15)。
5b. 🔜 **Ch5 §5.7 插入「成像層級的一致性驗證」段落**:內文已備妥
   `docs/ch5_imaging_consistency_paragraph.md`(~330 字 + 圖 5.15/5.16 圖說),
   餵 Claude chat 用的 prompt 在 `docs/prompt_ch5_calibration_validation.md`。
   ⚠️ 使用者論文的圖說編號寫「圖 4.x」、內文寫「圖 5.x」,插入前要先統一。
6. **報告敘事全面重寫**:`docs/PAPER_KNOWLEDGE_BASE.md`、`REPORT.md` §3、所有 PPTX 產生器
   都要依新數字重來(舊數字全部失效)。

### 🟡 P2 — 已識別的模型缺口（誠實記錄,不修,寫進 Ch5 效度威脅）
7. **HR 垂直 halo**:實測 7 px、模型只有 2 px → 疑似高通量下的**列間串擾**,是另一個機制。
8. **`beam_uniform=True`**(非均勻光束未擬合)。與 PSF 寬度互相補償,本批資料無法區分。
9. **σ 的角度 vs 像素換算歧義**:強各向異性反而暗示可能是 32 通道間的電性串擾。
10. **dataset 的 T7–T9 stripe 仍是 3–8 px**(低於 2σx),**刻意不改** —— dataset 是分布樣本,
    含低於解析極限的案例是合理壓力測試。但 §6.4 分析時**必須標明**,不可讀成一般性能落差。

### 🟡 P3 — 未決問題（等使用者/硬體）
11. **Excel 的 FOV 21.9°×18.3° 與推導的 3.49° 差約 6 倍** → 待釐清。
12. **近距場景**:`i_sat_shifts` 的 near zone(<4.1 m)**完全沒被 S1–S6 約束**,目前是物理外推,
    而實機目標就在 3.0 m。需要一個近距場景才能重掃。可與「#6 擬真硬體場景」合併(需硬體規格)。

### 🟢 P4 — 順手
13. **#2 術語**:全專案 `hardware-reducible` → `hardware-friendly`。
14. **d_min(R, 角度) 的完整 sweep**:目前 `sweeps.py --lateral` 只有 axis-aligned;
    benchmark 有四個 roll 角但 sweep 沒有。

**已完成不再列**:#1 veiling、#1b optics 重校、#3 BRDF 圖、#5 radar、#8 取消 S6 sweep、120 張評估、
Ch2/Ch3/Ch4/Ch5 全部論文圖、2026-08 實機校正與 OURS 兩層版。

---

## 📊 進度總覽（2026-06-19）
- ✅ **#1 移除 veiling**(非物理,已砍)
- ✅ **#1b optics 重校**(optics_constant 0.047 + ambient 4200 SNR=4 + retro_scale 0.11;60 pytest 全過)
- ✅ **#8 取消 S6 sweep**(深度解析度=TDC 決定,與演算法無關)
- 🟡 **#4 roll 部分完成**(PLANE/DISK roll + S5 benchmark 四角度 ✅;完整 d_min 角度 sweep + dataset roll ⏳)
- ✅ **#3 BRDF roughness 圖**(`tools/show_brdf_roughness.py` → `optics_brdf_roughness.png`;m=0.04 mirror … m=0.8 chalk 材質標示 + specular lobe + SPAD count + pile-up 註解)
- ✅ **#5 radar 圖**(2026-06-22):`evaluation.plots.radar_chart()`,5 軸(移除 ghost-free,使用者要求),全軸外圈=越好 → `figures/radar_performance.png`。
- 🟡 **#7 報告重構**:U-Net 架構圖 ✅;**新 23 頁報告 `20260622_project_report.pptx` ✅**(圖帶動+繁中講稿+表格放大);舊報告產生器/CLAUDE.md 散文仍待依新數字重寫。
- 🟡 **#2 術語**:新報告已用 hardware-friendly;**全專案替換仍待做**(CLAUDE.md §5.3、舊 `build()` 44 頁版、stage1 圖標題仍有 hardware-reducible)。
- ➕ **額外完成(早 session)**:S3 右物→HR 圓柱、retro channel、**B3 優化(depth_rmse+mIoU 處處 ≥ OURS)**
- ➕ **額外完成(2026-06-22)**:**120 張 data_preview 全面評估 ✅**(`tools/eval_preview.py`,見上方主線)。
- ⏳ **未做**:#6 擬真硬體場景(需硬體規格)、#4 完整 d_min(R,角度) sweep。
- ✅ **dataset 已重生**(2026-06-16,**7703 張、12 類**含 T11 + T7-9 roll;新 forward model;train/val/test=5502/1100/1101)。
- ✅ **B4 已重訓裝機**(2026-06-16)→ benchmark + 24 圖 + REPORT 用新 B4 重生。ghost 暴降、**mIoU 在 S3/S5/S6 最佳**(recall 仍 < B3)。
- ⚠️ **報告 PPTX 待重生**:修正兩處數字錯後(S5 rot0 B2 9.4→9.2、誇大 10–16×),因檔案開在 PowerPoint 未能重生 → **關閉後重跑 `python -m tools.build_report_pptx`**。

---

## 1. 🔴 釐清 veiling effect 的背後物理 —— 不確定就移除

**結論**:要搞清楚 veiling 的物理成因。它**很可能是那篇 UDF(Xie 2025)自己系統的問題**所造成,因為**我們的系統沒有觀察到這個現象**。不知道成因就不要硬加。

**TODO**
- [x] 查 Xie 2025 對 veiling 的物理推導 / 量測條件 → 判定為「手動注入、無法從我們 trigger-probability+optics 第一性原理導出」。
- [x] 對照 forward model:確認 veiling 是手動第三層,與 digital-twin 主張衝突。
- [x] **移除 veiling 層**(2026-06-15,commit `ecd4acd`):`spad_model.py` veil 注入、`is_veil_affected` GT、`config.py` veil_* keys、`tools/show_veil.py`/`compare_veil_beam.py` 全刪;新增 `tools/verify_veiling_removed.py` 做 before/after 檢查。
- [ ] ⏳ **重跑 benchmark + 重生結果圖**(待 optics 重校後一起做,見下「校正債」)。

**我的想法**
- 這點最關鍵,是**科學誠信**問題,而且和我們報告自己的「Why a digital twin」主張直接衝突 —— 我們才剛說「不要把假設烤進模擬器,否則沒意義」,但 veiling 正是手動烤進去的一層。pile-up / blooming 我們能從 trigger-probability + 光學導出,veiling 不行。
- **風險**:移除 veiling 會改變天花板故事。B3(UDF)的設計本來就是撈 veil 鬼影,veiling 在場時 B3 佔便宜;移掉後 B3 的優勢可能縮小 → **對 OURS 其實可能更有利**(剩 pile-up+blooming 是 OURS 的主場)。但無論結果偏哪邊,移掉沒物理根據的層都讓比較更乾淨。
- **作法建議**:先做「有/無 veiling」兩版 benchmark 對照,量化它到底撐起多少 B3 優勢,再決定。這也直接回應記憶裡的 `sim-tuning attack 風險`。

**影響範圍**:`simulator/spad_model.py`、`ground_truth.py`、benchmark.csv、**所有結果圖與報告數字**、報告 blooming/veiling 那頁。

---

## 1b. 🔴 Optics 重校債(NEW,2026-06-15)—— dataset/benchmark 重生的前置阻塞

**背景**:同一批工作裡也修了反射模型(monostatic 物理正確化 + 新 retro channel,commit `3461ee3`):
Fresnel→F0 常數、Smith G→Beckmann、**Lambertian 補 1/π**、反光標誌改用獨立 retro 增益(F0≈0.04 + `rho_retro`≈8)取代「低 m 鏡面假裝 retro」。`validate_optics()` 全斷言 PASS(含頭號斷言:θ=10° retro 仍 glare、specular 已死)。

**問題**:1/π 讓**純漫射背景牆變暗約 π 倍**,但 `optics_constant` 數值依當時約定**沒動** → 28m 牆 count(~75)貼著 ambient floor → **4 個物理驗證測試從 60 全過變 fail**:
`test_b1_strongest::test_flat_scene_central_quantization_limited`(RMSE 0.231>0.20)、
`test_b2_oscfar::test_flat_scene_central_detected_and_accurate`(cov 0.82<0.95)、
`test_spad_model::test_lambertian_walk_in_literature_range`(28m walk 7.98cm)、
`test_spad_model::test_pileup_walk_grows_with_proximity`(near<far 反轉)。
**這不是 bug,是預告的校正債。**

**TODO**(順序固定,**dataset 生成必須排在這之後**)
- [x] 重校 `OPTICS_CONFIG['optics_constant']` 0.01→**0.047**(walk +2.9cm@28m,Tontini 1-3cm)。
- [x] `ambient_kcps` 3000→**4200**(28m 牆對比 SNR=signal/floor=**4**,使用者定的標準)。
- [x] **60 pytest 全過**、benchmark + 報告圖已重生(2026-06-15)。
- [x] retro 比例:加全域 `retro_scale=0.11`(face-on HR retro 93%→60%,使用者要求);`rho_retro` 維持膜等級。
- [ ] ⏳ 重生 dataset(retro/牆亮度都會進 7000 張)→ **見下方「下一步」**。

**影響範圍**:`config.py`(optics_constant/ambient/retro_scale)、benchmark.csv、所有結果圖、dataset。✅ 除 dataset 外全部完成。

---

## 2. 🟢 術語:hardware-reducible → hardware-friendly

**結論**:沒有「hardware-reducible」這種寫法,文法怪。改成 **hardware-friendly**。

**TODO**
- [ ] 全專案替換 `hardware-reducible` → `hardware-friendly`:報告產生器(`tools/build_report_pptx.py`)、`stage1_ours_pipeline.png` 圖標題(`tools/report_stage1_figures.py`)、CLAUDE.md、相關註解。

**我的想法**:同意,hardware-friendly 才是業界標準說法。純文字替換,零風險,順手做。

**影響範圍**:報告 OURS 那兩頁、pipeline 圖、CLAUDE.md §5.3 附近。

---

## 3. 🟡 光學:用不同物體比較 reflection vs scattering 的能量分布與 count 差異

**結論**:reflection(specular)和 scattering(diffuse)的能量分布,可以用**不同物體**去看差值。BRDF 的 **m(roughness)從小到大** 掃(目前只固定 0.05),看能量分布差異 **以及它們造成的 count 數差異**。

**TODO**
- [x] 光學研究圖 `tools/show_brdf_roughness.py` → `results/figures/optics_brdf_roughness.png`。
- [x] m ∈ {0.04, 0.1, 0.3, 0.5, 0.8} 各標材質(mirror / glossy paint / brushed metal / rough concrete / chalk)。
- [x] 上排 Cook-Torrance specular lobe vs 角度;下排 specular 占比(93%→3%)+ 實際 SPAD 峰值 count(+ diffuse 基線 + pile-up dip 註解)。
- [ ] ⏳ 接到報告 optics 頁(報告重構時一起,見 #7)。

**我的想法**
- 很好的「專業度」圖,也是另一條 simulator validation:證明我們的光學模型對材質參數有**物理上正確的反應**(低 m → 鏡面尖 → 強 blooming;高 m → 漫射 → 不 bloom),順便解釋「為什麼 HR 會炫光」。
- `roughness` 欄位已存在(見記憶 `optics-model-decision`),技術上可行、相對獨立、風險低。
- **建議**:count 差異用「中心像素峰值 count vs m」一條曲線最直觀,能呼應 pile-up 飽和。

**影響範圍**:新增 `tools/` 圖腳本 + 報告 optics 頁;不動 benchmark。

---

## 4. 🔴 S5 解析度:物體要能旋轉(roll,非 tilt),量斜向解析度

**結論**:S5 目前物體全是正橫/正直的 stripe。要讓物體能**旋轉(roll,平面內)**,不用 tilt。斜方向的解析度**應該會下降**。**dataset 要重新改。**

**TODO**
- [x] 升級 raycaster 支援平面內 roll 旋轉(`roll_deg` 加在 PLANE/DISK,commit `e2a3df2`;BOX/CYLINDER 暫不支援)。
- [x] S5 benchmark 加角度維度:`s5_rot{0,30,60,90}` 各一列+一張 depthmap(commit `cfa42f2`)。各向異性已驗證(blooming x-only → rot90 最易解、rot0 最難)。
- [ ] ⏳ 加角度維度到**完整 d_min(R) sweep**(`sweeps.py --lateral` 目前只有 axis-aligned;可加 angle)。
- [ ] ⏳ 重生 dataset 時把 roll 加進 `scene_factory.py` T07/T09(橫向型)→ **見下方「下一步」**。
- [ ] (選用)圓柱 in-plane roll(ray→local 變換;對 TODO #6 護欄/橫桿場景有用)。

**我的想法**
- 物理上對:line-scan 是 1D 水平掃描,斜 stripe 投影到掃描軸後等效間距變小 → 解析度各向異性、斜向變差。這會讓 S5 故事更完整、更接近真實。
- 教授特別說 **roll 不用 tilt**,簡化很多:只需在影像平面旋轉 stripe(2D 旋轉),不必動到 out-of-plane 幾何 / 法向量重算。
- **風險/成本**:仍要改 raycaster + 重生 dataset(~10GB),是這批裡工程量第二大的。建議先用解析法在現有 raycaster 加「stripe 角度」參數,不必做通用旋轉。
- **預期結果**:d_min(45°) > d_min(0°)(45° 最差),可做成 d_min vs 角度 的小圖,很有說服力。

**影響範圍**:`simulator/geometry.py`(raycaster)、`scene_factory.py`(T07/T09)、dataset 重生、S5 圖。

---

## 5. 🟡 效能總圖:多指標合成「六角(radar)性能圖」

**結論**:看效能時把多個指標合在一起做一張 **radar / 六角圖**(latency, mIoU, RMSE, resolution, …),再對各場景描述,讓人一目了然得到清楚結論。

**TODO**
- [ ] 做每演算法一個多邊形的 radar chart,軸建議:**latency、depth RMSE、mIoU、lateral resolution(d_min)、background recall、FLOPs(或 blooming width)** 共 6 軸。
- [ ] 全部正規化到 [0,1] 且**統一「外圈=越好」**(latency / RMSE / d_min / FLOPs 要反向)。
- [ ] 放進報告結果區當總結頁,再逐場景敘述。

**我的想法**
- 非常贊成,正好解決「結論不夠一目了然」。radar 圖把 5 個演算法的取捨一眼看完(OURS 在 latency 軸爆出、後處理在精度軸爆出)。
- **陷阱提醒**:radar 圖面積會被「軸的順序」和「正規化方式」誤導;latency / FLOPs 跨數量級要先取 log 再正規化,否則 OURS 會把整圖壓扁。軸順序要刻意安排(相關的放一起)。
- **建議**:每演算法一張或全部疊一張都做,挑清楚的用。

**影響範圍**:新增 `evaluation/plots.py` 函式 + 報告新總結頁;讀現有 benchmark.csv(若 #1 改了數字要重生)。

---

## 6. 🔴 S1~S6 要加入「現實硬體實作場景」—— 這才是 digital twin 的價值

**結論**:最後的測試場景(S1~S6)要加入**現實生活中硬體實作會遇到的場景**,這樣才有 digital twin 的價值。

**TODO**
- [ ] 定義目標硬體的真實規格(FPGA 平台 + 實際 LiDAR 的 range / FOV / 解析度 / 掃描率)。
- [ ] 設計 1~2 個**貼近實際部署**的場景:例如道路場景同時有反光路牌(HR)+ 行人(normal)+ 護欄 + 遠景,距離 / 尺寸按真實比例。
- [ ] 納入 benchmark(可由現有 dataset 的 **T10 open_road** 升級而來)。

**我的想法**
- 這是**最具戰略性**的一點。現在 S1~S6 是合成壓力測試(單 HR、stripe…),很乾淨但「人造」。要撐起「digital twin」這個詞,必須有一個**對應真實部署**的場景,證明 sim→real 的橋接,工業界才買單。
- T10 open_road 已是種子,但它不在 benchmark 裡。建議把它(或一個新的擬真道路場景)正式納入 S 系列。
- **前置依賴**:要先跟你確認「目標硬體到底是什麼規格」(FPGA 型號、實際 LiDAR 模組),場景才能對得上 —— 這點我需要你給資訊。

**影響範圍**:`simulator/scenes.py` 新場景、benchmark、報告結果區 + 「Why digital twin」可加強。

### 需要使用者提供的量測資訊(2026-06-27 索取 —— 拿到才能建擬真場景)
> 目的:把模擬參數對齊一組「真實要實作的硬體 + 真實要量的場景」,讓 S 系列其中一個是 sim→real 可信橋接。
> 標 ⭐ = 可信度關鍵、現有 config 預設不夠真;其餘可暫用現有預設(見 `config.py`/STATUS §3)。

**A. 目標硬體平台**
- ⭐ FPGA 型號(Xilinx/AMD 哪顆;決定 latency/資源論述)。
- ⭐ 實際 LiDAR 模組型號 / 自製平台(下面 B 多數可從其 datasheet 抄)。

**B. 感測器 / 光學規格(對齊 `SYSTEM_CONFIG`)**
- ⭐ FOV:水平 × 垂直(度)。目前模擬 10°×10°。
- ⭐ 角解析度 或 每線點數 × 掃描線數(↔ H×W);目前 128×128。
- ⭐ 量測距離範圍 max_range(m)+ 深度解析度;目前 30m / 0.375m·bin(bin 2.5ns、T=80)。
- 掃描率 / 幀率(Hz、每幀脈衝數 N_pulses);目前 N_pulses 概念值,frame-rate 未建模。
- 雷射:波長(905/1550nm)、峰值功率或每量測脈衝數、脈衝寬度(ns)。
- SPAD:陣列、PDP、dead-time(ns)、fill factor、timing jitter(ns)、TDC bin 寬。
  目前 pdp 0.01 / dead 20ns / fill 0.3 / jitter 1ns / bin 2.5ns(可沿用,但若有實測更好)。

**C. 場景內容(每個物體都要這 4 項 → 才能寫進 `scenes.py` / `scene_factory.py`)**
- 物體種類清單(建議道路場景:反光路牌 HR + 行人 normal + 護欄 + 車輛 + 路面 + 遠景牆/天空)。
- 每物:① **真實尺寸**(寬×高 m)② **距離**(m)③ **反射率 ρ**(且註明是否 **retroreflective** 反光材料)④ **相對位置 / 是否互相遮擋**。
- ⭐ 反光路牌/車牌請特別標「retro」(走 retro channel,不是一般高 ρ)。
- 參考真實 ρ(若你沒實測可用):柏油路 ~0.1、水泥 ~0.3–0.4、行人衣物 ~0.1–0.4、白牆 ~0.5–0.8、反光標誌=retro(等效極高)。

**D. 環境**
- ⭐ 室內/室外、環境光強度(klux 或 ambient kcps);目前 ambient 4200(室外牆 SNR≈4)。
- 大氣/天候(晴/雨/霧;若要可暫不建模,先註明)。

---

## 7. 🟡 報告架構調整 —— 字太多造成注意力疲勞;加架構示意圖

**結論**:敘述讓觀眾抓不到重點(例如 U-Net 那邊**應該要有架構示意圖**)。你個人覺得**敘述方式沒問題**,問題是**字太多讓教授注意力疲勞**。

**TODO**
- [ ] 畫 **MiniUNet 架構示意圖**(encoder–bottleneck–decoder 方塊 + skip connections + channel 數),取代 B4 那幾頁的純文字。
- [ ] 把文字密的概念頁(B4 input/training、ceilings、eval setup…)改成「**圖/示意 + 標題式短句**」,砍字數、留重點。
- [ ] 維持現有敘述風格,只降低每頁文字量。

**我的想法**
- 診斷正確:不是風格問題,是**文字體積**。我們上一輪已經把「圖太小」拆頁了,但純文字頁還是偏密。原則改成:**每頁都要有一個視覺錨點**,bullet 砍成標題式。
- U-Net 架構圖我可以用 matplotlib / graphviz 畫(和 forward_chain、ours_pipeline 同風格),一致性好。
- 這點和 #5(radar)、#3(BRDF 圖)方向一致:**多圖少字**。

**影響範圍**:報告產生器 + 新增架構圖腳本;不動 benchmark。

---

## 8. 🟢 S6 的 sweep 不用做 —— 深度解析度由 TDC 決定,與演算法無關

**結論**:S6 的 ΔR sweep **不用做**。深度(range)解析度是 **TDC 決定**的,跟演算法無關。

**TODO**
- [x] **取消** S6 完整 ΔR_min sweep(已決定不做);S6 單一代表場景保留在 benchmark。
- [x] 報告若提 depth resolution,講「= c·bin_width/2,硬體 TDC 上限,所有演算法共用」。

**我的想法**
- 完全正確而且很銳利。深度解析度 = c·bin_width/2 是**硬體(TDC bin 寬)屬性**,所有演算法吃同一組 bin → ΔR_min 對大家是同一個地板,sweep 不會區分演算法、沒有資訊量。
- 對比 **S5 橫向解析度**:那個**確實**和演算法有關(echo selection + 空間邏輯 cond_C),所以 S5 sweep 有意義、S6 沒有。這個區分本身就是報告裡一句好說法。
- 直接砍掉一個待辦,省事。

**影響範圍**:移除 STATUS §9 待辦;報告 depth-resolution 措辭。

---

## 我的整體想法（三條主軸）

1. **可信度 > 數字好看**(#1 veiling、#6 擬真場景):這兩點是把專案從「我自己做的好看模擬」升級成「可信的 digital twin」的關鍵。veiling 若沒物理根據就該移除,哪怕會動到天花板故事;擬真場景則是 sim→real 的證明。**建議最先做 #1**,因為它會改 benchmark 數字,後面 #5 radar、報告數字都依賴它。
2. **演算法 vs 硬體的界線要講清楚**(#8、#4):#8 說「深度解析度是 TDC 的、不關演算法」,#4 說「橫向解析度會被角度影響、和取樣有關」—— 這兩點合起來正好是一個漂亮的論述:**哪些極限是硬體給的、哪些是演算法能改善的**。OURS 的賣點就站在「演算法能改善的那一側」。
3. **多圖少字**(#7、#5、#3、#2):報告層面全部指向同一件事 —— 用示意圖 / radar / BRDF 圖 + 標題式短句取代大段文字,並修掉怪術語。風險低,但很吃工。

**建議執行順序**:#1(查+決定是否移除,先做,會改數字)→ #2(術語,順手)→ #8(砍待辦,順手)→ #3 / #6(光學圖 / 擬真場景,需要你給硬體規格)→ #4(raycaster + dataset 重生,工程量大)→ #5 / #7(等數字定了再做總結圖與架構圖)。

**需要你提供**:#6 的目標硬體真實規格(FPGA 型號、實際 LiDAR range/FOV/解析度),場景才能對得上。
