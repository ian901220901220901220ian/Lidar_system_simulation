# STATUS.md — 專案進度快照

> 新對話續接方式:先讀 `CLAUDE.md`(規格)+ 本檔(進度)即可無痛接手。
> 模組設計文件(給人讀/教授討論)在 `docs/`:README + 01_config ~ 06_scenes,每模組一份,含公式與驗證圖。
> 本檔在每個階段結束時更新。最後更新:**階段二進行中**(base + B1 + OURS 完成,40 pytest 全過)。

---

## 1. 已完成的檔案

| 檔案 | 狀態 | 說明 |
|---|---|---|
| `config.py` | ✅ | SYSTEM_CONFIG / OPTICS_CONFIG / ALGORITHM_CONFIG + 路徑 helper(`get_debug_dir`/`get_figures_dir`)+ `bin_to_meter`/`meter_to_bin`/`make_rng` |
| `.claudeignore` | ✅ | 排除 results/、data/、__pycache__、checkpoints 以省 context |
| `simulator/scene.py` | ✅ | Scene/SceneObject/Background dataclass、ObjectType、`make_plane/box/cylinder`、`reflectivity_lookup()`(回傳 spec/diff/**roughness** 3-tuple) |
| `simulator/geometry.py` | ✅ | 針孔內參、2×2 子光線、1D 高斯 beam profile、平面/方塊/圓柱解析 intersection(向量化)、`RaycastResult`(含 `cos_incidence()`/`nearest_depth_map()`) |
| `simulator/optics.py` | ✅ | **Lambertian + Cook-Torrance**(Beckmann D × Smith-Schlick G × Fresnel F),`compute_received_photons()`,角度掃描驗證圖 |
| `simulator/spad_model.py` | ✅ | temporal profile + 空間 blooming PSF + inhomogeneous Poisson first-photon trigger + non-paralyzable dead-time(滑動視窗遮蔽)+ Geiger 飽和 + Poisson 雜訊。`simulate_histogram()`。checkpoint 含**永久 walk-error 診斷** |
| `simulator/ground_truth.py` | ✅ | `GroundTruth` dataclass(§6.4 全欄位)+ `build_ground_truth()`。含 mixed-pixel(子光線跨 ≥2 物體)、2-layer 結構、`is_glare_affected`(HR + 水平 halo,binary_dilation) |
| `simulator/histogram.py` | ✅ | **`Simulator` 總指揮**:`run(scene)` 串 geometry→optics→spad(+可選 GT),回傳 `SimulationResult`。spad 已含累積,不重複造輪子 |
| `simulator/scenes.py` | ✅ | S1~S6 場景:靜態 builder(s1/s2/s3)+ 掃描 generator(s5 橫向/s6 縱向)+ `iter_benchmark_scenes()`(展開 68 case,S4 用 config_override 改 ambient)。材質 preset HR_SIGN/HR_CONE/MEDIUM/WALL |
| `tools/calibrate_optics.py` | ✅ | optics_constant 校正工具(掃描 + 距離特性);定案 **optics_constant=1e-3** |
| `tests/` (4 檔) | ✅ | test_geometry/optics/spad_model/ground_truth,**pytest 26 項全通過** |
| `docs/` (7 檔) | ✅ | 各模組設計文件(給教授討論) |

**尚未開始**:所有 `algorithms/`、`training/`、`evaluation/`。

**benchmark case 數**:68(3 靜態 + 7 S4 ambient + 50 S5 橫向 + 8 S6 縱向)。
**測試**:`pytest tests/ -q` → 26 passed。

---

## 2. 重要設計決策

1. **座標系**:感測器在原點,+Z 光軸,+X 右,+Y 上。單位公尺。
2. **W=128**:模擬 128×128 line-scan(§5.3 的 32-ch 是硬體原型,模擬用 128)。
3. **反射模型**:採 Lambertian 漫反射 + Cook-Torrance 鏡面(**非** CLAUDE.md §6.1 字面 Phong),參考使用者舊 digital twin `sim_system3.py` 後的折衷。因此 SceneObject 多了 `roughness`(Beckmann m)欄位。詳見記憶 optics-model-decision。
4. **PDP 是定值**(per-photon 元件常數,不隨光強變);光強非線性由 SPAD trigger model(Geiger 飽和 + dead-time 遮蔽)處理,不放進 PDP。
5. **ambient_kcps 視為已偵測計數率**(不再乘 PDP),signal 才乘 PDP×FF。
6. **dead-time pile-up**:用「滑動視窗(dead_bins=8)累積 λ 的 first-photon 遮蔽」近似 non-paralyzable,early bin 遮蔽 late bin。
7. **輸出慣例**:Python 執行輸出全英文(避免 PowerShell 中文亂碼);註解/討論用繁中。每模組 `__main__` 設 debug checkpoint,輸出存 `results/debug/<module>/`。

---

## 3. 物理驗證現況(§6.2)

- ✅ **弱 Lambertian 背景 walk error:10m -1.8cm、15m -2.0cm**(clean CoM,符合文獻 1-3cm;optics_constant=1e-3 校正)
- ✅ **HR pile-up walk ≈ −64cm**(過飽和回波觸發在上升緣,naive B1 失敗證據)
- ✅ **blooming ghost**:HR 邊緣外鄰近 pixel 出現「近距鬼影峰(強)+ 真背景峰(弱)」雙峰 → OURS 多重回波主戰場
- ✅ Beckmann 角度掃描:roughness 越小鏡面波瓣越窄越高
- ✅ **GT 結構正確**:mixed-pixel 落在 HR 邊緣輪廓、is_glare_affected 為「水平加寬」的 halo(line-scan)、naive argmax 深度圖 vs GT 對比清楚呈現 pile-up + blooming 鬼影

---

## 4. 已知議題 / TODO

- ⚠️ **`OPTICS_CONFIG['optics_constant']=5e-3` 為暫定值**:決定 HR 飽和程度與 walk 量值。待 §6.2 正式驗證時用「Lambertian walk 1-3cm」基準精校(目前背景已達標,主要是確認 HR/中反射區間合理)。
- 📌 blooming PSF `psf_sigma_x_px=1.5` 之 15-20cm 橫向延伸(§6.2)尚未量化驗證(待 tests/scenes 完成後)。
- 📌 GT 的 `true_distance` 取「最近表面 (foreground)」;mixed-pixel 的背景層另存 `layer_distances[...,1]`,供 background-recall metric 使用。

---

## 5. 階段二進度(演算法)

| 檔案 | 狀態 | 說明 |
|---|---|---|
| `algorithms/base.py` | ✅ | AlgorithmBase / FrameResult / AlgorithmCategory,統一 I/O + run() 自動補 latency/flops |
| `algorithms/b1_strongest.py` | ✅ | B1 naive argmax baseline + test (7 項) |
| `algorithms/ours.py` | ✅ | OURS Stage 0-3 完整 + test (7 項機制驗證) |
| `tools/inspect_blooming.py` | ✅ | 確認 y 方向無 bloom、同心圓=幾何 |
| `tools/inspect_ours.py` | ✅ | OURS 中間量診斷 + K_sig sweep |

| `simulator/scenes.py` (random) | ✅ | `random_scene()` 隨機真實場景(號誌/反光板 RETRO/人/桿,可開放道路無牆);材質庫 RETRO/PERSON/POLE |
| `training/dataset.py` | ✅ | 生成/快取/載入 dataset(每場景存 histogram+GT 為壓縮 npz ~1.4MB、manifest.json、train/val/test split);`python -m training.dataset --num_scenes N --preview` |
| `tools/verify_figures.py` | ✅ | OURS/B1 各 7 檢查的 PASS 標註驗證圖 → results/debug/verify/ |

**尚未開始**:`b2_oscfar` / `b3_udf` / `b4_pointnet`、`training/train_b4.py`、`evaluation/`。
測試:`pytest tests/ -q` → **44 passed**(含 dataset roundtrip)。
**Dataset**:`data/`(gitignore)快取場景;驗證/評估從此載入,不重 gen。S2/S6 置中物體已偏移半像素(有 mixed pixels)。

### OURS 現況與已知議題
- ✅ 機制正確(乾淨雙回波單元測試:正確撈回背景)。
- ✅ **K_sig 校正 4.0 → 1.5**(原 spec 4.0 在 optics_constant=1e-3 的 SNR 下幾乎偵測不到背景;見 `tools/inspect_ours.py`)。
- ✅ 修正 Stage 1 兩個 bug:(a) `is_peak` 改 `>左 & >=右` 處理窄回波平頂;(b) 回波位置改用視窗內 raw argmax(平頂亦準)。
- ✅ S2 上:glare halo RMSE **OURS 526cm < B1 796cm**(background recall 成立),且暗邊正確標 invalid(不像 B1 亂報)。
- ⚠️ **待調(stage 4 ROC)**:halo 未 100% 撈回;邊緣混合像素可能過度撈回(該報前景卻報背景)→ 整體中央 RMSE OURS 135 略遜 B1 110。需 K_sig / delta_T / cond 條件的 ROC sweep,且應在中央照明區評估。

### 系統設定變更 (使用者要求)
- **FOV 30° → 10°**(總視場,左右各 ±5°):背景 15/cos(θ) 變化縮到 cm 級 → 同心圓問題消失(S1 近乎全平)。
- **beam σ 0.4 → 0.675**:中央/邊緣 intensity = 3:1(原 22.8:1),邊緣 4.4% → 33%。
- **背景 15m → 28m**:用滿 80 個 time bin(原 15m 只到 bin 40);max_range 30m。
- **物體改用「目標像素寬」定尺寸**(`scenes._size_for_px()`,取代舊 `_s`):主物體 ~30px(S2 box 32px),滿足 U-net 訓練 20-40px;S5 stripe 維持 5cm 物理(細解析度特徵)。物體位置依 FOV 半寬放置。
- **optics_constant 1e-3 → 0.01**:背景移到 28m 後重新校正(28m 為主要 Lambertian 參考)。28m walk≈-3cm(Tontini 1-3cm)、峰值 1184 ≫ ambient → 全畫面可靠;近距 HR 重度飽和 → 強 glare。
- 效果:**OURS 贏 B1**(S2 中央 256 vs 298cm、glare halo **1035 vs 2127cm**,鬼影誤差約半)。

### 跨模組發現
- **成像同心圓**(舊 30° FOV)= 背景 15/cos(θ) 幾何 + bin 量化,**非** blooming;y 方向 **無** bloom (line-scan 正確),x 方向 ±4px。10° FOV 後此問題消失。
- ⚠️ **格點對齊 → 0 混合像素**:置中於 x=0 的方塊 (S2/S6) 邊緣剛好落在像素邊界 (cx=63.5 + 整數半寬) → 子光線不跨界 → mixed px=0。這是完美對齊的人工產物。**待決定**:是否將場景物體略偏離光軸 (~2.5px) 以產生真實混合邊緣 (mixed-pixel RMSE metric 需要)。GT 測試已用偏移方塊繞過。

備忘:S5 在 5m 處 1px≈2cm;S6 前景小方塊嵌後景大方塊邊界形成深度雙回波。
