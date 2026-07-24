# FIGURES.md — 論文圖追蹤表

> 碩士論文：1D 線掃描光達平台之自適應眩光偵測與多重回波濾波硬體架構（高保真數位孿生驗證）。
> 本表追蹤所有論文圖的產製狀態。畫圖規範見 skill `thesis-figures`（`.claude/skills/thesis-figures/`）。

## 圖片類型
| 類型 | 說明 | 工具 | 必讀參考 |
|---|---|---|---|
| **A** | 系統架構 / 方塊圖 | draw.io XML | `references/drawio-style.md` |
| **B** | 光路示意圖 | draw.io XML | `references/drawio-style.md`（光學元件章節） |
| **C** | 時序圖 / 波形示意 | draw.io XML（限定色彩） | `references/drawio-style.md` |
| **D** | 模擬數據圖 | Python matplotlib | `references/simulation-plots.md` |

## 狀態圖例
🔴 未開始　🟡 進行中／待自檢　🟢 完成（drawio 交付 + 通過自檢）

## 追蹤表

> **檔案組織**：同章節所有圖放**同一個 drawio 檔**，一圖一分頁（分頁名 = 圖號）。
> 第二章 → `figures/ch2_figures.drawio`；第三章 → `figures/ch3_figures.drawio`；第四章 → `figures/ch4_figures.drawio`。
> **交付政策（2026-07-24 起）＝只留 `.drawio`，不再匯出／版控 PDF/PNG**（使用者要求；PNG 僅供自檢預覽，存 scratchpad 不進 repo）。需要 Word 用圖時再由 drawio 臨時匯出即可。

| 圖號 | 標題 | 類型 | 分頁 / 交付檔名 | 狀態 |
|---|---|---|---|---|
| **2-1** | ToF ranging principle | B+C | `ch2_figures.drawio#fig2-1` / `fig2-1_tof_principle` | 🟢 v2（Style S 粗線簡潔；紅出藍回、大字短名） |
| **2-2** | Histogram Max Count vs CoM | C | `ch2_figures.drawio#fig2-2` / `fig2-2_histogram_maxcount_com` | 🟢 v2（簡化到 Max Count vs CoM 兩標註、大字） |
| **2-3** | 1D line-scan architecture | B | `ch2_figures.drawio#fig2-3` / `fig2-3_linescan_architecture` | 🟢 v2（紅出藍回翻轉、短標籤、大字） |
| **2-4** | Pile-up & range walk | C | `ch2_figures.drawio#fig2-4` / `fig2-4_pileup_range_walk` | 🟢 v2（簡化 4 標註、大字） |
| **2-5** | Multi-echo & mixed pixel | B+C | `ch2_figures.drawio#fig2-5` / `fig2-5_multiecho_mixed_pixel` | 🟢 v2（紅光錐、大字、精簡標註） |
| **3-1** | LiDAR platform architecture | A | `ch3_figures.drawio#fig3-1` / `fig3-1_platform_architecture` | 🟢 v2（Tx 紅虛線框 / Rx 藍虛線框 / FPGA·PC 黑實線；紅出藍回；大字短名） |
| **3-2** | FPGA multi-clock-domain block diagram | A | `ch3_figures.drawio#fig3-2` / `fig3-2_fpga_clock_domains` | 🟢 v2（FPGA 圓角外框 + 四色時脈域框 400紅/100綠/125黃/20藍；大字短名） |
| **4-1** | Glare-pixel histogram (ghost ≫ background) | C | `ch4_figures.drawio#fig4-1` / `fig4-1_glare_pixel_histogram` | 🟢 v2（橘鬼影5柱叢≫綠背景3柱叢、藍雜訊底；Naive✗/OURS✓ 向下箭頭；大字） |
| **4-2** | Glare problem scene (side view) | B | `ch4_figures.drawio#fig4-2` / `fig4-2_problem_scene` | 🟢 v2（LiDAR→HR紅框+上下橘halo→牆；紅虛線止於鬼影✗、綠實線續到牆✓；僅交付 drawio） |
| **4-3** | OURS 4-stage pipeline（本章主圖） | A | `ch4_figures.drawio#fig4-3` / `fig4-3_ours_pipeline` | 🟢 v2（S3 改兩格：Trigger cond A∧B∧C ＋ Edge-bounded region sweep；底部帶＝front-end 0.91µs + bounded row sweep；僅交付 drawio） |
| **4-4** | Stage 0 ambient rejection (dual panel) | C | `ch4_figures.drawio#fig4-4` / `fig4-4_stage0_ambient` | 🟢 v2（低/高環境光雙panel共用y；門檻高度差、橘假峰✗/綠真峰✓；僅交付 drawio） |
| **4-5** | Stage 1 Top-2 echo search | C | `ch4_figures.drawio#fig4-5` / `fig4-5_stage1_top2` | 🟢 v2（S[n]三峰 橘peak1/綠peak2/灰rejected + T_echo；Reg max/2nd no-sorting；僅交付 drawio） |
| **4-6** | Stage 2 distance-adaptive I_sat LUT | C | `ch4_figures.drawio#fig4-6` / `fig4-6_stage2_isat_lut` | 🟢 v2（灰1/R²曲線+紅三段階梯 N>>s/(s+1)/(s+2)、4.1m/11.6m 分界=bin 11/31、加 T_noise 基線；僅交付 drawio） |
| **4-7** | Stage 3 two-layer trigger + region recovery | A | `ch4_figures.drawio#fig4-7` / `fig4-7_stage3_flowchart` | 🟢 v2（**兩層重畫**：Layer 1 灰=逐通道 A∧B∧C trigger、任一 No→Keep b1；Layer 2 橘=edge-bounded expand，C2≥T_noise→Replace b2/Keep b1 迴圈、edge reached→return to scan；僅交付 drawio） |
| **4-8** | cond_C spatial correlation (grid) | B+C | `ch4_figures.drawio#fig4-8` / `fig4-8_condC_spatial` | 🟢 v2（上排：Recovered-region 括弧＋Trigger channel＋Expand L/R＋Edge 標記；下排孤立橘格 cond C✗；僅交付 drawio） |
| **4-9** | mini U-Net architecture（引用既有圖，不重畫） | D | 引用 `results/figures/unet_architecture.png`（`tools/show_unet_architecture.py`） | 🟢 沿用 |
| — | 煙霧測試：多重回波波形 + 偵測門檻（環境驗證用，非論文圖） | D | `plots/smoke_test_multi_echo.py` → `figures/smoke_test_multi_echo.{pdf,png}` | 🟢 完成 |

