# STATUS.md — 專案進度快照

> 新對話續接方式:先讀 `CLAUDE.md`(規格)+ 本檔(進度)即可無痛接手。
> 本檔在每個階段結束時更新。最後更新:階段一 step 4(spad_model)完成。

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

**尚未開始**:`histogram.py`、`ground_truth.py`、`scenes.py`、`tests/`、所有 `algorithms/`、`training/`、`evaluation/`。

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

- ✅ **弱 Lambertian 背景 walk error ≈ +0.1cm**(clean CoM,符合文獻 1-3cm)
- ✅ **HR pile-up walk ≈ −85cm**(過飽和回波觸發在上升緣,naive B1 失敗證據)
- ✅ **blooming ghost**:HR 邊緣外鄰近 pixel 出現「近距鬼影峰(強)+ 真背景峰(弱)」雙峰 → OURS 多重回波主戰場
- ✅ Beckmann 角度掃描:roughness 越小鏡面波瓣越窄越高

---

## 4. 已知議題 / TODO

- ⚠️ **`OPTICS_CONFIG['optics_constant']=5e-3` 為暫定值**:決定 HR 飽和程度與 walk 量值。待 §6.2 正式驗證時用「Lambertian walk 1-3cm」基準精校(目前背景已達標,主要是確認 HR/中反射區間合理)。
- 📌 `histogram.py` 規劃為「forward model 總指揮」:串 scene→geometry→optics→spad,提供 `Simulator.run(scene)` 一次產出 histogram(spad_model 已含累積,不重複造輪子)。
- 📌 `ground_truth.py` 需由 scene+geometry 產生 GroundTruth dataclass(§6.4),含 is_glare_affected / mixed-pixel / layer_distances。
- 📌 blooming PSF `psf_sigma_x_px=1.5` 之 15-20cm 橫向延伸(§6.2)尚未量化驗證。

---

## 5. 下一步

階段一 step 5:`simulator/histogram.py`(Simulator 總指揮)+ `simulator/ground_truth.py`。
之後 step 6 `scenes.py`(6 個場景)、step 7 `tests/`(物理驗證,正式 pytest + §6.2 校正)。
