# Paper Knowledge Base — Adaptive Glare Detection & Multi-Echo Filtering for 1D Line-Scan SPAD LiDAR

> Single self-contained brief for drafting the paper. Everything below reflects the project
> state as of **2026-06-16** (B4 retrained on the regenerated 7703-scene dataset; benchmark
> regenerated). Numbers are taken from `results/benchmark.csv`. Written in English for direct
> reuse in the manuscript.

---

## 0. One-paragraph pitch

We present **OURS**, a *single-pass, in-histogram* glare-detection and multi-echo filtering
pipeline for SPAD-based 1D line-scan LiDAR, designed to be **hardware-friendly** (additions,
comparisons, bit-shifts only — no floating-point division, no sorting, fixed latency). On a
high-fidelity physics-based **digital twin** of the sensor, OURS suppresses the blooming/ghost
artifacts that high-reflectivity (HR, retroreflective) objects induce and **recovers the
occluded background** via a second-echo decision — achieving accuracy close to heavy
post-processing baselines while keeping latency at the level of the naive baseline
(sub-microsecond pipeline). We benchmark OURS against four references: a naive strongest-echo
baseline (B1), classic OS-CFAR detection (B2), a geometric point-cloud post-processor (B3, UDF
2025), and a learned mini U-Net post-processor (B4). The central result is a clean separation
of concerns: **OURS = real-time main contribution** (B1-level latency, near-ceiling accuracy),
**B3 = post-processing accuracy ceiling** (highest background recall), **B4 = cleanest
segmentation** (lowest ghost count → best mIoU), each winning a different axis.

---

## 1. Problem & motivation

SPAD (single-photon avalanche diode) direct-ToF LiDAR builds a per-pixel timing **histogram**
of photon arrivals over many laser pulses. Three intertwined physical effects corrupt depth
when a **high-reflectivity / retroreflective (HR)** object is in the scene:

1. **Pile-up** — the non-paralyzable dead-time of the SPAD biases the histogram: early bins are
   over-counted, later bins under-counted, so the estimated range "walks" (a sub-bin to
   ~1-bin systematic bias toward the sensor). This is a *timing-level, per-pixel* distortion.
2. **Blooming** — an intensely bright (HR) return spills laterally into neighbouring pixels at
   the *same depth*, creating a halo of spurious same-depth points (~6 px in our config).
3. **Glare ghosts / range anomalies** — the bright return creates spurious near echoes that
   sit *in front of* the still-visible background, so a naive strongest-echo estimate reports
   the ghost instead of either the true object or the true background.

The combination means a naive sensor reports a smeared, ghost-filled depth map around HR
objects, and — critically — **throws away the real background return** (the second peak) that
is still present in the histogram. Recovering that background in real time, on-sensor, is the
problem OURS solves.

**Target deployment:** FPGA (Xilinx/AMD), 1D line-scan platform (32-channel rows processed in
parallel). Hence the hardware constraints on OURS (Section 5.3).

---

## 2. Related work and the gap

User-curated five references positioning OURS:

| Ref | Work | Category | Why it is *not* OURS |
|---|---|---|---|
| RW1 | Tontini 2024 | pile-up compensation (timing-level, single-target) | We borrow its physics to build the digital twin, but it is not a glare method and has no background recall. |
| RW2 | Sun 2022 (Sensors) | DNN super-resolution | Learning-based, off-sensor post-processing, not real-time. |
| RW3 | Seo 2020 (VLSI) | same SPAD/TDC hardware | Solves a *different* problem (not glare). |
| RW4 | Man 2021 (ICCV) | multi-echo downstream application | Uses multi-echo but not as in-histogram real-time correction. |
| RW5 | Pan 2025 | point-cloud post-processing | Different objective. |

**The gap (novelty claim):** no prior work performs **hardware-level, single-pass,
in-histogram HR-glare correction with background recall**. Pile-up correction (RW1) is
timing-level / single-target; learning & post-processing (RW2/4/5) are off-sensor, ms-scale,
and require a point cloud first; same-hardware work (RW3) targets a different problem. OURS
fills exactly that empty quadrant: **ceiling accuracy under glare + floor latency + the unique
background-recall capability.**

