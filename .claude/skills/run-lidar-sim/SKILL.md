---
name: run-lidar-sim
description: Build, run, test, and screenshot the SPAD LiDAR glare-detection simulation (Python). Use when asked to run/simulate/drive the LiDAR simulator, render a scene, compare OURS vs B1, generate the dataset, or take a screenshot of the forward model.
---

# Run: SPAD LiDAR glare simulation

Headless Python project: a SPAD line-scan LiDAR forward model (scene -> geometry ->
optics -> SPAD histogram) plus depth algorithms (B1 strongest-echo, OURS adaptive
glare). There is **no GUI/server** — it is driven by Python scripts; matplotlib uses
the `Agg` backend and **saves PNGs** (the "screenshots") under `results/`.

Environment here is **Windows + PowerShell** (not Linux). All paths below are relative
to the repo root (the directory containing `config.py`). The driver lives at
`.claude/skills/run-lidar-sim/driver.py`.

## Prerequisites

Python 3.10+ with these packages (install once):

```powershell
python -m pip install numpy scipy matplotlib pytest
```

No build/compile step (pure Python). `config.py` runs a consistency `assert` at import.

## Run (agent path) — the driver

End-to-end smoke: builds scenes, runs the full forward model, runs B1 + OURS, prints
key numbers, asserts invariants, and saves a 4-panel comparison PNG. Run from repo root:

```powershell
python .claude\skills\run-lidar-sim\driver.py
```

Exit code 0 = all checks passed. The "screenshot" is written to
`results\debug\verify\driver_smoke.png` (S2 sensor intensity | B1 depth | OURS depth |
GT). Expected console tail: `[driver] ALL PASS (7/7)`, with `OURS halo RMSE < B1 halo RMSE`.

## Run — per-module checkpoints (each saves a figure)

Every simulator/algorithm module has a `__main__` checkpoint that runs a representative
scene and saves a PNG to `results\debug\<module>\`. All verified to run:

```powershell
python -m simulator.geometry        # raycasting -> debug_geometry_depth.png
python -m simulator.optics          # reflection model + Beckmann angle sweep
python -m simulator.spad_model      # histograms + persistent walk-error diagnostic
python -m simulator.ground_truth    # GT maps (depth/object_id/mixed/glare)
python -m simulator.histogram       # full Simulator pipeline overview
python -m simulator.scenes          # S1-S6 GT montage + top-down schematic (results\figures\)
python -m algorithms.ours           # OURS vs B1 on S2 -> results\debug\ours\
python -m tools.verify_figures      # OURS(7) + B1(7) mechanism checks, PASS-annotated
```

## Dataset (cached realistic scenes)

Generate/cache scenes so verification/eval don't re-generate. Each scene is a compressed
`.npz` (histogram + GT, ~1.4 MB) under `data\` (gitignored); a `manifest.json` holds the
train/val/test split.

```powershell
python -m training.dataset --num_scenes 24 --preview   # generate + montage
python -m training.dataset --inspect 0                 # describe one scene + save a figure
```

`.npz` is **not double-clickable**; inspect via `--inspect` or `np.load("data/scene_00000.npz")`.

## Direct invocation (import and run internal code)

```python
# from the repo root
from config import SYSTEM_CONFIG, OPTICS_CONFIG
from simulator.histogram import Simulator
from simulator.scenes import s2_single_hr
res = Simulator(SYSTEM_CONFIG, OPTICS_CONFIG).run(s2_single_hr(SYSTEM_CONFIG), with_ground_truth=True)
res.histogram        # (128,128,80) int32 ToF histogram
res.ground_truth     # GroundTruth dataclass
```

## Test

```powershell
python -m pytest tests/ -q      # 44 tests; expect "44 passed"
python -m pytest tests/test_ours.py -v   # list OURS mechanism checks
```

## Gotchas (battle scars)

- **`python -c "..."` in PowerShell mangles inner double quotes** (you get `SyntaxError:
  '(' was never closed`). Use a temp `.py` file or run a module's `__main__` instead.
- **Scene objects are sized by target pixel width** (`scenes._size_for_px`, ~30px), because
  the FOV is narrow (10 deg total). A hardcoded `0.5m` box **fills the whole frame** and
  leaves no background — always use the `simulator.scenes` builders, not literal boxes.
- **Centered objects need a sub-pixel offset** (`_grid_break_offset_m`) or their edges land
  exactly on pixel boundaries and produce **0 mixed pixels** (an alignment artifact).
- **walk error grows with proximity**: near HR objects pile up heavily (large negative
  walk) — that is correct physics, not a bug. Calibration target is the 28m background (~-3cm).
- **Line-scan: no vertical blooming** (`psf_sigma_y_px=0`). Apparent vertical "ghosts" are
  geometric mixed pixels, not bloom. The concentric rings in old wide-FOV depth maps were
  background `15/cos(theta)` geometry + bin quantization, not blooming.
- **All `.py` is English by project rule**; docs/`.md` are Chinese.
- **git is not on PATH** in pre-existing shells here — use `& "C:\Program Files\Git\cmd\git.exe"`
  or open a fresh terminal.

## Troubleshooting

- `ModuleNotFoundError: config / simulator` -> run from the **repo root** (for `python -m`).
  `driver.py` adds the root to `sys.path` itself, so it works from anywhere.
- `No module named matplotlib/scipy/pytest` -> run the Prerequisites `pip install`.
- Figures look blank/missing -> matplotlib backend must be `Agg` (the scripts set it);
  check the printed `saved ... -> ...` path under `results\`.
