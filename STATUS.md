# STATUS.md — 專案進度快照（單一最新版）

> **新對話續接**:讀 `CLAUDE.md`(規格)+ 本檔(現況)即可無痛接手。模組細節/公式/驗證圖見 `docs/`(README + 01_config~06_scenes,中文)。
> **慣例**:所有 `.py` 一律**全英文**(docstring/註解/訊息);`docs/`、`.md`、與使用者對話用**中文**。每模組 `__main__` 有 debug checkpoint,輸出存 `results/debug/<module>/`。
> **git**:已是 repo;git.exe 在 `C:\Program Files\Git\cmd\git.exe`(現有 shell PATH 沒有,用完整路徑)。每階段 commit。
> 最後更新:階段四 evaluation 完成 + simulator 重新校正(PDP/blooming/specular),**44 pytest 全過**。

---

## 0. 進度總覽（CLAUDE.md §11 四階段）
- **階段一 Simulator：✅ 100% 完成**（含本輪重新校正:見下方「最近校正」）
- **階段二 Algorithms：🔵 4/6**（`base` + `B1` + `B2 OS-CFAR` + `OURS` 完成;B3/B4 未開始）
- **階段三 Training：🔵 dataset 完成**(`training/dataset.py`);需用新 config 重生;`train_b4.py` 未開始
- **階段四 Evaluation：✅ 完成**(`metrics.py` + `runner.py` + `plots.py` + `report.py`,公平 common-valid 比較)
- 測試:`pytest tests/ -q` → **53 passed**(+9 B2)

### ⚠️ 最近校正（本輪重大更動,影響全部前向模型）
1. **B1/OURS 永遠輸出深度**(`valid_mask` 全 True);硬體沒有「invalid pixel」,弱訊號吐亂碼。`echo_valid_thr` 只用於 OURS 炫光判斷,不再 gate 像素。
2. **PDP 0.05→0.01** + **ambient 3000→1640**:目標讓 **HR halo > 同深度正常(漫反射)物體**(d≥5m,比值 1.7–3.8);PDP 降使近距脫飽和、ambient 配合維持 28m 牆 **SNR=8**。副作用:pile-up↓,walk ~1cm。
3. **Blooming 改 intensity-gated + energy-dependent**:只有強光(signal-peak > `bloom_threshold_photons`=30)才暈開,弱背景(~7.5)不再亂擴散(修 S5 虛假背景 echo);亮源暈更廣(5m~5px / 20m~1px)。⚠️ 待修:最亮(3m)攤太廣 → 3m halo 偏低(「bloom 溢出」問題)。
4. **新增 `specular_scale`=0.3**:只縮鏡面(反射)能量平衡鏡面/漫反射,**不動漫反射的牆**。
5. **metrics 公平性**:depth 指標在「所有演算法共同 valid 像素」上算 + `valid_fraction` 欄;`background_recall` 改成「撈回 B1 眩光錯誤」(B1 恆 0)。
6. **🔑 noise_floor = 已知 ambient count**(不從 bin 估)—— 一次解決近距撈回 + over-recovery(見 §5)。
- ✅ `results/benchmark.csv` + `REPORT.md` + **全部 figures 已用新 config 重生**(現況;先前一度只重生了 report_summary,plots.py 那批漏跑 → 已補)。⚠️ **僅 `data/` dataset 仍是舊 config,需重生。**
7. **🔑 一鍵生全部圖**:`python -m evaluation.report --with-plots`(先跑 plots.py 全套含 depth maps,再生 report_summary + REPORT.md)。⚠️ 前提:`benchmark.csv` 要先是新的(config 改過先 `runner --all`)。`tools/` 的診斷圖(debug_ours/probe_*/scenes_topdown)不屬此管線,不會跟著重生。
8. **report/plots 指標集改版**(本輪):RMSE 只留**全圖一個**(砍 mixed/edge 分區版);**加 mIoU + latency + FLOPs** 進圖;`background_recall` 退到 CSV/表格(S1 無眩光為 nan,圖中改用 `blooming_width` 呈現同一抑制效果);砍 `edge_mae`/`ghost_point_count`。latency/FLOPs 為每場景定值 → 「每演算法單柱」呈現(report 下排)。
9. **🔑 echo 抽取改質心法 CoM**(對齊硬體 `TDC_platform_v5.v`):原本 B1/OURS 用「窗內 argmax」,改成「找滑動窗總數最大 → 窗內 center-of-mass」(硬體有專用 `divider_selector` 做 weight_sum/window_cnt → cm_bias)。共用 helper 在 `base.py`(`sliding_window_sum` + `com_bin`)。**硬體的 glare 決策(edge-deletion)使用者明確說是錯的,不採用**;Python 的 cond_A/B/C 維持不動,看硬體只為確認 CoM。
10. **🔑 B1 重新定義**:B1 = **「使用者原本的 TDC 平台、但關掉抗炫光」**,所以也用 CoM 抽 echo(與 OURS 同一套 `base` 抽取),只差 OURS 多了 glare 切換。→ 非眩光像素 B1≡OURS,差異**純粹**來自抗炫光。(不再是 naive argmax。)cm_size 維持 5(硬體=4,僅記錄不動;CoM 是「方法」,cm_size 是調過的超參)。
11. **S4 改完整 ambient sweep**(`evaluation/sweeps.py --ambient`):100→100000 kcps 畫 RMSE + coverage 雙panel(`results/figures/s4_ambient_sweep.png`)。結論:**牆在 ≥30000 才被洗成亂碼**(SNR<0);10000 是 OURS 優勢消失的拐點(SNR~9);OURS 在 1000–3000 領先最大。**benchmark S4 representative = 20000**(重度退化點:B1=OURS=10.66、B2 coverage 0.08)。

