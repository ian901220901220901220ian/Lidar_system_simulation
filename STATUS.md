# STATUS.md — 專案進度快照

> 新對話續接方式:先讀 `CLAUDE.md`(規格)+ 本檔(進度)即可無痛接手。
> 模組設計文件(給人讀/教授討論)在 `docs/`:README + 01_config ~ 06_scenes,每模組一份,含公式與驗證圖。
> 本檔在每個階段結束時更新。最後更新:**階段一全部完成**(step 7 tests + 校正)。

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

## 5. 下一步:階段二(演算法)

**階段一(simulator)已全部完成並通過 26 項 pytest。** 進階段二,依 CLAUDE.md §11 順序:
1. `algorithms/base.py`(AlgorithmBase 抽象類別、FrameResult、AlgorithmCategory)
2. `algorithms/b1_strongest.py` + test(最簡單,先驗證演算法介面)
3. `algorithms/ours.py` + test(主角,Stage 0-3 完整)
4. `algorithms/b2_oscfar.py` → `b3_udf.py` → `b4_pointnet.py`

備忘:S5 在 5m 處 1px≈2cm,d≤2cm 接近單像素極限(預期不可解析);
S6 前景小方塊(0.3m)嵌後景大方塊(0.7m),邊界形成深度雙回波。
