# STATUS.md — 專案進度快照（單一最新版）

> **新對話續接**:讀 `CLAUDE.md`(規格)+ 本檔(現況)即可無痛接手。模組細節/公式/驗證圖見 `docs/`(README + 01_config~06_scenes,中文)。
> **慣例**:所有 `.py` 一律**全英文**(docstring/註解/訊息);`docs/`、`.md`、與使用者對話用**中文**。每模組 `__main__` 有 debug checkpoint,輸出存 `results/debug/<module>/`。
> **git**:已是 repo;git.exe 在 `C:\Program Files\Git\cmd\git.exe`(現有 shell PATH 沒有,用完整路徑)。每階段 commit。
> 最後更新:階段二進行中(base + B1 + OURS 完成),**44 pytest 全過**。

---

## 0. 進度總覽（CLAUDE.md §11 四階段）
- **階段一 Simulator：✅ 100% 完成**（config + scene/geometry/optics/spad/histogram/ground_truth/scenes + 物理驗證 + 校正）
- **階段二 Algorithms：🔵 3/6**（`base` + `B1` + `OURS` 完成;B2/B3/B4 未開始）
- **階段三 Training：🔵 dataset 完成**(`training/dataset.py`);`train_b4.py` 未開始
- **階段四 Evaluation：⬜ 未開始**(`evaluation/metrics.py` / `runner.py` / `plots.py`)
- 測試:`pytest tests/ -q` → **44 passed**(6 檔)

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
| pdp, fill_factor | 0.05, 0.3 | signal ×PDP×FF;ambient 不乘 |
| psf_sigma_x/y_px | 1.5, 0 | blooming 僅水平(line-scan) |
| ambient_kcps | 3000 | 已偵測計數率 |
| laser_pulses, peak_photons | 10000, 1e6 | |
| **OPTICS optics_constant** | **0.01** | §6.2 校正(背景 28m walk≈−3cm) |
| **OURS K_sig** | **1.5**（原 spec 4.0) | 降低才偵測得到弱背景次峰 |
| OURS cm_size, delta_T | 5, 2 bins | CoM 窗、空間相關容差 |

---

## 2. 已完成檔案
**simulator/**:`scene`(+roughness 欄位)、`geometry`(解析 raycasting、內參、beam profile)、`optics`(Lambertian + Cook-Torrance)、`spad_model`(inhomogeneous Poisson first-photon + dead-time 滑窗 + Geiger 飽和 + blooming + Poisson)、`histogram`(`Simulator.run` 總指揮)、`ground_truth`(§6.4 全欄位)、`scenes`(S1~S6 benchmark 68 case + `random_scene` 隨機真實場景 + 材質庫)
**algorithms/**:`base`(AlgorithmBase/FrameResult/Category)、`b1_strongest`(argmax baseline)、`ours`(Stage 0-3 完整)
**training/**:`dataset.py`(生成/快取/載入 + `--inspect`/`--preview`)
**tools/**:`calibrate_optics`、`inspect_blooming`、`inspect_ours`、`verify_figures`
**tests/**(6 檔,44 項):geometry/optics/spad_model/ground_truth/b1_strongest/ours/dataset
**docs/**(7 檔,中文,數字已更新到上表)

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

## 5. OURS 現況
- ✅ 機制正確(乾淨雙回波單元測試撈回背景);Stage 1 兩 bug 已修(平頂 is_peak、視窗 raw-argmax refine)。
- ✅ S2 上**贏 B1**:中央 RMSE 256 vs 298cm、glare halo **1035 vs 2127cm**(鬼影誤差約半);暗邊正確標 invalid。
- ⚠️ **待 stage-4 ROC 調參**:halo 未 100% 撈回、邊緣混合像素可能過度撈回。需 K_sig/delta_T/cond ROC sweep,且評估限中央照明區(beam>0.1)。

---

## 6. Dataset（`training/dataset.py`)
- 隨機真實場景:號誌/反光板(RETRO 眩光源)/人/桿,~30% 開放道路(無近牆);不含車/路。
- 每場景壓縮 `.npz`(histogram(128,128,80)+ GT 欄位,~1.4MB)+ `manifest.json`(train/val/test split)。已存在跳過(快取)。
- CLI:`python -m training.dataset --num_scenes N --preview` / `--inspect IDX`。`data/` 已 gitignore(目前有 24 個 demo 場景)。
- **目的**:驗證/評估從 `data/` 載入,不重 gen。

---

## 7. 下一步
**建議:`evaluation/metrics.py` + `runner.py`** — 從 dataset 載入、跑各演算法、算 §8 指標(mIoU / Depth RMSE(全+mixed) / Background Recall / Ghost Count / Blooming Width / Edge MAE / Latency / FLOPs)+ S5/S6 的 d_min / ΔR_min resolution → **量化 OURS vs B1**。
替代:先補 B2 OS-CFAR。

備忘:S5 在 5m 處 1px≈0.68cm(10° FOV);S6 前景小方塊嵌後景大方塊邊界形成深度雙回波。