---

## 1. 關鍵參數快照（出處 `config.py`,免重新推導）
| 參數 | 值 | 備註 |
|---|---|---|
| H, W | 128, 128 | 128×128 line-scan |
| T, bin_width | 80, 2.5ns | 0.375 m/bin,max_range **30m** |
| **fov_x/y_deg** | **10**（總視場 = 左右各 ±5°) | 窄 FOV → 無背景同心圓 |
| **background_z_m** | **28** | 用滿 ~75/80 bin |
| **gaussian_sigma_normalized** | **0.675** | beam 中央/邊緣 intensity = **3:1** |
| dead_time_ns | 20（=8 bins) | non-paralyzable pile-up |
| **pdp**, fill_factor | **0.01**, 0.3 | 降到讓近距脫飽和 → HR halo > 同深度正常物體(d≥5m,比值 1.7–3.8);ambient 不乘(已知不一致暫不改)|
| psf_sigma_x/y_px | 1.5, 0 | blooming base sigma,energy-dependent 分層放大(亮源暈更廣)|
| **bloom_threshold_photons** | **30** | signal-peak 超過才暈開;= 25m HR signal-peak(62)一半,讓遠距 HR 仍 bloom |
| **ambient_kcps** | **1640** | 配合 pdp=0.01 維持 28m 牆 **SNR=8** |
| laser_pulses, peak_photons | 10000, 1e6 | |
| **OPTICS optics_constant** | **0.01** | 整體光學校正(漫+鏡面一起) |
| **OPTICS specular_scale** | **1.0** | 只縮鏡面(牆 rho_spec=0 不受影響)。**0.3→1.0**:= 完整 Cook-Torrance、不人工壓抑;讓近距 halo 鬼影夠亮越過 cond_A 近區門檻 N>>3。sweep 最優(`tools/sweep_specular_isat.py`) |
| **OURS K_sig** | **2.5**（原 spec 4.0;曾誤調 1.5) | cond_B 門檻 echo_valid_thr=K_sig×noise×cm。高才乾淨 |
| **OURS i_sat_shifts** | **[3,4,5]** | I_sat=(N>>n)+noise,**真距離自適應**(近 N>>3=1250/中 625/遠 312)。取代舊 flat [5,5,5](等同全域固定門檻、被質疑像 CFAR)。代價:外圈暗 halo 過不了高門檻 → recall ~1.0→0.75、depth_rmse 升(已知並接受);需 specular_scale=1.0 配合 |
| **OURS noise_floor** | **= ambient count(41)** | 🔑 用已知 ambient,**不從 bin 估**(近距會吃訊號、亮物體 dead-time 陰影會騙) |
| OURS cm_size, delta_T | 5, 2 bins | CoM 窗、空間相關容差 |