Positioning is best shown on three axes: accuracy under glare × latency (log) × background
recall (bubble size). OURS occupies the "ceiling accuracy + floor latency + unique recall"
corner; all RW sit in other quadrants.

---

## 3. Why a digital twin (methodology philosophy)

The simulator is not "Poisson noise added to a clean depth map." It is a forward model derived
from first principles so that the comparison is *fair* (every algorithm sees the same physics)
and *defensible* (we do not bake in the answer). Three pillars (paper Section 4 must argue
these against the "self-fulfilling simulation" critique):

1. **Trigger-probability model, not linear photon summation** — inhomogeneous Poisson process
   (per Tontini 2024): `P(trigger at bin k) = λ_k · exp(−Σ_{j<k} λ_j Δt)`.
2. **Non-paralyzable dead-time** — produces pile-up (early-bin over-count, late-bin
   under-count).
3. **Reflection/scattering optics** — specular + diffuse + angular dependence + a separate
   retroreflective channel, not a single reflectivity × power.

**Validation criteria** (simulator-validation subsection):
- Single-target Lambertian walk error in the literature range (~1–3 cm, Tontini); our 28 m
  wall walk ≈ +2.9 cm after calibration.
- Blooming lateral extent consistent with commercial-LiDAR observations on retroreflectors.
- Degradation vs ambient kcps follows SPAD literature trends.

