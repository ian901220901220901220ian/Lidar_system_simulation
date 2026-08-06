"""Simulated twin of the 2026-08 bench setup, for the fig5-10 calibration.

A standalone config profile so the calibration never perturbs the S1-S6 benchmark
environment: 32x32 SPAD, the bench's narrow FOV, the 4.547 m screen, and the
5.1 x 10.86 cm target at 3.0 m in each of the three measured materials.

The angular scale is *derived*, not taken from the spec sheet. The matte-black target
shows no vertical spread in the capture, so its 19-row footprint is its true angular
height; combined with its physical height and range that pins the IFOV at 1.905 mrad,
which independently predicts an 8.92-column width against the 9.17 columns of the
hand-drawn ground-truth box. (The workbook's 21.9 x 18.3 deg is inconsistent with the
target's known size at its measured range by ~6x and is not used -- see the
calibration log.)
"""

from __future__ import annotations

import numpy as np

from config import OPTICS_CONFIG, SYSTEM_CONFIG
from simulator.scene import Background, Scene, make_box

# --- Bench geometry (hardware_calibration/三代雷射數據.xlsx + decoded captures) ------
GRID_N = 32
BIN_M = 0.375                 # 2.5 ns TDC period
OBJ_BIN, BG_BIN = 8, 12
OBJ_DIST_M = OBJ_BIN * BIN_M  # 3.0 m
BG_DIST_M = 4.547             # measured screen distance
OBJ_W_M, OBJ_H_M = 0.051, 0.1086
OBJ_ROWS = 19.0               # measured vertical footprint (black target)
IFOV_RAD = OBJ_H_M / OBJ_DIST_M / OBJ_ROWS          # 1.905 mrad / pixel
FOV_DEG = float(np.degrees(IFOV_RAD * GRID_N))      # 3.49 deg across the array

# Target placement, in grid cells (0-indexed), measured from the captures.
OBJ_CENTRE_COL = 12.45
OBJ_CENTRE_ROW = (OBJ_ROWS - 1) / 2.0               # runs from the top edge downward

# --- Materials -----------------------------------------------------------------------
# Pinned by the measured per-target count ratio black : white : HR = 1 : 4 : 12.
# The "matte black" target came out at rho ~ 0.17 -- dark grey, not optically black --
# which is what lets it out-return the screen and bloom at all. White and the retro
# sheeting keep their reference values; the ratio is what the measurement constrains.
MATERIALS = {
    "black": dict(rho_specular=0.02, rho_diffuse=0.15, roughness=0.60),
    "white": dict(rho_specular=0.03, rho_diffuse=0.80, roughness=0.50),
    "HR": dict(rho_specular=0.04, rho_diffuse=0.25, roughness=0.05, rho_retro=8.0),
}
WALL = dict(rho_specular=0.0, rho_diffuse=0.60, roughness=0.50)   # white projection screen

# Bench photometry. The capture gave count RATIOS only -- no absolute counts, no
# N_pulses, no ambient measurement -- so the overall gain is a rig nuisance parameter
# fitted alongside the material ratio, and deliberately NOT carried to SYSTEM_CONFIG
# (whose optics_constant is anchored to the 28 m wall / Tontini walk instead).
RIG_OPTICS_CONSTANT = 0.0015   # absorbs the bench's unknown laser power x N_pulses
RIG_AMBIENT_KCPS = 200.0       # indoor bulb through a narrow 940 nm filter; assumed, not fitted


def rig_config(**overrides) -> dict:
    """SYSTEM_CONFIG with the bench's resolution / FOV / range substituted in."""
    cfg = dict(SYSTEM_CONFIG)
    T = 32                                    # 12.0 m unambiguous range, covers the screen
    cfg.update({
        "H": GRID_N, "W": GRID_N, "T": T,
        "fov_x_deg": FOV_DEG, "fov_y_deg": FOV_DEG,
        "max_range_m": T * BIN_M,
        "background_z_m": BG_DIST_M,
        "ambient_kcps": RIG_AMBIENT_KCPS,
        "bloom_threshold_photons": 0.0,     # single fixed PSF, no gate (see CALIBRATION_LOG)
    })
    cfg.update(overrides)
    return cfg


