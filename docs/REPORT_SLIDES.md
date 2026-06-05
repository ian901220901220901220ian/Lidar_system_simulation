# PPT Script — Adaptive Glare Detection & Multi-Echo Filtering for 1D Line-Scan LiDAR

> **Progress report** deck (not a defense). 30 slides. Lean front matter (motivation + related
> work = 5 slides), heavier on simulation results & discussion. Each slide has **ON-SLIDE** text
> (English, what goes on the slide) and **NOTES** (speaker / explanation). `[FIG]` marks the figure.
> Stage-1 figures: `results/report/stage1/`. Benchmark figures: `results/figures/` (numbers to be
> regenerated after the B4 + ambient/beam/veil changes).
>
> Paper: *Adaptive Glare Detection and Multi-Echo Filtering Hardware Architecture for a 1D
> Line-Scan LiDAR Platform: A High-Fidelity Digital-Twin Validation.*

**Deck map (30):** Front matter (1–2) · Motivation & gap (3–7) · Digital twin (8–14) ·
Algorithms (15–19) · Dataset & training (20–23) · **Results & discussion (24–29)** · Next steps (30).

---

## FRONT MATTER (Slides 1–2)

### Slide 1 — Title
**ON-SLIDE**
- Adaptive Glare Detection & Multi-Echo Filtering for a 1D Line-Scan SPAD LiDAR
- A High-Fidelity Digital-Twin Validation — *Progress Report*
- [Name / advisor / lab / date]

**NOTES** — One line: "A hardware-reducible, single-pass glare-suppression pipeline that runs inside the histogram, validated on a physics-grade digital twin. This report: simulator + 5 algorithms + dataset are in place; final benchmark + FPGA pending."

---

### Slide 2 — Outline
**ON-SLIDE**
1. Motivation & the gap (related work)
2. The digital twin (forward model)
3. The five algorithms (incl. OURS)
4. Dataset & training (B4)
5. **Simulation results & discussion**
6. Status & next steps

**NOTES** — Signpost that the weight of this report is on the twin and the results, not on re-motivating the topic.

---

## PART 1 — Motivation & the Gap (Slides 3–7)

### Slide 3 — Problem & impact
**ON-SLIDE**
- SPAD direct-ToF LiDAR builds a per-pixel timing histogram
- High-reflectivity (HR) targets — signs, cones, retro-reflectors — flood the sensor
- Three coupled artifacts: **pile-up · blooming · veiling** → ghost points + buried background
- Safety-critical, and cheapest to fix on-sensor (μs), before the point cloud leaves the chip

**NOTES** — Compress old "problem" + "why it matters" into one. Show the artifact early.
`[FIG] results/report/stage1/stage1_twin_gt_vs_measured.png`

---

### Slide 4 — Related work & the dilemma
**ON-SLIDE** (table)
| Ref | Approach | Level | HR-glare? | Real-time on-sensor? |
|---|---|---|---|---|
| RW1 Tontini 2024 | Pile-up compensation | Timing | partial (single-target) | timing-level |
| RW2 Sun 2022 (Sensors) | DNN super-resolution | Post / off-sensor | no | no |
| RW3 Seo 2020 (VLSI) | Same SPAD/TDC HW | Hardware | different problem | yes (other task) |
| RW4 Man 2021 (ICCV) | Multi-echo downstream | Point cloud | downstream use | no |
| RW5 Pan 2025 | Point-cloud post-proc | Post | different goal | no |

- Two horns: **fast-but-blind** (strongest/CFAR) vs **accurate-but-slow** (post-processing)

**NOTES** — One sentence per row. Columns are chosen so the empty cell is obvious. We *reuse* RW1's physics to build the twin, but RW1 is not a glare method.

---

### Slide 5 — The gap & where OURS sits
**ON-SLIDE**
- **GAP: no hardware-level, single-pass, in-histogram correction of HR-object glare with background recall**
- Pile-up (RW1): timing/single-target · Learning/post (RW2,4,5): off-sensor, ms · Same HW (RW3): different problem
- 3 axes: accuracy under glare × latency × background recall → OURS fills the empty quadrant

**NOTES** — State the gap as one sentence; repeat it verbatim in the closing. The chart visually shows RW clustered away from the top-left real-time region.
`[FIG] results/report/stage1/stage1_positioning_axes.png`

---

### Slide 6 — Our approach & contributions
**ON-SLIDE**
- **OURS**: adaptive glare detection + multi-echo filtering, single-pass *inside the histogram*
- Recovers the background 2nd echo that strongest-echo throws away
- Hardware-reducible: add / compare / shift only — no float division, no sorting
- Contributions: (1) the digital-twin methodology, (2) OURS, (3) a fair 5-algorithm 3-axis benchmark