---

## 2. 已完成檔案
**simulator/**:`scene`(+roughness 欄位)、`geometry`(解析 raycasting、內參、beam profile)、`optics`(Lambertian + Cook-Torrance)、`spad_model`(inhomogeneous Poisson first-photon + dead-time 滑窗 + Geiger 飽和 + blooming + Poisson)、`histogram`(`Simulator.run` 總指揮)、`ground_truth`(§6.4 全欄位)、`scenes`(S1~S6 benchmark 68 case + `random_scene` 隨機真實場景 + 材質庫)
**algorithms/**:`base`(AlgorithmBase/FrameResult/Category + 共用 `sliding_window_sum`/`com_bin` CoM echo 抽取)、`b1_strongest`(基礎平台無抗炫光:max 窗→CoM strongest echo)、`b2_oscfar`(OS-CFAR per-bin 序統計門檻 + single-target 輸出)、`ours`(Stage 0-3 完整,echo 用 CoM)
**training/**:`dataset.py`(生成/快取/載入 + `--inspect`/`--preview`)
**evaluation/**:`metrics`(§8 全指標 + common-valid 公平 + valid_fraction)、`runner`(`--all` benchmark / `--dataset` / 單場景;CSV 鎖檔會寫備援)、`plots`(論文圖)、`report`(整合圖 + REPORT.md)、`sweeps`(`--ambient` S4 完整 ambient sweep:RMSE+coverage 曲線)
**tools/**:`calibrate_optics`、`inspect_*`、`verify_figures`、`debug_ours`(過度撈回診斷)、`probe_noise_and_rp`(噪聲/rp/return-prob)、`dataset_structure_diagram`、`sweep_specular_isat`(specular_scale×i_sat_shifts 調參 + S2 距離 sweep)、`tune_oscfar_alpha`(B2 alpha ROC 調校)
**tests/**(53 項):geometry/optics/spad_model/ground_truth/b1_strongest/b2_oscfar/ours/dataset
**docs/**(7 檔,中文)⚠️ 04_spad/01_config 的 PDP/blooming 數字尚未同步到本輪校正

---

## 3. 重要設計決策
1. 座標:感測器原點,+Z 光軸,+X 右,+Y 上,單位 m。
2. **反射模型 = Lambertian 漫反射 + Cook-Torrance 鏡面**(Beckmann D×Smith G×Fresnel F),非字面 Phong;故 SceneObject 有 `roughness`。見記憶 [[optics-model-decision]]。
3. **PDP 是元件常數**(不隨光強);光強非線性由 Geiger 飽和 + dead-time 處理。
4. **pile-up** = first-photon `(1−e^{−λ})·e^{−C}`,C 為近 dead_bins 個 bin 的 λ 滑窗累積(non-paralyzable 近似)。
5. **GT true_distance 取最近表面(foreground)**;mixed-pixel 背景層存 `layer_distances[...,1]`(供 Background Recall)。
6. **物體用「目標像素寬」定尺寸**(`scenes._size_for_px`,~30px,U-net 需 20-40px);S5 stripe 維持 5cm 物理。
7. **置中物體偏移 ~0.5px**(`_grid_break_offset_m`)避免格點對齊 → 有 mixed pixels(否則 mixed px=0)。

---

## 4. 物理驗證現況（§6.2,optics_constant=0.01）
- ✅ 單目標 Lambertian walk:**背景 28m ≈ −3cm**(clean CoM,文獻 1-3cm);近距 1/R² 變亮 → pile-up 較大(真實)。
- ✅ 近距 HR 重度飽和、偵測偏早(naive B1 失敗證據)。
- ✅ blooming ghost:HR 邊緣外像素「近距鬼影峰 + 真背景峰」雙峰(OURS 主戰場)。
- ✅ Beckmann 角度掃描;GT mixed-pixel/glare-halo 結構正確;y 方向**無** bloom(line-scan)、x 方向 ±4px;成像同心圓=幾何 1/cos(已隨 10° FOV 消失)。

---

## 5. OURS 現況 —— ✅ 全面壓制 B1(noise floor 修正後)
- **🔑 根本 bug:noise floor 估計**。原本 `min(mean 前10, mean 後10)` 在近距會吃到訊號(近物 echo 在 bin~7 落在前10、背景在 bin~75 落在後10)→ floor 高估 → echo_thr 太高 → 背景次峰被濾掉(近距撈不回);若改從 bin 估又會被亮物體 dead-time 陰影區(count≈0)騙到 floor≈0 → 全部誤翻。**解法:noise_floor = 已知 ambient count**(`ambient_kcps×1e3×bin_width×N` = 41 @ambient1640),硬體可量測。一次解決近距撈回 + over-recovery。
- ✅ **最終全套 benchmark(K_sig=2.5, i_sat_shifts=[3,4,5], specular_scale=1.0, noise_floor=ambient, over-recovery=0)**:
  | 場景 | depth_rmse B1→OURS | mixed RMSE B1→OURS | bg_recall B1→OURS |
  |---|---|---|---|
  | S2 | 3.37→**1.63** | 21.5→**9.45** | 0→**0.80** |
  | S3 | 2.01→**1.08** | 10.6→**5.63** | 0→**0.61** |
  | S5 | 8.73→**4.10** | 20.1→**9.37** | 0→**0.79** |
  | S6 | 3.14→**1.48** | 19.3→**8.99** | 0→**0.78** |
  - S1 平手(無眩光);**⚠️ S4 ambient=20000(重度退化)B1=OURS=10.66**(牆已近 washed-out,超出設計 SNR;完整曲線見 sweep)。
  - ⚠️ **數字較前一版(flat [5,5,5])差**:見下「i_sat_shifts 改版」——這是換取真距離自適應 cond_A 的已知代價,非退步。`background_recall` = 撈回 B1 眩光錯誤(B1 恆 0)。

### i_sat_shifts [5,5,5]→[3,4,5] 改版(本輪,使用者決策)
- **動機**:flat [5,5,5] 三區同門檻 = cond_A 變全域固定門檻,被質疑「跟 CFAR 沒兩樣」、Stage-2 距離自適應形同虛設。
- **作法**:改 [3,4,5](近 N>>3=1250 高、遠 N>>5=312 低,鏡像 1/R²);並把 `specular_scale` 0.3→1.0,讓近距 halo 鬼影夠亮越過 N>>3。`tools/sweep_specular_isat.py` 掃出 scale=1.0 為最優(全網格最低 mean depth_rmse 2.07 + 近最高 recall 0.745,over=0;>1.0 反惡化 S2 rmse)。
- **代價(已用數據確認、使用者接受)**:外圈暗 halo 過不了高門檻 → mean recall ~1.0→0.75、S2 depth_rmse 0.17→1.63。specular_scale 救不回(只有近區 n0 有作用;n1/n2 在這些 <10m 場景未觸發)。
- **備註**:其實 cond_A 即使 flat 也非 CFAR(它是相對脈衝數的絕對飽和門檻,非局部噪聲自適應);OURS 與 CFAR 的真正區隔在 cond_B/cond_C + 多回波背景撈回。此點論文可直接論述(見 `tools/sweep_specular_isat.py` docstring)。

### B2 OS-CFAR 結論(本輪新增,`algorithms/b2_oscfar.py`)
- **行為**:per-bin 滑動參考窗 → `np.sort` 取 3N/4 序統計量 Z → `α·Z` 門檻 → 偵測;取最強偵測 bin;無偵測則 invalid(single-target 框架的本質)。
- **alpha ROC 調校**:spec 初始 4.0 在本模擬 SNR 下只 ~9% 覆蓋(common-valid mask 崩)→ 調至 **2.5**(S1/S2 central ~0.999;`tools/tune_oscfar_alpha.py`)。
- **edge bug(已修)**:原本誤排除末段 10 bins → 28m 牆(bin~75)永遠偵測不到;改用 clip 參考窗,遠距目標可偵測。
- **關鍵結果**:**B2 的 depth_rmse / mIoU / blooming_width 與 B1 幾乎相同**(S2 3.37、S5 8.73…),recall=0 → 自適應門檻換不到精度(只鎖最強峰=鬼影、無背景撈回);但 latency ~16×、FLOPs ~64×(per-CUT 排序器)。**=「OURS 用 baseline 級延遲拿到最佳精度」最有力的對照組**。S4 極端 ambient B2 覆蓋掉到 0.084(退化案例)。
- ⏭ S4 高 ambient 退化待查;`depth_rmse_edge`(對前景 GT)在 S3 偏高 = 幾何邊緣報背景的 GT-慣例張力(診斷用)。
---
## 5b. (舊) over-recovery 偵錯歷程
- **I_sat 重新設計 + 優化**:`cond_A` 比較**單一 bin peak count** vs `I_sat=(N>>n)+noise_floor`(數位友善;3 區 `i_sat_shifts`)。多深度 sweep(K_sig=2.5)找最優 = **`[5,5,5]`**(均勻 N>>5,3 區一致)。原 [2,4,6] 太高 → cond_A 擋掉外圈較暗的 halo 鬼影 → 漏撈;降到 N>>5 catch 到它們,且因 cond_B 擋 HR 本體(無次峰)→ **over-recovery 仍 0**。
- **🔑 `background_recall` 指標原本定義錯**(`layer bg-fg>0.75` → 篩到邊緣細縫)。改用 **blooming halo 區(`is_glare_affected & ~is_hr`,GT=完整背景牆)**。
- **🔑 K_sig 越高越好**(低 K_sig → cond_B 亂觸發 → 又漏撈又過度撈回)。最優 **`K_sig=2.5`**(原 spec 4.0,曾誤調 1.5)。
- ✅ **最終(K_sig=2.5,i_sat_shifts=[5,5,5],over-recovery=0)**:
  | | depth_rmse | bg_recall | over |
  |---|---|---|---|
  | S2 | B1 2.54 → **OURS 0.17** | B1 0.50 → **OURS 1.00** | **0** |
  | S3 | B1 1.68 → **OURS 1.09** | B1 0.75 → **OURS 0.89** | **0** |
  - 多深度 halo 撈回 65%→83%(僅 4m 極近 41%,內在難點)。
- ⏭ 用新 config 重生 benchmark/dataset 看全套數字;S5/S6 resolution。

---

## 6. Dataset（`training/dataset.py`)
- 隨機真實場景:號誌/反光板(RETRO 眩光源)/人/桿,~30% 開放道路(無近牆);不含車/路。
- 每場景壓縮 `.npz`(histogram(128,128,80)+ GT 欄位,~1.4MB)+ `manifest.json`(train/val/test split)。已存在跳過(快取)。
- CLI:`python -m training.dataset --num_scenes N --preview` / `--inspect IDX`。`data/` 已 gitignore(目前有 24 個 demo 場景)。
- **目的**:驗證/評估從 `data/` 載入,不重 gen。

---

## 7. 下一步
1. **補 B3 UDF**(point-cloud 後處理)+ **B4 PointNet**(DL 後處理):POST_PROCESSING,吃 B1 depth_map → unproject 點雲。註冊到 runner 後 benchmark/圖自動擴充成 5 演算法。
2. **dataset 改版 + 重生**(已與使用者討論):丟擬真,改基本圖形(方/長方/圓/橢圓)+ 旋轉 θ + 傾角 φ(統一往後傾)+ 距離,重點 resolution(d_min);structure 圖在 `data/dataset_structure.png`,生成器尚未寫。(benchmark.csv 已用新 config 重生;僅 `data/` dataset 仍舊。)
3. S5/S6 的完整 `d_min(R)` / `ΔR_min` resolution sweep 分析(S4 ambient sweep 已做,可仿 `evaluation/sweeps.py` 模式)。
4. docs 04_spad/01_config 的 PDP/blooming/specular_scale/i_sat_shifts/alpha 數字同步到現行 config。
- ✅ 已完成(本輪):B2 OS-CFAR(alpha 2.5)、i_sat_shifts→[3,4,5]+specular_scale→1.0、**echo 抽取改 CoM(對齊硬體)+ B1 重定義為「平台無抗炫光」**、**S4 完整 ambient sweep**、over-recovery=0、全圖+report 重生(53 tests)。

備忘:S5 在 5m 處 1px≈0.68cm;S6 前景小方塊嵌後景大方塊邊界形成深度雙回波。dataset 因子表/樹狀圖見 `tools/dataset_structure_diagram.py`。
