# 模擬器設計文件總覽

> SPAD LiDAR 眩光偵測與多重回波濾波模擬 — 階段一（Simulator forward model）設計文件。
> 對應規格 `CLAUDE.md`、進度 `STATUS.md`。本資料夾每份文件對應一個模組／step。

---

## Forward model pipeline

```
 Scene 定義            幾何                光學                  SPAD 物理              輸出
┌──────────┐  ┌──────────────┐  ┌────────────────┐  ┌──────────────────────┐  ┌─────────────┐
│ scene.py │→ │ geometry.py  │→ │   optics.py    │→ │   spad_model.py      │→ │histogram[H,W,T]│
│ 物體+背景 │  │ raycasting   │  │ 反射散射模型    │  │ trigger/dead-time/   │  │  + GroundTruth │
│ +材質ρ,m │  │ t_hit,normal │  │ 返回光子數      │  │ 飽和/blooming/noise  │  │             │
└──────────┘  └──────────────┘  └────────────────┘  └──────────────────────┘  └─────────────┘
                      │                                                              ▲
                      └──────────────── ground_truth.py（由幾何產生 GT）────────────┘
              全部由 histogram.py 的 Simulator.run(scene) 一鍵串起；scenes.py 提供 S1–S6 場景
```

每個 bin → 距離：`d = bin × 2.5ns × c/2 = 0.375 m/bin`，共 80 bin（量程 30m）。

---

## 文件索引

| 文件 | 模組 | 內容 |
|---|---|---|
| [01_config.md](01_config.md) | `config.py` | 全域參數、單位換算、路徑/種子 helper |
| [02_geometry.md](02_geometry.md) | `scene.py` + `geometry.py` | 座標系、場景資料結構、解析 raycasting |
| [03_optics.md](03_optics.md) | `optics.py` | **Lambertian + Cook-Torrance 反射模型（含公式與驗證）** |
| [04_spad_model.md](04_spad_model.md) | `spad_model.py` | **SPAD trigger physics、pile-up、dead-time、飽和、blooming** |
| [05_ground_truth_simulator.md](05_ground_truth_simulator.md) | `ground_truth.py` + `histogram.py` | GroundTruth 結構、Simulator 總指揮 |
| [06_scenes.md](06_scenes.md) | `scenes.py` | S1–S6 測試場景（含俯視示意圖） |

---

## 核心設計決策（速覽）

1. **座標系**：感測器原點，+Z 光軸、+X 右、+Y 上，單位 m。
2. **反射模型**：Lambertian 漫反射 + Cook-Torrance 鏡面（**非** Phong），參考舊 digital twin `sim_system3.py` 折衷而來；SceneObject 因此多 `roughness` 欄位。
3. **PDP 為元件常數**（不隨光強變）；光強非線性由 SPAD（Geiger 飽和 + dead-time 遮蔽）處理。
4. **pile-up**：inhomogeneous Poisson first-photon 模型 + non-paralyzable dead-time 滑動視窗遮蔽。
5. **GT true_distance 取最近表面（foreground）**；混合像素的背景層另存 `layer_distances[...,1]` 供 background-recall。
6. **工程約定**：Python 執行輸出全英文（避免 console 亂碼）；每模組 `__main__` 設 debug checkpoint，輸出存 `results/debug/<module>/`。

---

## 物理驗證現況（§6.2）

| 驗證項 | 結果 | 圖 |
|---|---|---|
| 單目標 Lambertian walk error | **背景 28m −3cm**（達標 1–3cm；近距 pile-up 較大） | `../results/debug/spad/debug_spad_histograms.png` |
| HR pile-up walk | **−64cm**（naive 失敗證據） | 同上 |
| blooming 鬼影雙峰 | 近距鬼影 + 真背景兩峰 | 同上 |
| Cook-Torrance 角度依存 | 鏡面隨角度崩塌、roughness 控制波瓣寬 | `../results/debug/optics/debug_optics_angle_sweep.png` |
| GT 結構 | mixed-pixel 落在 HR 邊緣、glare halo 水平加寬 | `../results/debug/ground_truth/debug_ground_truth.png` |

> ✅ `optics_constant` 已校正（0.01，背景 28m）。FOV=10°、beam 中央/邊緣=3:1。待辦：blooming 橫向延伸量化（evaluation 階段）。
> 測試:`pytest tests/` 共 26 項全通過（geometry/optics/spad/ground_truth）。