> **本輪任務**：以 thesis-figures skill 全新重畫第二、三章 7 張圖，取代舊 master（`thesis_figures/論文圖*.drawio`、`~/Desktop/論文圖*.drawio`）。
> **fig2-3 說明**：內容 = 2026-07-10 驗收完成的「1D 線掃描光路與訊號鏈」圖（原暫存 `figures/fig3-3_optical_signal_chain.*`）。⚠️ 使用者 fig2-3 指令原文寫「RX 收斂至 SPAD 幾何中心」，但依較新已核准的 skill 規則 6（RX 成像→**打到不同像素 + 接收透鏡**），沿用改良版；畫到 2-3 時再與使用者確認。
> 待重畫的其他示意圖（後續章節，見記憶 paper-figure-drawio-style）：`stage1_ours_pipeline`⭐⭐、`stage1_forward_chain`、`unet_architecture`、`dataset_structure`、`scenes_topdown_schematic`、`reflection_types`。

---

## 長期工作流（使用者說「畫圖 X-Y：xxx」時）

1. **分類**圖片類型（A/B/C/D）→ 決定工具。
2. **讀對應 reference**：A–C 讀 `references/drawio-style.md`；D 讀 `references/simulation-plots.md`。
3. **產圖**：
   - A–C（draw.io）：手工 author mxGraphModel XML，套 thesis-figures 全規格（40px 網格、三級線寬、光學元件符號畫法、光路 ≤5 條、標籤加引線）。用 `~/.drawio-skill/styles/thesis.json` preset 佐證風格；**衝突時 thesis-figures 為準**。
   - D（matplotlib）：以 `.venv-figs` 跑 script，SciencePlots `['science','ieee','no-latex']`、單欄 3.5in、Okabe-Ito 色盤。
4. **自檢迴圈（最多 3 輪）**：
   - draw.io：`validate.py` 結構 lint → 匯出預覽 PNG（`draw.io.exe -x -f png --width 2000`，**不加 -e**）→ 視覺逐項檢查 → 修 XML → 重匯出。
   - matplotlib：存 PNG → 視覺檢查標籤/圖例遮擋、刻度密度、灰階可辨。
5. **交付（2026-07-24 起僅 drawio）**：只存可編輯的 `.drawio`（章節合檔）於 `figures/`；**不再匯出／版控 PDF/PNG**。自檢用 PNG 匯到 scratchpad 預覽即可（`draw.io.exe -x -f png -p <N> --width 2000`），不進 repo。需要 Word 用圖時再臨時匯出。
6. **更新本表**（圖號、狀態）。

### 環境速查
- **draw.io CLI**：`C:\Program Files\draw.io\draw.io.exe`（v30.2.4，不在 PATH，走完整路徑）。
- ⚠️ **多分頁匯出 `-p` 是 1-based**（不是 0-based）：`-p 1`=第 1 分頁、`-p 2`=第 2 分頁…；`-p 0` 會被夾到第 1 頁。從合檔匯出單張：`draw.io.exe -x -f png -p <N> -s 3 --crop -o figures/figX-Y_name.png figures/chZ_figures.drawio`。
- **繪圖 venv**：`.venv-figs`（matplotlib / numpy / scipy / scienceplots；本機無 LaTeX → 必加 `no-latex`）。
- **skills**：`.claude/skills/thesis-figures/`（風格權威）、`~/.claude/skills/drawio-skill/`（XML 管線 + 匯出 + `validate.py`）。
- **style preset**：`~/.drawio-skill/styles/thesis.json`（從 `論文圖_範本.drawio` StyleB 分頁學習）。
