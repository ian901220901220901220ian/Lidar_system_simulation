"""Decode the three archived captures and measure how far each material's halo spreads.

Produces the evidence panel for the fig5-10 calibration: real depth grid, the object's
true footprint from its physical size, and the measured halo per material.

    python -m tools.show_real_bloom
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

from tools.bloom_metrics import Footprint, bloom_extents, object_mask, summarise
from tools.load_real_depth_image import BIN_WIDTH_M, CLIM_BINS, load_depth_image

# --- Measured scene (hardware_calibration/三代雷射數據.xlsx) --------------------------
OBJ_BIN, BG_BIN = 8, 12                 # object / background, in TDC bins
OBJ_W_M, OBJ_H_M = 0.051, 0.1086        # target 5.1 cm x 10.86 cm
OBJ_ROWS = 19.0                         # its vertical footprint, in SPAD pixels
OBJ_CENTRE_COL = 12.45                  # measured from the black capture
DIST_M = OBJ_BIN * BIN_WIDTH_M          # 3.0 m
MATERIALS = [("black", "black_with_bk"), ("white", "white_with_bk"), ("HR", "HR_with_bk")]


def scene_geometry() -> tuple[float, Footprint]:
    """Per-pixel IFOV and the object's true grid footprint.

    The IFOV is pinned by the one clean measurement available: the matte-black target
    shows no vertical spread, so its 19-row footprint is its true angular height.
    """
    ifov = OBJ_H_M / DIST_M / OBJ_ROWS
    w_px = OBJ_W_M / DIST_M / ifov
    fp = Footprint(OBJ_CENTRE_COL - w_px / 2, OBJ_CENTRE_COL + w_px / 2, 0.0, OBJ_ROWS - 1)
    return ifov, fp


def measure_all(capture_dir: Path = Path("hardware_calibration")) -> dict:
    ifov, fp = scene_geometry()
    out = {"ifov_rad": ifov, "footprint": fp, "materials": {}}
    for label, stem in MATERIALS:
        res = load_depth_image(capture_dir / f"{stem}.png")
        res["bloom"] = bloom_extents(res["bins"], res["valid"], fp, OBJ_BIN, BG_BIN)
        out["materials"][label] = res
    return out


def main() -> None:
    data = measure_all()
    ifov, fp = data["ifov_rad"], data["footprint"]

    print(f"object {OBJ_W_M*100:.1f} x {OBJ_H_M*100:.2f} cm at {DIST_M:.3f} m "
          f"({OBJ_BIN} bins); wall at {BG_BIN * BIN_WIDTH_M:.3f} m")
    print(f"IFOV  = {ifov*1e3:.3f} mrad/px  ->  FOV = {np.degrees(ifov*32):.2f} deg over 32 px")
    print(f"true footprint = {fp.width:.2f} cols x {fp.height+1:.0f} rows "
          f"(cols {fp.col0:.2f}..{fp.col1:.2f})\n")
    for label in data["materials"]:
        print(summarise(label, data["materials"][label]["bloom"]))

    fig, axes = plt.subplots(1, 3, figsize=(14.5, 5.4))
    for ax, (label, _) in zip(axes, MATERIALS):
        res = data["materials"][label]
        b = np.where(res["valid"], res["bins"], np.nan).astype(float)
        im = ax.imshow(b, cmap="jet", vmin=CLIM_BINS[0], vmax=CLIM_BINS[1],
                       interpolation="nearest")
        m = object_mask(res["bins"], res["valid"], OBJ_BIN, BG_BIN)
        ax.contour(m.astype(float), levels=[0.5], colors="k", linewidths=1.4)
        ax.add_patch(Rectangle((fp.col0 - 0.5, fp.row0 - 0.5), fp.width, fp.height + 1,
                               fill=False, ec="red", lw=2.4))
        bl = res["bloom"]
        ax.set_title(f"{label}\nhalo x = {bl['halo_x_px']:.2f} px/side, "
                     f"y = {bl['halo_y_px']:.1f} px", fontsize=12)
        ax.set_xticks([0, 8, 16, 24, 31]); ax.set_yticks([0, 8, 16, 24, 31])
        plt.colorbar(im, ax=ax, fraction=0.046, label="TDC bin")
    fig.suptitle("Real capture @ 3.0 m -- red = true footprint, black = depth claimed by object",
                 fontsize=13)
    fig.tight_layout()
    out = Path("results/debug/real_calibration/real_bloom_measured.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=140)
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
