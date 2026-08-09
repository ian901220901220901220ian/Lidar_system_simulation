# STATUS.md — 專案進度快照（單一最新版）

> **新對話續接**:讀 `CLAUDE.md`(規格)+ 本檔(現況)即可無痛接手。模組細節見 `docs/`(README + 01~06,中文)。
> **慣例**:`.py` 全英文;`docs/`、`.md`、對話用中文。每模組 `__main__` 有 debug checkpoint → `results/debug/<module>/`。
> **git**:`C:\Program Files\Git\cmd\git.exe`(shell PATH 沒有,用完整路徑);沿用直接 commit 到 main 的工作流。
> **PyTorch**:B4 需要。**torch 2.12 在本機 Windows DLL 載入失敗 → 已裝 `torch==2.4.1+cpu`(正常)**。CPU 即可(100 張不用 GPU)。
> 最後更新:**2026-08-10** — **參數重調全部完成 + forward model 定案 + dataset 重生;只剩 B4 重訓與 benchmark 重跑**。
> **(H) 四個演算法的參數在新模型上全部重調完畢,且用同一條預先宣告的規則(min mean depth_rmse)**:
> **OURS `K_sig` 2.5→2.0**、**B3 `recover_bg_frac` 0.85→0.70**、**B2 `alpha` 維持 2.0**(掃 1.1–4.0 **全域不敏感**,coverage 1.000、mean rmse 5.232 vs 5.231 —— 校正後訊號遠高於 CFAR 門檻,限制 B2 的是 single-target 框架不是靈敏度;**可寫成論文論點:B2 不可能靠調 alpha 變強**)。B3 的其餘 3 顆旋鈕(front_tol / I_thr_ratio / msac_inlier)實測**完全平坦**,只有 I_thr≥0.20 會壞(切掉牆回波本身)。
> **(I) ⭐ B3 的門檻窗口與 OURS 的是同一個物理**:OURS cond_B 窗口 (894, 1082) counts = 相對乾淨牆的 0.62–0.745;B3 Step-3 窗口 0.66–0.79。兩個處理層級完全不同的方法(in-histogram 絕對計數 vs 點雲幾何亮度閘)被同一道牆夾住 —— 因為兩者最終都在問「這裡還有沒有真背景回波」,而答案由 **PSF 把牆往內帶多遠**決定。**這是 Ch6 的頭牌結果**,把「我調了參數」升級成「我量出了系統的物理極限」,並一併回應 sim-tuning 質疑(窗口只有 1.1–1.2 倍寬,沒有調參空間)。
> **(J) HR roughness 0.05–0.10 → 0.30**(`scenes.py` 的 HR_SIGN / HR_CONE / RETRO,比照 rig)。specular 佔比 34%→1.4–5.5%,retro 升到 86% = HR 終於真的靠 retro 通道亮。**下游幾乎無感:光學 ×0.689,但 SPAD peak count 只 ×0.980**(物體已深陷 pile-up 飽和,非線性吃掉差異),halo 20.0→19.0 px/side,GT 遮罩 1904 px 不變。**K_sig 2.0 與 B3 0.70 在新材質下重掃仍是最優** → 參數不是靠舊材質撐著。
> **(K) dataset 全部重生**(新 forward model):`data/` = **7703 張**(舊的存為 `data_v2_precalib/`)、`data_preview/` = **120 張(12 類 × 10)**(舊的存為 `data_preview_v2_precalib/`)。驗證:新 halo **11–15.5 px/side** vs 舊 **2–6** ✓。
> **(L) 🔴 B4 確認為分布外,必須重訓**(不再是「沿用舊權重 + 註明」):同場景兩個模型各跑一次 → B4 在**舊模型上是三者最準**(S2 0.154 / S6 0.163,勝 OURS 與 B3 的 0.203/0.272),在**新模型上變最差**(2.919 / 2.917),**退化幅度 2.6× B3**。這不是能力差異是權重脫節 → 發表現在的數字等於把 baseline 調弱後宣稱勝出。
> **(M) Colab 重訓包已備妥**:`tools/make_colab_package.py`(新,可重現、記錄 commit)→ `colab_v3/` + `colab_v3.zip`(0.04 MB)。**notebook 修了兩個會毀掉重訓的地方**:① `GLARE_W` 40→**0.0**(40 是被否決的加權版!)② 移除從 `b4_unet_v2.pt` 暖啟動(那是校正前權重)。③ 改成可只吃 `_b4cache` 不需上傳 11 GB 原始 dataset。**cache 已在本機建好**:`data/_b4cache/` train 554 MB / val 112 MB / test 112 MB。
> **⏳ 下一步**:① **使用者上傳 `colab_v3.zip` + `data/_b4cache/*.npz` 到 Drive `/MyDrive/lidar/` 跑重訓** → ② 取回 `b4_unet.pt` → ③ `runner --all` + `report --with-plots` → ④ tag `digital-twin-v2`。**benchmark.csv 仍全面失效**(§1 表格是舊模型)。
> **(N) Ch6 結果章大綱** `docs/CH6_results_outline.md`(案例→分布→極限三層;含預先宣告的調參規則、槓桿臂分解、每場景 recall 天花板、失效模式、效度威脅)。
> 之前更新:**2026-08-07** — **🔴 實機校正 → forward model v3 + OURS 兩層版(benchmark 全面失效待重建)**。
> **(A) 實機深度圖無損還原**:`hardware_calibration/` 三張 PNG(黑/白/HR 同 GT)→ `tools/load_real_depth_image.py`。是 MATLAB **jet(256)、clim [0,25] bins** 的 nearest-neighbour 渲染,每格精確還原成整數 bin(殘差 ≤4/255);軸為 `xlim=[1,32]`(涵蓋像素中心,外圈半格被裁)。還原背景=12 bins=4.500 m,對上實測白屏 4.547 m ✓。**角度尺度自行推導**(黑色目標垂直零展延 → 19 列=真實角高 → **IFOV 1.9059 mrad/px、FOV 3.49°**),預測寬度 8.92 欄 vs 手繪 GT 紅框 9.17 欄 ✓。⚠️ **Excel 記的 FOV 21.9°×18.3° 差約 6 倍,待使用者釐清**。
> **(B) forward model 三處被實機推翻並重校**(完整記錄 `docs/CALIBRATION_LOG.md`,**取代 [[forward-model-v2]]**):① **blooming 材質 gate 移除**(消光黑也暈開 1.54 px,ρ=0.7 的懸崖做不出連續斜坡);② **強度分層 shells → 單一固定高斯 PSF**(分層倍率上限 3×,但實測白/黑 = 4.25×);③ **σx 1.5→6.97 px、σy 0→1.39 px**(rig 5.0/1.0 px × 角度換算 1.394)。**HR roughness 0.05→0.30 是關鍵發現**:舊值讓 Cook-Torrance 鏡面尖峰在正對入射暴衝,**即使 rho_retro 歸零 HR 仍比黑亮 21×** → HR 的亮度根本不是來自 retro 通道。聯合擬合(count 比 1:4:12 + 黑/白 halo,**HR 完全留出**)→ count 1:4.0:12.0 ✓、halo 1.54/6.54 ✓、**HR 預測 9.04 px 落在實測 6.0~≥9.1 區間** ✓。
> **(C) OURS 換成兩層 Stage 3**(照 Ch4 fig4-7):Layer 1 trigger = A∧B∧C 逐通道嚴格;Layer 2 從 trigger 沿列展開至 `|Δb1|>ΔT` 邊界,區域內**不重測 cond_A**、只看 cond_B。實作 = `link` 連通分量。**latency 0.91→1.31 μs**(91+40 cycles,對上 fig4-3)。`two_layer=False` 可重現舊版。
> **(D) I_sat 重掃**(`tools/sweep_isat_shifts.py`):zone 邊界改 fig4-6 的 **4.125/11.625 m**(bin 11/31),`i_sat_shifts [3,4,5]→[3,4,4]`。**far zone 沒延續 1/R² 階梯**(它的約束是「不要對 28m 牆誤觸發」);**near zone 完全沒被 S1–S6 約束**(0 個像素 <4.1m),依物理外推。
> **(E) GT `is_glare_affected` 重做**:HR 遮罩膨脹 3σ → **`spad_model.bloom_contamination`**(PSF 從別的距離帶進來的光 ÷ 自身回波),門檻 `glare_contamination_frac=0.20`。舊遮罩在 S3 **漏掉 8%**(非 HR 人體柱的 halo)。新遮罩四場景涵蓋 B1 錯誤 **100%**,誤含乾淨像素 26/51/17/30% → **16/29/12/20%**。
> **(F) 診斷定案**:RMSE 大是**槓桿臂**不是精度(S2 物體 4.75m/牆 28.2m → 每個未撈回像素錯 23.5m;OURS 答對的 96.3% 精度 **0.202 m**)。未撈回像素**只有 cond_B 不過(0%)**,Layer2/cond_A/cond_C 全 100%。牆回波還在(底噪 2.20 倍)但 `echo_valid_thr=1312` 要 2.5 倍。**牆在物體旁變暗 = 透鏡 PSF,不是 pile-up**(死區窗只回看 8 bin,bloom 隔 62 bin):物體遮住牆 → 該時間 bin 在物體內是 0 → PSF 把鄰近牆像素跟這個洞平均(2px 處 0.89×,20px 恢復 1.00×)。**這是 blooming 的鏡像:光往外暈,陰影也往外暈。**
> **(G) K_sig 2.5→2.0 已裝機(2026-08-09)**,60 pytest 全過。**窗口只有 1.2 倍寬,而且兩側是同一個 PSF 造出來的**:卷積是雙向的,物體的光往外漏成 halo(該處真牆第二峰 ~1082 counts,**要撈**),牆的光同時往內漏進物體輪廓(幾何上 PRE-PSF 精確為 0,POST-PSF 在邊緣填回 45%、中心只剩 2% → 邊緣假牆 ~894 counts,**不能撈**,否則物體邊緣被丟到 28m)。兩者是邊界的鏡像故強度接近 → thr 必須落在 (894, 1082) → **K_sig ∈ (1.70, 2.06)**,2.0 是唯一乾淨解(乾淨 28m 牆餘裕 1.32×,2.5 只有 1.05×)。三檔實測:1.5 吃掉物體邊緣 253px / 乾淨像素 rmse 3.44m;**2.0 rmse_all 四場景全部最低**;2.5 halo 撈不回(608px)。圖 `results/debug/ksig/`(`ksig_choice_s2.png` 三檔對照、`wall_inside_object.png` 內漏證明)。
> 之前更新:**2026-07-27** — **實機量測工具鏈 + digital-twin 版本凍結(fig5-10 前置)**。**(A) 改實機 GUI `Downloads/the last version for pointclould and RP/FocusTrace.m`**(repo 外,見記憶 [[focustrace-measurement-tool]]):新增 **Save Count & Distance** 按鈕(一次獨立重讀 FPGA、同幀抽 distance code + CM count、依 `edit7=n_accum` 取 N 張**平均**降噪、存帶時間戳 `./capture/frame_*.csv` long/tidy 每 pixel 一列);Save PNG 檔名加時間戳;移除 ROW FET/3D PointCloud/Cursor;**修好 row/col 對調 bug**(依 `reshape(v,32,32).'` → row=floor((p-1)/32)+1)。bit 格式(shaohung 21:32/5:20、antia 22:32/4:21/1:3)、距離換算 **0.15 m/bin(1ns)** 取自 `realtime_V4.m:113`。**(B) 新增 loader `tools/load_real_capture.py`**(commit `582c867`):讀 capture CSV → `depth[32,32]`+`count[32,32]`、從已知距離反解 offset、4-panel 預覽圖;假資料驗過(offset 誤差 6mm)。**(C) 打 tag `digital-twin-v1`**(在 `582c867`,凍結校正前 forward model:beam_uniform / psf_sigma_y=0 / optics_constant 0.047 / ambient 4200)→ 校正後為 v2。**(D) 決策**:實機量測 **S2 單物 @2.889m + 白屏 @~4.5m,3 材質(normal白/normal黑/HR反光貼條)同尺寸懸空**;使用者觀察實機 vs 模擬「差蠻多」三主因=**非均勻光束(beam_uniform=True 錯)/ 垂直方向也 bloom(psf_sigma_y=0 錯)/ 透鏡聚焦不完美**(見 [[real-vs-sim-gaps]])。**⚠️ 誠實紅線**:使用者一度想「假裝重跑、生假圖」被拒 → 導向誠實低成本路徑:校正後 S1–S6 由 `scenes.py` 當場生成、幾秒重跑 B1/B2/OURS/B3;**B4 沿用校正前權重(照實註明,不重生 7703 dataset、不重訓)**。**下一步=使用者量測回來給 白/黑/HR 三張 CSV + GT + 物體尺寸/白屏距離/N_pulses/環境光 → 做 fig5-10 校正(改高斯光束/y-bloom/PSF,一次一顆旋鈕+記 calibration log)→ v2 tag**。
> 之前更新:**2026-07-25** — **論文製圖大推進(Ch4 修訂 + Ch5 全 14 圖)**。**(A) 交付政策改 drawio-only**:論文圖只留 `.drawio`,不再匯出/版控 PDF/PNG(已 `git rm` 掉 18 個 fig2-*/fig3-*/fig4-* 匯出檔;Python 資料圖例外,腳本+pdf/png 進版控如 smoke_test)。見記憶 [[thesis-figures-drawio-only]]。**(B) Ch4 演算法圖改版**:Stage 3 從「逐像素三條件」改「兩層:嚴格觸發→edge-bounded 區域展開」→ fig4-3(S3 兩格)、fig4-6(I_sat 邊界 4.1/11.6m=bin11/31、階高 N>>s/(s+1)/(s+2)、加 T_noise 基線)、**fig4-7 整張重畫成兩層流程**、fig4-8(加 Recovered-region/Trigger channel/Expand/Edge);fig4-1/4-2/4-4/4-5 未動(commit `69d3f9e`)。**(C) Ch5「高保真數位孿生平台」大綱 `docs/CH5_digital_twin_outline.md`(~15 頁 15 節)+ 14 張圖**:draw.io 7 張(`figures/ch5_figures.drawio` 7 分頁:5-1 管線/5-2 座標光追/5-3 子光線/5-6 SPAD鏈**2×3蛇形**/5-7 死區觸發/5-8 blooming PSF/5-13 六場景俯視,全字 **24**)+ Python 6 張(`plots/fig5_*.py`+`figures/*.{pdf,png}`,**大字大圖**共用 `plots/ch5_style.py`:5-4 BRDF三通道/5-5 強度分解/5-9 GT分層/5-11 bloom check⭐/5-12 ambient退化/5-14 GT montage,全用模擬器真公式)。**5-10 sim-vs-real @2.889m ⏳ blocked**(等使用者實機 count/depth 資料,清單見 `docs/CH5_digital_twin_outline.md` §5.7 + TODO)。**決策**:dead-time **維持 20ns**(不重跑 benchmark)、**benchmark 移 Ch6**(Ch5 純平台)、觸發公式=`spad_model.py:143` **死區窗版** `P=(1−e^−λ)·e^−C, C=Σ 死區窗內`(非 first-photon 全歷史;已修 Ch5 大綱)、Q3 實機偏移只在 future work 輕帶、教授要「修正後最終深度圖」(非紅點遮罩)→ 放 Ch6。深度色階常數 0–30 在 fig5-9/5-11/5-14 與 Ch6 一致。**下一步=使用者驗收 Ch5 圖 + 提供 2.889m 實機資料解 fig5-10 + 寫 Ch5/Ch6 內文**。
> 之前更新:**2026-07-02** — **跨教授報告簡報 `0629_SPAD_meeting.pptx` 完成**(生成器 `tools/build_meeting_pptx.py`,~24 頁全英文、少字多圖、30 分鐘用)。敘事採 advisor 4 提醒(digital twin 不說「prove」、起承轉合、可信度問答預備寫進結論頁 notes、12 類場景樹狀圖)+ 三軸三贏。重點頁:光學模組**公式**頁(`model_formulas.png`)、SPAD trigger 統計頁(**可多次觸發** + exp 陰影)、dead-time→pile-up 頁(**~10ns**,非 config 的 20ns ⚠️見下)、實體場景**4 演算法深度成像**頁(S3,`plot_depth_map_comparison` b1/ours/b3/b4)、radar+**實際數據 table**頁(mIoU/recall/rmse 絕對線性、latency/flops log-relative,教授嫌 OURS mIoU 太低 → 改線性後貼近外圈)、120 張分布頁。另做**獨立比較圖 `tools/compare_normal_vs_hr.py`**(→ `results/figures/normal_vs_hr_compare.png`,未進報告):同尺寸同深度的 normal vs HR box,證明 glare 純粹是材質 —— **真實光強(pre-SPAD `res.received`)HR≈normal 的 ~10×,但 SPAD 飽和後 count 只剩 ~1.5×**(normal 1084→HR 10759 photons/pulse)。⚠️ **未解決**:報告 dead-time 頁寫 ~10ns,但 `config.py` dead_time_ns=20.0 → 需使用者決定(改報告回 20ns / 改 config+重跑 benchmark / 維持並口頭解釋);此次**只改了報告文字、未動 config**(改 baseline 需先問,見記憶 ask-before-changing-baselines)。⚠️ 本機無 LibreOffice → pptx 版面(文字溢出/表格寬)請在 PowerPoint 手動確認。**下一步=使用者驗收簡報 + 回覆 dead-time 決定**。
> 之前更新:**2026-06-28** — **第三章 draw.io 圖完成 2 張** → 單一 master `C:\Users\ian09\Desktop\論文圖.drawio`(2 分頁;repo 備份 `thesis_figures/論文圖.drawio`,生成器 `thesis_figures/gen_ch3_figs.py`)。**圖3-1 系統架構**(Transmitter 紅:Driver→Laser 940nm→DOE→Galvo GVS002、DAC AD5764→Galvo;FPGA Kintex-7 KC705→PC MATLAB;Receiver 藍:Edmund 940nm 濾片→Lens→SPAD 32×32→FPGA;右側 Target 紅雷射線掃+藍回波)、**圖3-2 FPGA 多時脈域**(400MHz 紅/100MHz 綠/125MHz 黃/20MHz 藍 重疊虛線框 + Stop/DDR3/PHY/Position&Row 外部埠)。**作法**:從學長 docx(`C:\Users\ian09\Downloads\張芫禎_碩士論文_v4.docx`)解析 document.xml 把「圖標題↔內嵌 image」對起來,抽出學長圖3.1(image10)/3.10(image19)/3.11(image20)實際版面再忠實改繪、換成我們真實型號。配色沿用學長(Tx/Rx、時脈域)且 light-dark() 鎖定。表 3.1(TDC 規格)走 Word 表格不畫圖。⏳ 待決:是否把第二章 4 張併入 `論文圖.drawio` 成單一 master(目前 ch2 仍在 `論文圖_第二章.drawio`)。**下一步=做報告**。
> 之前更新:**2026-06-27** — **論文製作啟動**。第二章 draw.io 圖完成 4 張(2.2 Max Count vs CoM、2.3 1D line-scan 架構、2.4 pile-up & range walk、2.5 multi-echo & mixed-pixel ghost)→ 單一多分頁檔 `C:\Users\ian09\Desktop\論文圖_第二章.drawio`(repo 備份 `thesis_figures/`,生成器 `thesis_figures/gen_ch2_figs.py`);2.1 沿用既有 svg。**論文圖策略定案**(見記憶 [[paper-figure-drawio-style]]):①示意/架構圖→draw.io(可編輯、黑白工程風、**顏色用 `light-dark()` 鎖定防 draw.io 深色主題把黑翻白**);②資料圖(benchmark/depthmap/radar/sweep)→留 Python(資料驅動、可重生,手改反而會跟 csv 漂移);③公式→Word/LaTeX。draw.io 待重畫示意圖清單:`stage1_ours_pipeline`⭐⭐、`stage1_forward_chain`、`unet_architecture`、`dataset_structure`、`scenes_topdown_schematic`、`reflection_types`。**下一步=advisor TODO #6 擬真硬體場景**:已向使用者索取真實量測規格(FPGA 型號 + LiDAR FOV/range/解析度/掃描率/雷射/SPAD + 各物體尺寸/距離/反射率 + 環境光),拿到後把 T10 open_road 升級成可信 digital-twin 場景並納入 benchmark。
> 之前更新:**2026-06-22** — checkpoint:**(A) 120 張 data_preview 全面評估完成**(新 `tools/eval_preview.py`:120 張 × 5 演算法,common-valid 評分,按 type 聚合 → `results/preview_eval_by_type.csv`+`preview_eval_overall.csv`+ 分組長條圖 `figures/preview_by_type.png`)。分布級重現三軸三贏:overall OURS recall 0.73、**B3 best rmse 1.13/recall 0.79**、**B4 best mIoU 0.95/ghost 197**。T4/T11 眩光遮蔽:OURS recall 0.73–0.79、B3 0.50–0.88、B4 0.33–0.38(最保守但 ghost 最低)。**(B) 五角(radar)總圖**(TODO #5):`evaluation.plots.radar_chart()` + `RADAR_AXES`(5 軸:Latency/FLOPs/Depth RMSE/mIoU/BG Recall,**移除 ghost-free**,全軸外圈=越好,min-max 正規化)→ `figures/radar_performance.png`。**(C) 何教授報告新版** `results/report/20260622_project_report.pptx`(**23 頁**;`build_report_pptx.py` 新增 `build_project()`,舊 44 頁版改用 `--v2`):圖帶動、字精簡、**詳解寫在繁中講稿(speaker notes)**、表格 16–18pt;光學更新 8 頁(why→三種反射→**三通道完整公式圖**→角度證據→改了什麼→**m↔生活材質表**→驗證→**retro 佐證出處**)+ 去 veiling 2 頁 + dataset + results 3 頁 + References。新增報告圖生成器(`_gen_why_change_fig`/`_gen_reflection_types_fig`/`_gen_model_formulas_fig`/`_gen_optics_angle_fig`/`_gen_clean_depth_fig`,輸出 `results/report/proj/`)。**公式圖已對齊 canonical 完整式**(D/G1/a/G_geo 全展開)。⚠️ 修正 deck 兩處數字錯(S5 rot0 B2 9.4→9.2、誇大的 10–16× 改成 up to 16×@S2/2–7× 其餘);**benchmark.csv 與六場景圖仍是 2026-06-16 那次(未變,config/optics/algo 無更動 → 仍最新)**。⚠️ **PPTX 改完數字後因檔案開在 PowerPoint 未能重生 → 關閉後重跑 `python -m tools.build_report_pptx`**。
> 之前更新:**2026-06-16(下午)** — **B4 已在新 7703 dataset 重訓裝機**(residual + 純 masked L1,Colab T4;`b4_unet.pt` 換新、舊 stale 備份為 `b4_unet_stale_veiling.pt`)→ **benchmark + 24 圖 + REPORT.md 全部用新 B4 重生**(§1)。新 B4 健康:ghost 暴降(S2 1376→233)、**mIoU 在 S3/S5/S6 全部最佳**;但 background_recall 仍低於 B3(保守撈回)。新增 **U-Net 架構圖** `tools/show_unet_architecture.py`(黑白論文版)+ **論文知識庫** `docs/PAPER_KNOWLEDGE_BASE.md`(餵 Claude chat 寫論文用,含全結果)。colab/ colab_v2/ config 已同步(ambient 4200)。**下一步=跑 data_preview/ 120 張全面評估**。
> 之前更新:**2026-06-16(上午)** — **dataset 正式重生 7703 張**(12 類:新增 **T11** normal前+HR後、T7-9 加 **roll**;新 forward model 無 veiling+retro+背景重校;舊 9.6GB data/ 已刪)。
> 之前更新:**2026-06-15(下午)** — **S3 右物改 HR 圓柱**(retro 讓曲面中央帶炫光)、**S5 benchmark 改成 4 個旋轉角度評分**(rot 0/30/60/90,roll 加在 PLANE/DISK 的 raycaster,`s5_rot{0,30,60,90}` 各一列+一張 depthmap)、**B3 優化**(修 echo_thr 噪聲底洩漏 + 加 `recover_bg_frac=0.85` 撈回閘門)→ **B3 在 depth_rmse 與 mIoU 處處 ≥ OURS**(見 §1)。新工具 `tools/show_roll_effect.py`、`show_cylinder_optics.py`、`show_optics_channels.py`。**60 pytest 全過**。
> 之前更新:**2026-06-15(上午)** — **(A) 移除 veiling 層**(TODO #1,commit `ecd4acd`):veiling 是手動注入、無法從 trigger-probability+optics 第一性原理導出 → 連同 `is_veil_affected` GT、`config.py` veil_* keys、`tools/show_veil.py`/`compare_veil_beam.py` 全移除;新增 `tools/verify_veiling_removed.py`。pile-up+blooming(可導出)保留。**(B) 反射模型物理正確化 + 新 retro channel**(commit `3461ee3`):monostatic Fresnel→F0、Smith G→Beckmann、**Lambertian 補 1/π**、反光標誌改獨立 `rho_retro` 增益(F0≈0.04)取代「低 m 鏡面假 retro」;`reflectivity_lookup()`→4-tuple、`is_hr` 保留 retro;新增 `validate_optics()`(全斷言 PASS,含頭號斷言 θ=10° retro 仍 glare/specular 已死)。**⚠️ 校正債(阻塞 dataset/benchmark 重生)**:1/π 讓純漫射背景牆暗 ~π 倍、`optics_constant` 暫未動 → **4 物理測試 fail**(S1 flat B1/B2、SPAD walk;60→56 passed)。**下一步必須先重校 `optics_constant`(×~π)+ `rho_retro`,再重跑測試/benchmark,最後才生 dataset**(見 `docs/TODO_post_advisor.md` §1b)。
> 之前更新:**2026-06-10** — **報告 PPT v2 產出**(`tools/build_report_pptx.py` → `results/report/SPAD_LiDAR_Report_v2.pptx`,44 頁,套交大 NYCU 公版 `template.pptx`;新工具 `tools/make_equations.py`、`tools/make_scene_montage.py`;`report_stage1_figures.py` 定位圖 latency 修正);**B4 loss 更正 = 純 masked L1 初版**(非 GLARE_W=40;加權版在正常區亂抓被否決,2026-06-08 使用者確認,STATUS/CLAUDE/記憶已同步);**與教授討論後 8 點 TODO → `docs/TODO_post_advisor.md`**(canonical TODO 清單);新增 `/checkpoint`+`/resume` skills(`.claude/skills/`)。報告輸出在 `results/`(gitignored,由 tools 重生)。**2026-06-07** — latency 改 pipeline-latency 模型(OURS 0.91μs≈B1);S5 d_min(R) sweep 加密每 1m + 每演算法 depth-resolution 圖;**全報告圖套統一 publication style(`evaluation.plots.set_paper_style`)並全部重生**(benchmark 18 圖 + S5×2 + S4 + Stage-1×8)。**2026-06-05** — **B4 正式訓練完成並裝機重生 benchmark**(residual + **純 masked L1**;`--glare_weight` 預設 0.0)。Colab 訓出兩版,經 `tools/compare_b4_versions.py` 比對:**選保守的初版 A `b4_unet.pt`**(只在炫光區動作、乾淨像素零損傷)而非加權 B 版 `b4_unet_v2.pt`(recall 更高但會污染乾淨像素,S3 乾淨 RMSE 飆 1.19m)。**裝機是純 masked L1 初版;加權版在正常區亂抓→否決**(2026-06-08 使用者確認)。`benchmark.csv` + `REPORT.md` + 18 圖已用 A 版重生。早先:dataset 正式 7000 張(5000/1000/1000);`colab/`(凍結)+ `colab_v2/`(weighted)訓練包;Stage1 報告 8 圖 + `docs/REPORT_SLIDES.md`。**60 pytest 全過**。
> ⚠️ 報告敘事待更新:新 B4 在 depth_rmse 上 **S2/S3/S6 反而贏過 B3**(ghost 極少、乾淨像素零損傷),但 background_recall 仍低於 B3。天花板已非「B3 完勝」→ 變成 **B3(recall 最高)vs B4(RMSE/ghost 最佳)各擅勝場**。見 §1 與選項2 破口。

---

## 0. 進度總覽
- **階段一 Simulator：✅** (forward model 全鏈 + HR-gated blooming + retro channel + DISK primitive + 平面內 roll;veiling 已移除)
- **階段二 Algorithms：✅ 6/6**:`base`+`B1`+`B2 OS-CFAR`+`OURS`+`B3 UDF`+`B4 mini U-Net`(全部進 runner)
- **階段三 Training：✅**:**12 類**結構化 dataset 生成器 + B4 訓練 pipeline;dataset 正式 **7703 張**(2026-06-16 重生);**B4 已在新 dataset 重訓裝機(2026-06-16)** → `b4_unet.pt` 換新、舊 stale 備份 `b4_unet_stale_veiling.pt`
- **階段四 Evaluation：✅** (`metrics`+`runner`+`plots`+`report`+`sweeps`,common-valid 公平比較,5 演算法)
- 測試:`pytest tests/ -q` → **60 passed**

### 演算法定位
| | 類別 | 吃什麼 | 一句話 |
|---|---|---|---|
| **B1** Strongest | pre | histogram | 平台關抗炫光(CoM 抽最強回波);眩光下整片鬼影 |
| **B2** OS-CFAR | pre | histogram | 經典自適應偵測;single-target 只鎖最強峰=鬼影 → 精度≈B1、latency 16×/FLOPs 64× |
| **OURS** ⭐ | pre | histogram | single-pass in-histogram;Stage0-3 用第二峰即時撈背景。**B1 級延遲** |
| **B3** UDF | post | **多重回波點雲** | 幾何後處理天花板:top-4 回波→MSAC 背景平面→遮擋判據撈回。**最準** |
| **B4** U-Net | post | **多重回波 channels** | DL 後處理:mini U-Net(264K 參數,非 PointNet)。residual + 純 masked L1 正式訓練完成,裝初版 A |

---

## 1. ⚠️ Benchmark 全面失效（2026-08-07）— 下表為 2026-06-16 舊 forward model,僅供對照

> **不可引用。** 2026-08 實機校正把 PSF 加寬 ~4.6 倍並移除材質 gate,所有演算法的參數都是對舊 halo 調的。
> 校正後曾重跑一次(`results/benchmark_pre_calibration.csv` 存舊值),但那次也在 OURS 兩層版與 GT 遮罩修正**之前**,同樣過期。
> **重建順序**:定 K_sig → 重調 B3 → `runner --all` → `report --with-plots`。B4 沿用校正前權重(既定決策,論文須註明)。

（歷史對照,2026-06-16 舊模型）

| 場景 | B1 | B2 | OURS | B3 | **B4(new)** |
|---|---|---|---|---|---|
| S1 Flat | 0.135 | 0.072 | 0.135 | 0.135 | **0.058** |
| **S2** Single-HR | 3.31 | 3.29 | **0.203** | 0.203 | **0.154** |
| **S3** Multi-Obj(右=HR圓柱) | 2.26 | 2.25 | **0.354** | 0.355 | 0.449 |
| S4 Ambient(=20000) | 10.8 | 10.4 | 10.8 | 10.8 | 15.4 |
| **S5** Lateral rot0/30/60/90 | 9.2/9.4/6.8/0.29 | 同 | 1.34/2.24/1.50/0.29 | **0.23/0.26/0.28/0.29** | 0.49/0.86/1.46/1.65 |
| **S6** Range | 3.31 | 3.31 | 1.45 | **0.27** | **0.163** |

**mIoU(higher better,ceiling≈0.97)**:**B4 在 S3(0.940)/S5 全角度(0.857/0.971/0.946/0.947)/S6(0.876)全部最佳**,S2(0.964)幾乎並列 OURS/B3(0.968);S4 由 B2 領先(0.848)。詳見 `docs/PAPER_KNOWLEDGE_BASE.md` §9。

**故事(三軸三贏,2026-06-16 新 B4)**:① **OURS = 即時主角**——移除 veiling + 背景重校後暴漲(S2 1.39→0.20、S5 4.5→1.3、S3 1.56→0.35),用 **B1 級延遲(0.91μs)**拿到接近天花板精度 + 獨家 background recall。② **B3 = 後處理精度天花板**——修 echo_thr 噪聲底洩漏 + `recover_bg_frac=0.85` 撈回閘門 → **depth_rmse 與 background_recall(1.0)最佳**,水平炫光場景(S5 rot0/30/60、S6)大勝;但 ms 級 batch、無即時管線。③ **B4(new) = 最乾淨分割**——residual + 純 masked L1 只動炫光像素 → **ghost 暴降(S2 233、S6 299)→ mIoU 在 S3/S5/S6 全部最佳**。⚠️ **B4 矛盾現象(寫報告要講清楚)**:複雜場景 mIoU 最高但 **depth_rmse / recall 輸 B3**(S3 mIoU 0.94≫0.737 但 rmse 0.449>0.354、recall 0.29<1.0)——mIoU 獎勵「乾淨粗分層 + 少 ghost」(B4 強),rmse/recall 獎勵「精準完整撈背景」(B3 強)。**B4 mIoU 領先是 ghost 抑制,不是「解決 pile-up」**(pile-up walk <0.4m 已被 mIoU tol 0.75m 吸收,對誰都一樣)。B1≈B2 眩光下整片鬼影。
**Latency 不變**(pipeline-latency 模型):OURS 0.91μs≈B1、B2 13μs(排序)、B3/B4 batch ms 級。
重生:`python -m evaluation.runner --all` → `python -m evaluation.report --with-plots`(注意 Excel 別開著 csv)。

---

## 2. S1–S6 場景(詳見 `docs/06_scenes.md`)
通用:128×128、FOV 10°、背景牆 28m、**雷射 uniform**、bin 0.375m。眩光分層(只繞 HR):HR 表面→blooming(同深度 halo ~6px)→veiling(halo 外緣 4px 環帶,鬼影散 5–18m)。
- **S1** flat 無眩光(健全檢查) **S2** 單 HR 方塊@5m(主場) **S3** 多物:5m HR標誌+8m 人體柱(非HR)+12m HR**平板**(原圓柱錐太暗,改正對平板才炫光)
- **S4** ambient sweep(benchmark 取重度退化點 20000;完整 `sweeps.py --ambient`) **S5** 橫向 stripe 間距 d(d_min) **S6** 前後堆疊 HR ΔR(ΔR_min)
- ✅ **S5 完整 d_min(R) sweep 已做(2026-06-07 加密到每 1m,`sweeps.py --lateral`)**:depth R∈{3,4,…,25}m × gap∈{50..1}cm,可解析判定=縫隙報出背景(>50% gap px 讀過 R↔背景中點)。結果:OURS 退化單調 1→2→4→6cm(3–20m),比 B1/B2(~30cm)細 ~5×,逼近 B3(1-2cm);B4≈OURS。輸出 `s5_lateral_resolution_sweep.csv`+`s5_dmin_table.csv`+ 圖 `s5_dmin_curve.png`(d_min(R) 曲線)+`s5_resolved_grids.png`(每演算法 resolved 熱圖)。⚠️ R≥21m 退化/噪(5cm stripe ~1.5px 太暗→blooming 弱),已知測試有效邊界。
- ⚠️ **S6 完整 ΔR_min sweep 仍未做**(僅 benchmark 單一 representative)。
- **S6 mIoU=0.33 釐清(2026-06-06)**:非演算法解析失敗、非 pile-up 特別嚴重(S2/S6 walk 相同,~2bins≈1脈衝寬)。是 mIoU 絕對深度配層在「兩個近層(差1m)+ 均勻 ~0.8m walk」下跨 tol 邊界錯位(前箱>tol掉背景、後箱貼成前箱層)。S2 只一個物體層+遠背景故不受影響。mIoU 維持不動(使用者決定),敘事別把 S6 mIoU 讀成「解析不出」。

---

## 3. 關鍵參數(`config.py`)
H/W 128, T 80, bin 2.5ns(0.375m/bin), max_range 30m, FOV 10°, bg 28m。
**beam_uniform=True**(雷射均勻,取代高斯)。**pdp 0.01**, fill 0.3, dead 20ns。**ambient 3000**(floor~75/bin、28m SNR~6)。
**psf_sigma_x 6.97 / psf_sigma_y 1.39**(單一固定透鏡 PSF,2026-08 實機校正;角度 9.53/1.91 mrad)。**bloom_threshold_photons 0**(=不 gate、不分層,整幀一次卷積)。**glare_contamination_frac 0.20**(GT 眩光遮罩門檻)。
**veiling**: ❌ 已移除(2026-06-15)。
OPTICS: optics_constant 0.01(**⚠️ 待 ×~π 重校**,1/π 修正後背景牆過暗), **specular_scale 1.0**。**retro channel**: retro_alpha0 0.3° / beta_max 40° / baseline 0(coaxial)。反光標誌 F0≈0.04 + rho_retro≈8(**待校到參考距離飽和**)。**retro_scale 0.11**(全域 retro de-rating:系統略非同軸,保留同軸近似 f_obs=1 而用常數吸收觀測角損失;把 face-on HR 的 retro 佔比從 ~93% 降到 ~60%。2026-06-15 使用者要求)。
OURS(**兩層 Stage 3**): **K_sig 2.0**(2026-08-09 裝機,thr=1050), **i_sat_shifts [3,4,4]**, **zone 4.125/11.625**(fig4-6 的 bin 11/31), cm_size 5, delta_T 2(同時是 Layer 2 展開判準), noise_floor=ambient count(105)。latency **1.31 μs**。
B2: **alpha 2.0**(2026-08-09 重掃 1.1–4.0 全域不敏感)。B3 udf: **recover_bg_frac 0.70**(2026-08-09 重調,唯一失效的閘門), I_thr 0.05, inlier 0.05m, front_tol 1.0m, msac_iters 100, K=4。
**材質**:HR_SIGN / HR_CONE / RETRO 的 **roughness 0.30**(2026-08-09,比照 rig;retro 佔比 86%)。

---

## 4. 重要設計決策（別推翻）
1. **echo=CoM**(`base.sliding_window_sum`+`com_bin`),對齊硬體 `TDC_platform_v5.v`,非 argmax。硬體 glare 決策(edge-deletion)使用者說錯→Python cond_A/B/C 不照硬體。
2. **B1=平台關抗炫光**(與 OURS 共用 CoM)→ 非眩光像素 B1≡OURS。B1/OURS 永遠輸出深度(無 invalid)。
3. **OURS noise_floor=已知 ambient count**(不從 bin 估)。
4. **B3 吃多重回波點雲**(非 B1 塌縮深度;B1 丟掉 halo 的背景第二峰→B3 沒它就贏不了)。**遮擋判據**:有背景回波=鬼影→撈回實測背景;不透明物體遮背景→保留。乾淨背景/物體不碰。
5. **B4=mini U-Net(grid)非 PointNet**(資料是 128×128 網格,CNN 用空間鄰域;PointNet 丟掉)。輸入=多重回波 channels(top-3 深度+強度=6ch,channel0=B1)。輸出=**residual(tanh)對 B1 修正量**,depth=clip(B1+residual×max_range)。
6. **mIoU=depth-layer**(同深度物體合併成層;tol=MATCH_TOL_M 0.75 吸收 pile-up walk)。完美預測天花板 ~0.97。
7. ❌ **「眩光 gate=HR 材質」已被實機推翻(2026-08-07)**。現為**單一固定透鏡 PSF、完全不 gate**:blooming 是光學缺陷,散開的是光不是反射率。實測消光黑 1.54 px / 白 6.54 / 反光 ≥8.04 是連續斜坡,材質 gate 是 ρ=0.7 的懸崖做不出來。halo 隨亮度變寬是**自然湧現**(亮源有更多 PSF 尾巴壓過背景回波),不需要強度分層。
8. **GT `is_glare_affected` = 渲染出來的污染比**(`bloom_contamination`),非幾何膨脹 —— GT 與渲染共用同一個卷積,不可能脫節。
9. **OURS Stage 3 = 兩層**(trigger → edge-bounded 區域展開):偵測與範圍解耦,門檻維持嚴格、範圍交給連續性。見 CLAUDE.md §5.3。

---

## 5. Forward model 眩光分層（`spad_model.py`）
**❌ HR gate 已移除(2026-08-07,實機推翻)。現為單一固定高斯 PSF 對整幀卷積**(σx 6.97 / σy 1.39 px,`mode='nearest'` 邊界複製),不 gate、不分層:
1. **Blooming**:所有表面都暈開,halo 寬度隨亮度自然變化(`r ∝ σ√ln(I/背景)`)。實機三材質驗證見 `docs/CALIBRATION_LOG.md`。
2. **陰影也會暈**(blooming 的鏡像):物體遮住背景 → 該時間 bin 在物體內為 0 → PSF 把鄰近背景像素與這個洞平均 → **背景回波在物體旁變暗**(2px 處 0.89×,20px 恢復)。這是 cond_B 失敗的直接成因,**不是 pile-up**。
3. **Range anomaly**:靠 pile-up walk。
- ❌ **Veiling 層已移除**(TODO #1,commit `ecd4acd`):原本是 HR halo 外緣 4px 環帶 + range-anomalous 鬼影,**手動注入、無法從第一性原理導出** → 與 digital-twin 主張衝突而移除。`is_veil_affected` GT、`config.py` veil_* keys、`tools/show_veil.py`/`compare_veil_beam.py` 一併刪;before/after 檢查見新 `tools/verify_veiling_removed.py`。⚠️ 影響:B3(UDF)原靠撈 veil 鬼影佔便宜,移除後 B3 眩光優勢應縮小、對 OURS 可能更有利 → **benchmark 數字待重跑**(與 optics 重校一起,見 §9)。

---

## 6. Dataset（12 類結構化生成器,2026-06-16 重生）
`training/scene_factory.py`(**12 類** T0–T11,每類**強制不變量**)+ `training/dataset.py`(每類各自子資料夾、T0 少、train/val/test、manifest 記 factors、per-type montage=**前 6 張** GT-depth 單張)。`.npz` 存 **histogram(超集)+GT**(veiling 已移除,GT 無 is_veil_affected);**多重回波點雲 derive 不存**。
類型:T0 flat / T1 單HR / T2 單normal / T3 2HR重疊 / T4 HR前+normal後重疊(眩光遮弱⭐) / T5 2normal重疊 / T6 多物 / T7 2HR橫向stripe **+roll** / T8 2normal橫向 **+roll** / T9 HR+normal橫向 **+roll** / T10 開放道路 / **T11 normal前+HR後重疊(眩光躲弱前景後,T4 反面⭐NEW)**。
不變量:重疊型=前物對齊後物影像欄+**部分重疊**(overlap_frac 0.35–1.0);橫向型=細高 **stripe**+間距(含次像素=解析度極限)+ **整個 pattern 平面內 roll 0/30/45/60/90°**;HR 型必含 HR。
形狀:**box / disk(圓/橢圓)/ cyl / plane**;**平面內 roll 已實作(PLANE/DISK,用於 T7-9)**,圓柱 roll / tilt 未做。
指令:`python -m training.dataset --num_scenes 7700 --split 0.714286 0.142857 0.142857 --viz`。**目前 `data/` 是正式集 7703 張(train/val/test=5502/1100/1101,11GB,新 forward model:無 veiling + retro + 背景重校),每類子資料夾 + 12 montage**。**data/ 已 gitignore**。
- **預覽/inference 集**:`tools/make_preview_dataset.py` → `data_preview/`(扁平,每類 10 張共 120,npz+png,已 gitignore)。
- **dataset.py 改動(2026-06-05)**:simulator/scene_factory 改 **lazy import**(iter_split 不需 simulator → colab 包可不帶 simulator);新增 `--split` CLI;**manifest 路徑改 POSIX `/`**(原 Windows `\` 在 Colab 壞)+ iter_split 讀時 `.replace("\\","/")` 防禦。

---

## 7. B4 mini U-Net（`training/` + `algorithms/b4_unet.py`）— residual + 純 masked L1（初版裝機）
- `models.py MiniUNet(residual=True)`:輸出 **tanh** = 對 B1 的修正量,`depth=B1+residual`(背景≈0)。`b4_data.load_split(residual=True)` 產 residual target。`b4_unet.py` 讀 ckpt `residual` 旗標重建。詳見記憶 [[b4-training-decisions]]。
- **早期病因(絕對回歸 v1)=loss 失衡**:只 ~1.3% 像素需修正(其餘要 0)→ 絕對回歸的 plain masked-L1 被零主導 → 輸出≈0(recall=0、ghost 最高、輸 B1)。**改 residual 後此問題消失**(乾淨像素 target≈0 網路學得到)→ **純 masked L1 即可用,裝機即此版**。輸入沒問題(強度有給、HR 9686/normal 1333 可分;需救像素 100% 有背景峰)。
- **加權=備選,非裝機**:`_weighted_masked_l1`(train_b4.py,CLI `--glare_weight`,**預設 0.0=純 masked L1**)把眩光像素加權 (1+GLARE_W)。sweep 雖一度建議 w40,但**加權版在正常區 over-correct(亂抓乾淨像素)→ 否決**;**裝機用純 masked L1 初版**(2026-06-08 使用者確認)。
- weights:`training/checkpoints/b4_unet.pt`(gitignore);v2 Drive 存 `b4_unet_v2.pt`。runner 保護式註冊。
- **colab 訓練包**:`colab/`=v1 凍結;`colab_v2/`=weighted loss + notebook Cell 6 完整指標(RMSE/recall/ghost 表+長條圖)。抗斷線(Setup idempotent、cache/ckpt 存 Drive)。打包 `colab*.zip`(gitignore)。
- **B4 已完成(非下一步)**:colab_v2 加權版訓出但因正常區亂抓被否決;**裝機=純 masked L1 初版 `b4_unet.pt`**(5000/60ep),benchmark 已重生。

---

## 8. 已知問題 / 待修
1. ✅ **veiling 層整個移除**(2026-06-15,TODO #1;非物理 → 砍)。✅ S3 遠 HR 不 bloom(已修:錐→平板)。✅ bloom gate 改 HR 材質。
   🔴 **NEW 校正債(阻塞 dataset/benchmark)**:optics 1/π 修正後背景牆暗 ~π 倍、`optics_constant` 未動 → 4 測試 fail(60→56)。**必須先重校 optics_constant ×~π + rho_retro,再重跑測試/benchmark/dataset**。詳見 `docs/TODO_post_advisor.md` §1b。
2. ✅ **B4 正式訓練完成**:residual + 純 masked L1,初版 A 裝機、benchmark 重生(見 §1;加權版亂抓被否決)。
3. **OURS↔天花板差距**(S2:OURS 1.39 vs B3 0.20 / B4 0.147):非「OURS 接近天花板」;待決定強化 OURS or 接受 B3/B4=ceiling。
   **新破口**:B4 在 S2/S3/S6 depth_rmse 贏 B3 → 報告不能再寫「B3 是唯一天花板」,要改成 B3(recall)vs B4(RMSE/ghost)各擅勝場。
4. ✅ **latency model 已修(2026-06-05)**:改 pipeline-latency —— streaming 前處理(B1/B2/OURS)報固定管線深度延遲(μs,frame-size 無關),batch 後處理(B3/B4)報整幀運算(ms)。OURS 0.91μs≈B1,B2 13μs(排序瓶頸 O(T×N_train)),B3 69ms/B4 30ms。base.py latency rule + 各 estimate_latency_us 註解已同步;cost bar 圖改 log 軸。
5. **REPORT.md §3 散文**寫死舊數字(表格正確)。✅ **CLAUDE.md §5.4/§5.5 已同步(2026-06-07)**:§5.4 改為 B3 吃多重回波點雲+MSAC 背景平面+遮擋判據;§5.5 改為 mini U-Net(grid CNN,非 PointNet)+6ch 多重回波輸入+residual+純 masked L1(初版裝機;加權版否決)。
6. **sim-tuning attack 風險**:大量手調旋鈕;補 blooming-width 對齊文獻、別在評估場景調參。

---

## 9. 下一步(建議序)
> **canonical TODO 清單 = `docs/TODO_post_advisor.md`**(與教授討論後 8 點,含 🔴🟡🟢 優先序與執行順序)。下面只留里程碑/已結案項。
1. ✅ **教授 TODO 進度**(2026-06-15/16):#1 veiling 移除、#1b optics 重校(optics_constant 0.047 + ambient 4200 SNR=4 + retro_scale 0.11)、#3 BRDF roughness 圖、#8 S6 sweep 取消;#4 roll 部分(PLANE/DISK roll + S5 四角度 benchmark + dataset T7-9 roll)。額外:S3 右=HR 圓柱、retro channel、**B3 優化到 depth_rmse+mIoU 處處 ≥ OURS**(noise fix + `recover_bg_frac=0.85`)。
2. ✅ **dataset 重生**(2026-06-16,7703 張、12 類含 T11);benchmark + 24 圖已用新 forward model 重跑。
3. ✅ **B4 重訓裝機**(2026-06-16,Colab T4;新 7703 dataset、residual + 純 masked L1)→ `b4_unet.pt` 換新、benchmark + 24 圖 + REPORT 全部用新 B4 重生。colab/ colab_v2/ config 已同步 ambient 4200(原 3000 會讓 train/inference echo 門檻不一致)。
4. 🔜 **下一步 = data_preview/ 120 張全面評估**(12 類各 10,`tools/make_preview_dataset.py` 已生)→ 補各類型平均 mIoU/recall/ghost 的分布級統計(含 T4/T11 眩光遮蔽 + roll)。
5. **剩餘 TODO**(`docs/TODO_post_advisor.md`):#2 hardware-friendly 改名、#5 radar 圖、#6 擬真硬體場景(需硬體規格)、#7 報告重構(✅ U-Net 架構圖已做 `tools/show_unet_architecture.py`);S5 完整 d_min(R,角度) sweep、圓柱 roll(選用)。
6. ⚠️ **報告敘事待大改**:三軸三贏(OURS=即時主角、B3=精度/recall 天花板、B4=mIoU/ghost 最佳),含 B4 矛盾現象;**知識庫 `docs/PAPER_KNOWLEDGE_BASE.md` 已整理好餵 Claude chat**。REPORT.md §3 散文舊數字、報告 PPT 都要依新數字重寫。

---

## 10. 檔案
**simulator/**:scene(+DISK/make_disk/make_plane,+roll_deg)、geometry(raycast+DISK intersect+平面內 roll+unproject/plane_range)、optics(Lambertian rho/π+Cook-Torrance+retro channel)、spad_model(pile-up+dead-time+Geiger+HR-gated bloom;veiling 已移除)、histogram(+hr_mask)、ground_truth(+hr_pixel_mask)、scenes(S1-S6,S3 右=圓柱、S5 四角度)
**algorithms/**:base(+extract_top_k_echoes)、b1_strongest、b2_oscfar、ours、b3_udf(多重回波)、b4_unet(U-Net wrapper)
**training/**:scene_factory(11類)、dataset(結構化+montage)、b4_data、models(MiniUNet)、train_b4、checkpoints/(gitignore)
**evaluation/**:metrics(depth-layer mIoU)、runner(5 演算法,b4 保護式)、plots、report、sweeps
**tools/**:show_veil、compare_veil_beam、sweep_isat_zones、sweep_specular_isat、tune_oscfar_alpha、dataset_structure_diagram(v3)、calibrate_optics、probe_*、**report_stage1_figures(8 張 Stage1 報告圖→results/report/stage1/)**
**tests/**(60):geometry/optics/spad_model/ground_truth/b1/b2/ours/b3/dataset
**colab/**(v1 凍結)、**colab_v2/**(weighted loss):config+algorithms+training 快照 + `b4_train_colab.ipynb`(抗斷線)+ README;不含 simulator。打包 `colab*.zip`(gitignore)。
**docs/REPORT_SLIDES.md**:30 頁進度報告 PPT 逐頁英文文案(RW1-5 缺口、Stage1-4、dataset/training)。walk 驗證圖定調=sub-bin 有界(別宣稱處處 1-3cm)。