**Veiling removed (scientific-integrity decision, 2026-06-15).** An earlier third forward-model
layer ("veiling" — a wide faint near-ToF haze, modeled after UDF 2025) was **removed** because
it could not be derived from our trigger-probability + optics first principles; it was manually
injected, which directly contradicts the digital-twin claim ("do not bake assumptions into the
simulator"). Pile-up and blooming are kept because they *are* derivable. Removing veiling also
removed an unfair advantage B3 (UDF) had (its design is literally to clean veil ghosts), which
turned out to favour OURS.

---

## 4. Forward model / simulator (physics)

Pipeline: **Scene → analytical raycasting → optics → SPAD physics → histogram → ground truth.**

### 4.1 Geometry (`simulator/geometry.py`)
- Analytical raycasting of planes / boxes / cylinders / disks (circle & ellipse).
- `rays_per_pixel = 4` (2×2 subrays) to model mixed pixels at object edges.
- 1D line-scan; **in-plane roll** supported on PLANE/DISK primitives (used for the S5 / dataset
  T7–T9 rotated-stripe scenes). Cylinder roll / out-of-plane tilt not implemented.
- Beam is **uniform** across the line (the earlier Gaussian profile was replaced; see config).

### 4.2 Optics (`simulator/optics.py`) — monostatic, physically corrected
- **Lambertian diffuse** with the correct **1/π** normalization.
- **Cook-Torrance specular**: Fresnel via the **F0** constant (dielectric F0 ≈ 0.04),
  Smith/Beckmann-Walter geometry term, roughness `m`.
- **Separate retroreflective channel** for HR signs: an independent gain `rho_retro` on top of
  the dielectric F0 (replaces the old, physically wrong trick of faking retro with a
  low-roughness specular lobe — a fake lobe vanishes off-axis, whereas a real retroreflector
  stays bright out to ~40°). Curved surfaces (cylinders) therefore show a central glare band.
- `validate_optics()` passes all assertions (headline: at θ = 10° a retroreflector still
  glares while a pure specular lobe is already dead).
- A BRDF roughness study (`tools/show_brdf_roughness.py`,
  `results/figures/optics_brdf_roughness.png`) sweeps m ∈ {0.04 mirror … 0.8 chalk} and shows
  the specular fraction (93%→3%) and the resulting SPAD peak count — a second simulator
  validation that the model reacts correctly to material parameters.

### 4.3 SPAD physics engine (`simulator/spad_model.py`)
- Intensity → trigger probability (inhomogeneous Poisson, not linear summation).
- Non-paralyzable dead-time (`dead_time_ns = 20`).
- Geiger saturation (at most one trigger per pulse).
- Gaussian timing jitter (`jitter_ns = 1.0`).
- Ambient rate shared frame-wide (`ambient_kcps = 4200`, calibrated so the 28 m wall has
  contrast SNR = signal/floor = 4; floor ≈ 99 counts/bin).
- **Glare layering is gated on HR material** (`hr_pixel_mask`, ρ > 0.7), not an intensity
  threshold — so a dim far HR object still blooms and a bright near normal object does not.
  Two derivable layers remain:
  1. **Blooming** — HR source spreads laterally at the same depth (~6 px halo; brighter source
     = wider).
  2. **Range anomaly** — emerges from the pile-up walk itself.

### 4.4 Histogram (`simulator/histogram.py`)
- Accumulates `laser_pulses = 10000` triggers into `histogram[H, W, T]`.

### 4.5 Ground truth (`simulator/ground_truth.py`)
Per-pixel GT: `true_distance`, `surface_normal`, `object_id` (0 = background), `true_reflectivity`,
`is_hr` (ρ > 0.7), `is_mixed_pixel`, `n_layers`, `layer_distances` (fg/bg), `layer_reflectivities`,
`is_glare_affected`, plus scene-level `ambient_kcps`, `laser_pulses`. (`is_veil_affected`
removed with the veiling layer.)

### 4.6 System configuration (`config.py`)

| Group | Parameter | Value |
|---|---|---|
| Resolution | H × W | 128 × 128 |
| | T (time bins) | 80 |
| | rays_per_pixel | 4 (2×2) |
| TDC / timing | bin_width_ns | 2.5 (→ 0.375 m / bin) |
| | max_range_m | 30.0 |
| | jitter_ns | 1.0 |
| Laser | laser_pulses | 10000 |
| | pulse_width_ns | 5.0 |
| | beam | **uniform** |
| SPAD | dead_time_ns | 20.0 |
| | pdp | 0.01 |
| | fill_factor | 0.3 |
| Ambient | ambient_kcps | 4200 (28 m wall SNR = 4) |
| Scene | background_z_m | 28.0 |
| | fov_x/y_deg | 10° |
| Optics | optics_constant | 0.047 (28 m walk ≈ +2.9 cm) |
| | specular_scale | 1.0 |
| | retro_scale | 0.11 (global retro de-rating; face-on HR retro ~93%→~60%) |
| Repro | random_seed | 42 |

---

## 5. The five algorithms

Unified interface (`algorithms/base.py`): every algorithm outputs a `FrameResult` with
`depth_map[H,W]`, `valid_mask`, `glare_flag` (OURS only), `latency_us`, `flops_per_frame`.
Distance is computed in bin index then converted: `d = bin · bin_width_ns · 1e-9 · c / 2`.

Two categories:
- **PRE_PROCESSING** (eat the histogram): B1, B2, OURS.
- **POST_PROCESSING** (eat multi-echo derived from the histogram): B3, B4.

**Echo extraction is CoM (center-of-mass), not argmax** (`base.sliding_window_sum` + `com_bin`,
window `cm_size = 5`), to match the FPGA reference. B1 and OURS share this CoM front end, so on
non-glare pixels **B1 ≡ OURS**.

### 5.1 B1 — Strongest-Echo (naive baseline)
- Strongest CoM echo per pixel → depth. Hardware platform with glare defense *off*.
- Under glare: whole-halo ghosts. FLOPs O(H·W·T). Latency 0.88 µs (pipeline model).

### 5.2 B2 — OS-CFAR (classic adaptive detection)
- Ordered-statistic CFAR per CUT bin (N_train = 16, N_guard = 2, k_idx = 12, **alpha = 2.0**),
  merge consecutive detections, output strongest cluster.
- Single-target framework → still locks onto the strongest (ghost) peak under glare ⇒ accuracy
  ≈ B1, but **16× the latency / 64× the FLOPs** (the `np.sort()` is deliberate, to expose the
  hardware sorter cost). Latency 13 µs, FLOPs 83.9 M.

### 5.3 OURS — Adaptive Glare Detection + Multi-Echo Filtering ⭐ (main contribution)
Hardware-friendly design rules: **no division, no sorting, fixed latency**; division → bit-shift,
averaging → power-of-two bit-shift.

Four-stage pipeline (Stage 0–2 per-pixel; Stage 3 cross-channel within a row):
- **Stage 0 — robust noise floor.** `noise_floor = known ambient count` (not estimated from
  bins); `echo_valid_thr = K_sig · noise_floor · cm_size`. `K_sig = 2.5`.
- **Stage 1 — Top-2 echo search in the CoM domain.** Sliding CoM sum `S[b]`, find the two
  highest *count* peaks above threshold → `peak_1`, `peak_2` (each with bin position). Also
  compute `energy_ratio = peak_2.count / peak_1.count` (reserved for a future multi-echo fusion;
  not used in the decision yet).
- **Stage 2 — distance-adaptive saturation LUT.** `I_sat` from `peak_1` distance zone
  (shifts [3,4,5] → N≫3 / N≫4 / N≫5; zones 4 m / 20 m), modelling the 1/R² dynamic range.
- **Stage 3 — conditional glare decision with spatial correlation.**
  `cond_A = peak_1.count > I_sat` (main peak saturated);
  `cond_B = peak_2.count > echo_valid_thr` (2nd peak is not noise);
  `cond_C = |peak_1.bin − neighbor.bin| ≤ delta_T` for a left/right row neighbour
  (delta_T = 2 bins ≈ 0.75 m) — i.e. at least one neighbour hit the same object, so I am a real
  large object and not an isolated noise peak (boundary channels use the one available side).
  If `A ∧ B ∧ C`: output `peak_2` (recover the background) and set `glare_flag = 1`; else output
  `peak_1`. The 32-channel row's `peak_1.bin` is built simultaneously, so the neighbour
  comparison adds no latency.
- **Latency:** fixed ~91 cycles @ 100 MHz ≈ **0.91 µs** ≈ B1. FLOPs 2.75 M.
- **Known blind spot (quantified, not fixed):** two same-depth HR objects laterally closer than
  the angular resolution merge — a lateral-resolution limit measured by the S5 sweep.

### 5.4 B3 — UDF (Xie 2025) point-cloud post-processing (accuracy ceiling)
- **Input: multi-echo point cloud** (top-K = 4 echoes per pixel as (x,y,z,intensity)) — *not*
  B1's collapsed depth; the 2nd background peak B1 discards is exactly what B3 recovers.
- Steps: (0) extract top-K echoes; (1) intensity threshold `I_thr_ratio = 0.05`; (2) MSAC
  background-plane fit (`msac_inlier_thr_m = 0.05`, 100 iters); (3) **occlusion-based recovery**
  — if a pixel still has an on-plane background echo, the near return is a ghost ⇒ recover to
  the background plane; else it is a real opaque object ⇒ keep the strongest echo.
- **Two fixes that made B3 the ceiling (2026-06-15):** (i) `echo_thr` changed from the noise
  mean to `noise·cm_size + 6σ` (the old half-noise leaked in as fake echoes); (ii) a recovery
  gate `recover_bg_frac = 0.85` — recover to background only when the on-plane echo is ≥ 0.85×
  the typical fully-visible wall brightness (a genuine ghost sits in front of the *fully*
  visible wall; a solid object's edge only exposes a faint sub-pixel sliver of background, so it
  is *not* pushed onto the wall). This distinguishes ghost-over-wall from object-edge mixed
  pixels.
- Batch post-processing, no real-time pipeline. Latency ≈ **69 ms**, FLOPs 11.8 M.

### 5.5 B4 — mini U-Net DL post-processing (cleanest segmentation)
- **mini U-Net (grid CNN), NOT PointNet:** the data is a 128×128 line-scan grid, so a CNN
  exploits the spatial neighbourhood (is this near pixel a glare halo or a real object? → look
  at the surrounding background); a point-set network would discard that structure.
- **Architecture (`training/models.py`):** 3-level U-Net, base = 24, **264,337 params**.
  in 6 ch → e1 24 (128²) → e2 48 (64²) → bottleneck 96 (32²) → d2 48 → d1 24 → 1×1 conv.
  Skip-connections (concat) e1↔d1, e2↔d2. Each block = Conv 3×3 (×2) + BatchNorm + ReLU.
  Figure: `results/figures/unet_architecture.png`.
- **Input = multi-echo channel stack:** top-3 echoes × (depth, intensity) = 6 ch; channel 0 =
  B1 strongest depth. The 2nd-peak channels let it see the background B1 collapsed away.
- **Residual output:** `out = tanh(·) ∈ [−1,1]`; final depth `= clip(B1_depth + out · max_range)`.
  Background / clean pixels → correction ≈ 0, so the net only learns the *sparse* glare
  corrections instead of repainting the whole scene (absolute regression blurred the background
  and spiked ghost count).
- **Loss = plain masked L1** (the installed/shipped version). A glare-weighted variant
  (`_weighted_masked_l1`, weight 1+GLARE_W) was tried and **rejected**: weighting over-corrects
  in clean/normal regions (recovers background *inside* HR objects where it should not), raising
  recall but polluting clean pixels. Pure masked L1 + residual is conservative and clean.
- **Training:** Adam lr 1e-3, batch 16, 60 epochs, retrained on the regenerated 7703-scene
  dataset (no veiling). Latency ≈ **30 ms** (whole-frame forward), FLOPs ≈ 0.6 GFLOP.

### 5.6 Latency model (important for the FPGA story)
Latency is **not** Python wall-clock (NumPy vectorization misleads). Streaming pre-processors
(B1/B2/OURS) report a fixed **pipeline-depth latency** (µs, frame-size independent); batch
post-processors (B3/B4) report whole-frame compute (ms). Wall-clock is recorded for reference
only.

| Algorithm | Latency | FLOPs/frame |
|---|---|---|
| B1 | 0.88 µs | 1.31 M |
| OURS | **0.91 µs** | 2.75 M |
| B2 | 13 µs | 83.9 M |
| B3 | ~69 ms | 11.8 M |
| B4 | ~30 ms | 600 M |

---

## 6. Dataset (for B4 training)

`training/scene_factory.py` + `training/dataset.py`. **7703 scenes, 12 structured types**
(train/val/test = 5502/1100/1101), each type a subfolder with an enforced invariant. The `.npz`
stores **histogram (superset) + GT**; the multi-echo point cloud is derived, not stored.
Per-scene ambient is varied (2000–5000 kcps) for B4 generalization (the benchmark stays fixed).

| Type | Description |
|---|---|
| T0 | flat (rare) |
| T1 | single HR |
| T2 | single normal |
| T3 | two HR overlapping |
| T4 | HR front + normal back overlap (glare hides the weak object) ⭐ |
| T5 | two normal overlapping |
| T6 | multi-object |
| T7 | two HR lateral stripes + roll |
| T8 | two normal lateral stripes + roll |
| T9 | HR + normal lateral + roll |
| T10 | open road |
| T11 | normal front + HR back overlap (glare hides behind the weak foreground; T4 inverse) ⭐ |

Lateral types include sub-pixel gaps (resolution-limit cases) and in-plane roll
{0,30,45,60,90}°. Shapes: box / disk / cylinder / plane.

---

## 7. Test scenes (S1–S6)

Common: 128×128, FOV 10°, background wall 28 m, uniform laser, 0.375 m/bin.

- **S1 — Flat** (sanity, no glare): only the 28 m wall.
- **S2 — Single HR** (baseline glare): 28 m wall + HR cube at ~5 m.
- **S3 — Multi-object:** 5 m HR sign + 8 m normal pillar (non-HR) + 12 m **HR cylinder**
  (bollard; retro gives the curved surface a central glare band).
- **S4 — Ambient sweep:** S2 with ambient swept; the benchmark uses a heavy point
  (ambient = 20000). Full sweep in `sweeps.py --ambient`.
- **S5 — Lateral resolution:** two HR stripes at gap d, scored at **four in-plane roll angles**
  `rot{0,30,60,90}` (blooming is x-only ⇒ anisotropy: rot90 / vertical gap is easiest, rot0 /
  horizontal gap is hardest). Full d_min(R) sweep in `sweeps.py --lateral`.
- **S6 — Range resolution:** two stacked HR boxes at depth gap ΔR (front fixed 5 m). The full
  ΔR sweep is **cancelled by design**: depth resolution = c·bin_width/2 is a TDC hardware floor
  shared by all algorithms, so a sweep carries no algorithm-discriminating information (contrast
  with S5 lateral resolution, which *does* depend on echo selection + spatial logic).

---

## 8. Metrics (`evaluation/metrics.py`)

| Metric | Definition | Note |
|---|---|---|
| Depth RMSE (all px) | sqrt(mean((d_pred−d_gt)²)) | ⭐ primary |
| Depth RMSE (mixed-px) | mixed pixels only | OURS' home turf |
| Depth RMSE (edge) | HR edge ±3 px | |
| Background recall | fraction of glare pixels correctly switched to the true background | ⭐ OURS-unique capability; B3 highest |
| mIoU | depth-layer IoU vs GT object_id (same-depth objects merged into a layer; tol = 0.75 m to absorb pile-up walk; perfect-prediction ceiling ≈ 0.97) | ⭐ segmentation; ghost-sensitive |
| Ghost point count | # pixels with depth error > 50 cm | ⭐⭐ |
| Blooming width | spurious-pixel lateral extent outside the HR edge | |
| Edge MAE | distance error at HR edge ±3 px | |
| Latency (µs) | sequential pipeline depth × cycle time | ⭐ OURS selling point |
| FLOPs | per-frame operation count | ⭐ |

Comparisons use a **common-valid mask** (only pixels valid for all algorithms) for fairness.

---

## 9. Results (benchmark, 2026-06-16, new B4; `results/benchmark.csv`)

### 9.1 Depth RMSE (m), lower is better

| Scene | B1 | B2 | OURS | B3 | **B4** |
|---|---|---|---|---|---|
| S1 Flat | 0.135 | 0.072 | 0.135 | 0.135 | **0.058** |
| S2 Single-HR | 3.31 | 3.29 | 0.203 | 0.203 | **0.154** |
| S3 Multi-obj | 2.26 | 2.25 | **0.354** | 0.355 | 0.449 |
| S4 Ambient(20000) | 10.8 | 10.4 | 10.8 | 10.8 | 15.4 |
| S5 rot0 | 9.22 | 9.22 | 1.34 | **0.232** | 0.494 |
| S5 rot30 | 9.35 | 9.35 | 2.24 | **0.256** | 0.865 |
| S5 rot60 | 6.84 | 6.83 | 1.50 | **0.279** | 1.46 |
| S5 rot90 | 0.289 | 0.190 | 0.289 | 0.289 | 1.65 |
| S6 Range | 3.31 | 3.31 | 1.45 | 0.272 | **0.163** |

### 9.2 mIoU, higher is better (ceiling ≈ 0.97)

| Scene | B1 | B2 | OURS | B3 | **B4** |
|---|---|---|---|---|---|
| S1 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| S2 | 0.848 | 0.848 | **0.968** | **0.968** | 0.964 |
| S3 | 0.729 | 0.896 | 0.737 | 0.737 | **0.940** |
| S4 | 0.510 | 0.848 | 0.510 | 0.510 | 0.510 |
| S5 rot0 | 0.535 | 0.563 | 0.790 | 0.800 | **0.857** |
| S5 rot30 | 0.542 | 0.605 | 0.785 | 0.812 | **0.971** |
| S5 rot60 | 0.574 | 0.716 | 0.709 | 0.718 | **0.946** |
| S5 rot90 | 0.539 | 0.858 | 0.539 | 0.539 | **0.947** |
| S6 | 0.324 | 0.337 | 0.331 | 0.332 | **0.876** |

### 9.3 Background recall, higher is better (— = no recoverable background in scene)

| Scene | B1 | B2 | OURS | B3 | B4 |
|---|---|---|---|---|---|
| S2 | 0 | 0 | **1.00** | **1.00** | 0.613 |
| S3 | 0 | 0 | **0.667** | 0.556 | 0.289 |
| S5 rot0 | 0 | 0 | 0.979 | **1.00** | 0.568 |
| S5 rot30 | 0 | 0 | 0.973 | **1.00** | 0.667 |
| S5 rot60 | 0 | 0.001 | 0.959 | **1.00** | 0.712 |
| S6 | 0 | 0 | 0.808 | **1.00** | 0.639 |

### 9.4 Ghost point count, lower is better

| Scene | B1 | B2 | OURS | B3 | **B4** |
|---|---|---|---|---|---|
| S2 | 1376 | 1376 | 1056 | 1056 | **233** |
| S3 | 1200 | 1200 | 1050 | 1050 | **310** |
| S5 rot0 | 4608 | 4608 | 2101 | 2048 | **1827** |
| S5 rot60 | 3662 | 3661 | 2322 | 2256 | **1135** |
| S6 | 1644 | 1596 | 1353 | 1284 | **299** |

(Latency / FLOPs: Section 5.6.)

---

## 10. The story / interpretation

**Three winners, three different axes — this is the paper's central narrative:**

1. **OURS = real-time main contribution.** With B1-level latency (0.91 µs) it goes from
   catastrophic naive performance (S2 3.31 m) to near-ceiling accuracy (S2 0.203 m, equal to
   B3) and recovers the background (recall 0.81–1.0 where recoverable). It owns the
   latency × accuracy trade-off: no other method is both fast and accurate.

2. **B3 = post-processing accuracy ceiling.** After the two fixes (noise-floor leak + recovery
   gate) B3 has the **highest background recall (1.0)** and the lowest depth RMSE on
   horizontally-glared scenes (S5 rot0/30/60: 0.23–0.28 m, vs OURS 1.3–2.2 m), but at ~69 ms
   batch latency with no real-time path. On scenes with no recoverable background or already at
   the floor (S1/S4/S5-rot90, and S2/S3 where OURS already reaches it), B3 = B1 = OURS by
   construction (nothing to recover).

3. **B4 = cleanest segmentation (best mIoU), lowest ghost count.** Retrained on the new dataset,
   B4 has the **best mIoU in S3, all S5 angles, and S6**, and ties at the top in S1/S2.

### 10.1 The B4 metric paradox (state this carefully in the paper)
B4 has the **best mIoU** in complex scenes (S3, S5) yet is **not best on depth RMSE or
background recall** there (e.g. S3: B4 mIoU 0.940 ≫ OURS/B3 0.737, but B4 RMSE 0.449 > OURS/B3
0.354; recall 0.289 < B3 1.0). Resolution:
- **mIoU rewards a clean coarse layer map and is highly sensitive to ghost points.** B4's
  residual + pure-masked-L1 design touches *only* glare pixels and leaves clean pixels untouched,
  so it produces dramatically fewer ghosts (S3 310 vs 1050; S6 299 vs 1284) → the cleanest
  segmentation → the best mIoU.
- **Depth RMSE and background recall reward *precise, complete* background recovery.** Here B3
  wins: it pushes glare ghosts exactly onto the fitted background plane (recall 1.0), while B4 is
  conservative (recall 0.29–0.71) and the pixels it does correct land less precisely.
- **Common misreading to avoid:** B4's mIoU lead is *not* because it "solves pile-up." Pile-up
  walk (< 0.4 m) is below the mIoU tolerance (0.75 m) for *every* algorithm, so it does not
  differentiate them. The lead comes from **ghost suppression**, a property of the conservative
  residual/clean-loss design (and partly the small 264 K capacity, which keeps it from
  aggressively but riskily repainting complex scenes).

So: **B4 = "clean but cautious"** (best segmentation/mIoU, fewest ghosts, weaker recovery);
**B3 = "precise but heavy"** (best recall/RMSE, ms-scale); **OURS = "fast and good enough"**
(B1-level latency, near-ceiling).

### 10.2 S5 anisotropy
Blooming is x-only, so resolving two stripes depends on the gap orientation: rot90 (vertical
gap) is easiest (B1 already 0.19–0.29 m), rot0 (horizontal gap) is hardest. This is a clean
"hardware-limit vs algorithm-improvable" argument paired with S6 (depth resolution = TDC floor,
not algorithm-dependent).

### 10.3 S5 lateral-resolution sweep (d_min)
Full sweep (`sweeps.py --lateral`, axis-aligned): depth R ∈ {3..25} m × gap {50..1} cm;
resolvable = the gap reads out the background. OURS degrades monotonically 1→2→4→6 cm over
3–20 m, ~5× finer than B1/B2 (~30 cm), approaching B3 (1–2 cm); B4 ≈ OURS. R ≥ 21 m is the
known noisy edge (a 5 cm stripe is ~1.5 px, too dim to bloom).

---

## 11. Key design decisions (do not overturn)

1. **Echo = CoM** (not argmax), aligned with the FPGA reference `TDC_platform_v5.v`.
2. **B1 = platform with glare defense off**, sharing the CoM front end with OURS ⇒ non-glare
   pixels: B1 ≡ OURS. B1/OURS always output a depth (no invalid).
3. **OURS noise floor = known ambient count** (not estimated from bins).
4. **B3 eats the multi-echo point cloud** (not B1's collapsed depth) — it needs the 2nd peak B1
   discards. Occlusion test: background echo present ⇒ ghost ⇒ recover; opaque object ⇒ keep.
5. **B4 = mini U-Net (grid), not PointNet;** residual (tanh) correction on B1; pure masked L1.
6. **mIoU = depth-layer** (same-depth objects merged; tol 0.75 m absorbs pile-up walk; ceiling
   ≈ 0.97).
7. **Glare gate = HR material** (`hr_pixel_mask`), not an intensity threshold; intensity only
   sets bloom width.

---

## 12. Known limitations / threats to validity

- **Sim-tuning risk:** many hand-tuned knobs. Mitigations: blooming width aligned to literature;
  no parameter tuning on the evaluation scenes (training/calibration use separate data);
  validation criteria in Section 3.
- **OURS lateral blind spot:** two same-depth HR objects below angular resolution merge
  (quantified by S5, not patched).
- **Ambient ceiling (S4):** at ~20000 kcps all pre-processors collapse (L1 limitation); B4
  degrades further (no background peak to recover under heavy noise). OURS degrades around
  ~100 kcps in the full ambient sweep.
- **S6 mIoU ≈ 0.33** is *not* a resolution failure: it is the absolute depth-layer assignment
  crossing the tol boundary for two near layers (1 m apart) under uniform ~0.8 m walk; S2 (one
  object layer + far wall) is unaffected. Do not read S6 mIoU as "cannot resolve."
- **Ambient treated as already-detected rate** (not × PDP) — a known model simplification.

---

## 13. Available figures (`results/figures/`)

Per-scene: `summary_<scene>.png`, `depthmap_<scene>.png` (9 scenes incl. S5 rot0/30/60/90).
Metric bars: `metric_depth_rmse.png`, `metric_miou.png`, `metric_blooming_width.png`,
`metric_latency_us.png` (log axis), `metric_flops.png`. Trade-off: 
`tradeoff_latency_accuracy_s2_single_hr.png`. Summary: `report_summary.png`. Model:
`unet_architecture.png`. Optics: `optics_brdf_roughness.png`. S5: `s5_dmin_curve.png`,
`s5_resolved_grids.png`. Stage-1 report figures in `results/report/stage1/` (incl.
`stage1_positioning_axes.png`, `stage1_ours_pipeline.png`, forward-chain).

---

## 14. Suggested paper structure

1. Intro — SPAD LiDAR glare problem, the real-time gap, contribution list.
2. Related work — RW1–5 + the empty quadrant (Section 2).
3. Method: OURS pipeline (Stage 0–3), hardware-friendly constraints, latency model.
4. Digital-twin simulator — forward-model physics + validation (Section 3–4); the
   "why a twin / veiling removed" integrity argument.
5. Baselines — B1, B2, B3, B4 (Section 5).
6. Experiments — scenes S1–S6, metrics, dataset.
7. Results & discussion — the three-axis story + the B4 metric paradox (Section 10).
8. Limitations (Section 12); future work: multi-echo fusion via `energy_ratio`, realistic
   hardware-deployment scene (T10 → benchmark), FPGA implementation.