**NOTES** — This is the slide they remember. Keep it short; details come in Part 3.

---

### Slide 7 — Progress snapshot (this report)
**ON-SLIDE**
- ✅ Simulator / digital twin — full forward model + validation
- ✅ 5 algorithms (B1, B2, OURS, B3, B4) + unified interface, 60 unit tests pass
- ✅ Structured dataset generator (11 types) — 5000/1000/1000 generating
- 🔄 B4 redesigned to residual; full training on Colab in progress
- ⏳ Final benchmark regen · resolution sweeps · FPGA implementation

**NOTES** — Progress-report anchor: be explicit about done vs pending so the discussion of results is read in context.

---

## PART 2 — The Digital Twin (Slides 8–14)

### Slide 8 — Forward model overview
**ON-SLIDE**
- Scene → Geometry (raycast) → Optics → SPAD physics → Histogram → Ground Truth
- Every stage analytical/physical, seeded & reproducible
- Rich GT: depth, normal, object id, reflectivity, is_HR, mixed-pixel layers, is_glare/veil-affected
- Goal: a histogram a real SPAD would produce → all 5 algorithms tested on the *same* degraded data

**NOTES** — Credibility foundation: defends against "your results are a simulator artifact." GT richness is what enables per-region metrics (background recall, mixed-pixel RMSE).
`[FIG] results/report/stage1/stage1_forward_chain.png`

---

### Slide 9 — Scene & geometry
**ON-SLIDE**
- 1D line-scan, 128×128, narrow FOV (10°), background wall at 28 m
- Analytical raycasting: planes / boxes / disks (ellipse) / cylinders
- 4 sub-rays/pixel (2×2) → honest mixed-pixel edges (not faked)

**NOTES** — Analytical (not mesh Monte-Carlo) → fast + exact; sub-rays give real mixed-pixel edges at HR boundaries.

---

### Slide 10 — Optics: reflection & scattering
**ON-SLIDE**
- Received = (diffuse + specular) × geometric (1/R²)
- Diffuse: Lambertian (cos θ); Specular: Cook-Torrance microfacet (D·G·F)
- HR = strong specular → retro-reflective flood; *not* "single ρ × laser power"

**NOTES** — The angle-dependent specular lobe is why an HR sign blooms while a same-distance matte object does not.
`[FIG] results/report/stage1/stage1_optics_brdf.png`

---

### Slide 11 — SPAD physics: trigger probability & pile-up
**ON-SLIDE**
- Photon arrivals = inhomogeneous Poisson (not a linear photon sum)
- P(trigger at bin k) = λ_k · exp(−Σ_{j<k} λ_j Δt); Geiger: ≤ 1 trigger/pulse
- Non-paralyzable dead-time (20 ns): early bins win → counts inflated early, depleted late
- → **range walk**: the bright peak sits a fraction of a bin *before* the true range

**NOTES** — Merge trigger-prob + dead-time. The per-pixel histogram on the right shows the mechanism: HR peak biased early vs the clean far-wall single peak.
`[FIG] results/report/stage1/stage1_pileup_histogram.png`

---

### Slide 12 — Blooming & veiling layers
**ON-SLIDE**
- **Blooming**: bright source spreads laterally → same-depth halo (~6 px)
- **Veiling** (Xie 2025): thin faint outer ring of range-anomalous ghosts (5–18 m scatter)
- Injected in the **forward model** → every algorithm sees it (fair)
- Gated by HR material, not an intensity threshold

**NOTES** — Fairness point: degradation lives in the histogram, no private advantage. Veiling is the deliberate hard case separating geometric post-proc (B3) from in-histogram top-2 (OURS).
`[FIG] results/report/stage1/stage1_blooming_veiling.png`

---

### Slide 13 — Simulator validation (vs literature)
**ON-SLIDE**
- Mechanism: pile-up biases the HR peak early (Slide 11)
- Single-target walk stays **sub-bin across range** (bin = 37.5 cm); 28 m anchor ≈ −1 cm (Tontini 1–3 cm)
- Blooming lateral extent + degradation vs ambient also follow the literature trend
- → The twin *reproduces* documented physics, not self-referential

**NOTES** — Don't over-claim a flat 1–3 cm (bin = 37.5 cm makes that meaningless) or a smooth monotonic trend (the bounce is sub-bin quantization phase). Claim = *boundedness + far-field anchor + correct mechanism*. Blocks the self-fulfilling-prophecy critique.
`[FIG] results/report/stage1/stage1_validation_walk.png`

---

### Slide 14 — The twin in action
**ON-SLIDE**
- S2: 28 m wall + 5 m HR box
- GT vs measured (strongest echo) → ghost ring + buried background
- This is the exact failure OURS fixes in-histogram

**NOTES** — Transition into the algorithms: "here is the disease; next, the cures."
`[FIG] results/report/stage1/stage1_twin_gt_vs_measured.png`

