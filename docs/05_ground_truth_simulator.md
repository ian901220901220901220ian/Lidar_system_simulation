# 05 — ground_truth.py + histogram.py（GT 與 Simulator 總指揮）

## GroundTruth（§6.4）
由 Scene + RaycastResult 產生，**純幾何真值，與感測器雜訊無關**。

| 欄位 | shape | 說明 |
|---|---|---|
| `true_distance` | (H,W) | 真實距離，取**最近表面（foreground）** |
| `surface_normal` | (H,W,3) | 主表面（占像素多數）外法向 |
| `object_id` | (H,W) | 主表面 id，0=背景 |
| `true_reflectivity` | (H,W) | 主表面 ρ |
| `is_hr` | (H,W) | ρ > 0.7 |
| `is_mixed_pixel` | (H,W) | 子光線打到 ≥2 物體（幾何邊緣） |
| `n_layers` | (H,W) | 1 或 2 |
| `layer_distances` | (H,W,2) | [foreground, background] |
| `layer_reflectivities` | (H,W,2) | [fg_ρ, bg_ρ] |
| `is_glare_affected` | (H,W) | HR PSF 影響區（HR + 水平 halo） |
| `ambient_kcps`, `laser_pulses` | scalar | 環境參數 |

**計算邏輯**：每 pixel 的 4 子光線依 object_id 分組 → 占多數者為主表面；最近/最遠的 present id 為 fg/bg 層。
`is_glare_affected` = 任何 HR 表面所在像素 + `binary_dilation`（水平 ±⌈3·psf_σ_x⌉ px，line-scan 故僅水平）。

> 設計：`true_distance` 取 foreground（最近不透明面，符合慣例）；mixed-pixel 的背景層另存 `layer_distances[...,1]`，供 **Background Recall** metric 用。
> 註：被 blooming 污染的背景像素，幾何上**非** mixed（子光線都打到背景），但 `is_glare_affected=True` → 這正是「真值 15m、naive 卻報鬼影」的評估標的。

![ground truth](../results/debug/ground_truth/debug_ground_truth.png)

驗證：mixed-pixel 落在 HR 方塊**邊緣輪廓**；is_glare_affected 為**水平加寬**的實心區（垂直不變，line-scan）。

## Simulator 總指揮（histogram.py）
`spad_model` 已含「累積 N_pulses」，histogram.py 不重複造輪子，而是 orchestration + 打包。

```python
sim = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)
result = sim.run(scene, with_ground_truth=True)
result.histogram      # (H,W,T) int，含 Poisson 雜訊
result.expected       # (H,W,T) 無雜訊期望
result.ground_truth   # GroundTruth
result.raycast / result.received / result.scene
```

`Simulator.run()` 串：`raycast_scene → compute_received_photons → simulate_histogram → build_ground_truth`。內參只在建構時算一次，可重複用於多場景。

![simulator pipeline](../results/debug/histogram/debug_simulator_pipeline.png)

左（sensor 強度）→ 中（naive argmax 深度，可見 pile-up + blooming 鬼影 halo）→ 右（GT 真值，乾淨）。中 vs 右的差異即 naive 的失真，是 OURS 要修的目標。