def rig_optics(**overrides) -> dict:
    cfg = dict(OPTICS_CONFIG)
    cfg["optics_constant"] = RIG_OPTICS_CONSTANT
    cfg.update(overrides)
    return cfg


def target_counts(config=None, optics=None, seed: int = 42) -> dict:
    """Per-target centre-of-mass count, the quantity the bench reports alongside depth."""
    from algorithms.base import sliding_window_sum
    from simulator.histogram import Simulator

    cfg = config or rig_config()
    interior = (slice(2, 17), slice(9, 16))    # inside the target, clear of the halo edges
    out = {}
    for m in MATERIALS:
        res = Simulator(cfg, optics or rig_optics()).run(
            rig_scene(m, cfg), rng=np.random.RandomState(seed))
        s = sliding_window_sum(res.histogram.astype(float), 5)
        out[m] = float(s[interior].max(axis=-1).mean())
    return out


def rig_scene(material: str, config=None) -> Scene:
    """The bench scene: screen at 4.547 m + the target at 3.0 m in one material."""
    if material not in MATERIALS:
        raise KeyError(f"unknown material {material!r}; have {sorted(MATERIALS)}")
    cfg = config or rig_config()
    sc = Scene(name=f"rig_{material}",
               background=Background(z_m=cfg["background_z_m"], **WALL))

    # Grid cell -> metres at the target range (row 0 is the top of the frame, +Y is up).
    centre = (GRID_N - 1) / 2.0
    ox = (OBJ_CENTRE_COL - centre) * IFOV_RAD * OBJ_DIST_M
    oy = -(OBJ_CENTRE_ROW - centre) * IFOV_RAD * OBJ_DIST_M
    sc.add(make_box(1, center=[ox, oy, OBJ_DIST_M],
                    size_xyz=[OBJ_W_M, OBJ_H_M, 0.02],
                    name=f"target_{material}", **MATERIALS[material]))
    return sc


def render_depth_bins(material: str, config=None, optics=None, seed: int = 42):
    """Run the forward model and read out depth the way the bench hardware does.

    The prototype's TDC emits a centre-of-mass echo, which is exactly what B1 extracts,
    so B1 on the simulated histogram is the like-for-like counterpart of the captured
    depth map. Quantised to integer bins to match the capture's readout.
    """
    from algorithms.b1_strongest import B1StrongestEcho
    from simulator.histogram import Simulator

    cfg = config or rig_config()
    sim = Simulator(cfg, optics or rig_optics())
    res = sim.run(rig_scene(material, cfg), rng=np.random.RandomState(seed))
    depth_m = B1StrongestEcho().process_frame(res.histogram).depth_map
    bins = np.clip(np.round(depth_m / BIN_M), 0, 25).astype(int)
    return bins, np.ones_like(bins, dtype=bool), res


if __name__ == "__main__":
    print(f"IFOV      {IFOV_RAD*1e3:.3f} mrad/px   FOV {FOV_DEG:.3f} deg over {GRID_N} px")
    print(f"target    {OBJ_W_M*100:.1f} x {OBJ_H_M*100:.2f} cm at {OBJ_DIST_M:.3f} m "
          f"-> {OBJ_W_M/OBJ_DIST_M/IFOV_RAD:.2f} x {OBJ_H_M/OBJ_DIST_M/IFOV_RAD:.1f} px")
    print(f"screen    {BG_DIST_M:.3f} m -> bin {BG_DIST_M/BIN_M:.2f}")
    for m in MATERIALS:
        print(f"\n--- {m}")
        print(rig_scene(m).summary())