---

## PART 3 — The Five Algorithms (Slides 15–19)

### Slide 15 — Algorithm suite & unified interface
**ON-SLIDE**
- 5 algorithms, one output contract: depth_map[H,W] (+ valid/glare flags, intensity)
- Pre-processing (histogram): B1, B2, OURS · Post-processing (multi-echo point cloud): B3, B4
- Each baseline closes a specific "why not just…" escape route

**NOTES** — Set up the comparison logic.

---

### Slide 16 — Floors: B1 strongest & B2 OS-CFAR
**ON-SLIDE**
- **B1**: CoM strongest echo — industrial floor, no glare defense → full ghost field
- **B2 OS-CFAR**: adaptive threshold + order statistics
- Key result: B2 *detects* the background in the halo 100%, but its single-target output discards it → **recall = 0 by design**
- Cost: sorting → ~16× latency, ~64× FLOPs vs B1, for zero gain

**NOTES** — B2 is the crucial strawman: adaptive thresholding alone is not the fix; the problem is echo *selection*, not detection.

---

### Slide 17 — OURS: Stage 0–3 in-histogram pipeline
**ON-SLIDE**
- Stage 0: robust per-pixel noise floor
- Stage 1: top-2 echo search in CoM domain (peak_1, peak_2)
- Stage 2: distance-adaptive saturation threshold I_sat (1/R² LUT via bit-shift)
- Stage 3: glare decision = cond_A (peak_1 saturated) ∧ cond_B (peak_2 real) ∧ cond_C (neighbor agrees) → recover background (peak_2)
- Single pass → depth + glare_flag

**NOTES** — Spatial correlation (cond_C) reuses the row already in flight → no extra latency.
`[FIG] results/report/stage1/stage1_ours_pipeline.png`

---

### Slide 18 — OURS is hardware-reducible (FPGA mapping)
**ON-SLIDE**
- No float division: averages = power-of-two bit-shifts; I_sat LUT = shifts
- No sorting: top-2 by running compare, fixed window
- Fixed-latency pipeline (~0.9 μs/pixel @ 100 MHz target)
- Mirrors the TDC_platform Verilog (CoM = weight_sum / window_cnt divider)

**NOTES** — Bridge to the FPGA phase; this is the "hardware architecture" in the title. Contrast with B2's sorter and B3/B4's MSAC/conv.

---

### Slide 19 — Ceilings: B3 UDF & B4 U-Net
**ON-SLIDE**
- **B3 UDF (geometric)**: multi-echo point cloud → MSAC background plane → occlusion rule recovers background; accuracy ceiling, ms-level
- **B4 mini U-Net (DL)**: multi-echo channels → residual depth correction; learning counterpart
- Both consume the multi-echo point cloud (the 2nd peak B1 discarded)

**NOTES** — B3/B4 define "how accurate can post-processing get." OURS' claim: approach this at floor latency.

---

## PART 4 — Dataset & Training (Slides 20–23)

### Slide 20 — Structured dataset: 11 scene types
**ON-SLIDE**
- 11 enforced types T0–T10: flat, single HR/normal, overlap pairs (partial), lateral stripe pairs, multi-object, open road
- Each type enforces its invariant (overlap = aligned columns + partial overlap; lateral = thin stripes + sub-pixel gaps)
- Shapes: box / disk (circle, ellipse) / cylinder; per-type folders + montages

**NOTES** — Structured, not random soup: every scene is explainable and a category is auditable at a glance.
`[FIG] data/dataset_structure.png`

---

### Slide 21 — Dataset generation pipeline
**ON-SLIDE**
- Forward model per scene → store histogram (superset) + rich GT (.npz)
- Multi-echo point cloud derived on the fly (not stored) → B1/B2/OURS and B3/B4 share one source
- Per-scene ambient varied (2000–5000 kcps) for generalization; benchmark stays fixed
- Split per type: **train / val / test = 5000 / 1000 / 1000** (test unseen)

**NOTES** — Per-type split guarantees every category in every split. Command in backup.

---

### Slide 22 — B4 input & the residual design
**ON-SLIDE**
- Input: top-3 echoes × (depth, intensity) = 6-channel grid; channel 0 = B1 strongest
- Grid CNN (mini U-Net), not PointNet: 128×128 line-scan grid → exploit spatial neighborhood
- **Residual**: predict the correction to B1 → depth = B1 + residual; clean/background → ≈ 0 (tanh)
- Fixes absolute-regression failure: blurred background + exploding ghost count

**NOTES** — Headline of the training stage: the net learns sparse glare corrections, not a full repaint.

---

### Slide 23 — B4 training setup
**ON-SLIDE**
- Model: 3-level mini U-Net, ~264K params
- Loss: masked L1 on residual (measurable-surface pixels); Adam, lr 1e-3, batch 16, ~60 epochs
- Trained on Colab (GPU); weights → local for inference (schema-compatible checkpoint)
- Self-contained `colab/` bundle: loaders + algorithms, no simulator needed

**NOTES** — Train-on-Colab / infer-on-local split; cached multi-echo input builder.

---

## PART 5 — Simulation Results & Discussion (Slides 24–29)

### Slide 24 — Evaluation setup & fairness
**ON-SLIDE**
- Scenes: S1 flat · S2 single-HR · S3 multi-object · S4 ambient sweep · S5 lateral d_min · S6 range ΔR
- Metrics: depth RMSE (all / mixed-pixel), **background recall**, depth-layer mIoU, latency (μs), FLOPs, blooming width
- **Fairness**: degradation injected in the forward model (all see it); scored on the *common-valid* pixels; latency by sequential-op count, not Python wall-clock

**NOTES** — Lead the results section with methodology — it pre-empts "the comparison is rigged." Each scene isolates one question; S5/S6 are the professor-requested resolution limits.

---

### Slide 25 — Qualitative results across scenes
**ON-SLIDE**
- Per-scene depth maps: GT vs B1 / B2 / OURS / B3 / B4
- S2 single-HR & S3 multi-object: OURS narrows blooming, recovers background; B1/B2 keep ghosts
- S5/S6: resolution-limit behavior

**NOTES** — The visual story before the numbers. Walk S2 (main) then S3; point at where OURS' red glare-flag recovers the background ring.
`[FIG] results/figures/depthmap_s2_single_hr.png` · `results/figures/depthmap_s3_multi_object.png`

---

### Slide 26 — OURS in action: background recall (unique)
**ON-SLIDE**
- Glare halo: B1/B2 report a near ghost; OURS flips to peak_2 → the true 28 m background
- Background recall is OURS-only (B1/B2 = 0 by design; B3 via geometry)
- The capability no floor-latency method had before

**NOTES** — This is the headline *result*, not just a feature. Show the glare_flag map + recovered-depth panel. Tie back to the Slide 5 gap.
`[FIG] results/figures/summary_s2_single_hr.png`

---

### Slide 27 — Latency–accuracy trade-off
**ON-SLIDE**
- Pareto front: OURS dominates the fast region (B1-class latency, near-ceiling accuracy)
- B2 pays the sorting cost (16× latency, 64× FLOPs) for no accuracy gain
- B3 most accurate but ms-level off-sensor; B4 in between
- Quantitative restatement of the Slide 5 positioning

**NOTES** — Close the loop: the opening positioning claim is now measured. Latency: B1≈OURS ~1.3e4 μs (op-count model), B2 2.1e5, B3 6.9e4.
`[FIG] results/figures/tradeoff_latency_accuracy_s2_single_hr.png` · `results/figures/metric_latency_us.png`

---

### Slide 28 — Quantitative results (provisional)
**ON-SLIDE**
- Under glare (depth RMSE): **B3 < OURS < B2 ≈ B1**
- OURS reaches near-ceiling accuracy at floor latency; mIoU & recall consistent
- B4 (residual) — pending full training
- ⚠️ Numbers to be regenerated after ambient/beam/veil + B4 changes (one `runner --all` + `report`)

**NOTES** — Be explicit that the table is provisional; do not present stale numbers as final. Show the structure of the story, fill exact figures after regen.
`[FIG] results/figures/metric_depth_rmse.png` · `results/figures/metric_miou.png`

---

### Slide 29 — Discussion: findings, limitations, risks
**ON-SLIDE**
- Findings: echo *selection* (not detection) is the lever; a single in-histogram pass recovers most of the post-processing gain
- Limitations: OURS↔B3 gap remains (B3 = geometric ceiling); OURS top-2 can't clear 3-echo veil (B3's territory); lateral d_min set by angular resolution
- Risk & mitigation: many hand-tuned knobs → tuned on probes, **not** on the eval scenes; degradation anchored to literature
- Open: tighten OURS vs accept B3 as ceiling; B4 generalization

**NOTES** — A progress report earns trust by naming its blind spots. This slide is where critical thinking shows; invite advisor input on OURS-vs-B3.

---

## CLOSING (Slide 30)

### Slide 30 — Status & next steps
**ON-SLIDE**
- Done: digital twin · 5 algorithms · structured dataset · B4 residual redesign
- Next: finish B4 training → regenerate final benchmark → full S5/S6 resolution sweeps → FPGA implementation
- Restate the gap: *no prior work does hardware-level, in-histogram HR-glare correction with background recall — OURS does, at floor latency.*

**NOTES** — End on the gap sentence from Slide 5, now backed by the whole report, plus a concrete roadmap.
