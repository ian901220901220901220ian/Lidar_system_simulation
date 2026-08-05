# -*- coding: utf-8 -*-
"""Figure 5-10: bench capture vs digital twin, before and after PSF calibration.

Three targets of identical geometry (5.1 x 10.86 cm at 3.0 m, matte black / white /
retroreflective) against a screen at 4.547 m, measured on the 32x32 prototype. Each
target's depth footprint spreads sideways well past its true outline; how far it spreads
is what the calibration has to reproduce.

Calibration (one knob at a time, see docs/CALIBRATION_LOG.md):
  1. blooming gate: HR-material -> none. The matte-black target blooms too, so a
     material gate (a cliff at rho = 0.7) cannot be right.
  2. a single fixed Gaussian PSF replaces the intensity-tiered shells; the halo widens
     with brightness on its own, because more of the PSF wing clears the screen's echo.
  3. psf_sigma_x fitted on the white target; psf_sigma_y on black + white.

The retro target is held out of the horizontal fit, so its halo is a prediction.

    python -m plots.fig5_10_sim_vs_real
"""

import os

import numpy as np
from matplotlib.patches import Rectangle

from plots.ch5_style import C, plt, set_ch5_style
from tools.bloom_metrics import bloom_extents, object_mask
from tools.load_real_depth_image import load_depth_image
from tools.real_rig import render_depth_bins, rig_config
from tools.show_real_bloom import BG_BIN, MATERIALS, OBJ_BIN, scene_geometry

# Calibrated PSF, in the bench rig's pixels (1.906 mrad each).
CAL = dict(psf_sigma_x_px=3.5, psf_sigma_y_px=0.5, bloom_threshold_photons=0.0)
V1 = dict(psf_sigma_x_px=1.5, psf_sigma_y_px=0.0, bloom_material_gate=True)
LABELS = {"black": "matte black", "white": "white", "HR": "retroreflective"}
BIN_LO, BIN_HI = 5, 14


def collect() -> dict:
    """Real capture plus the twin rendered before and after calibration."""
    _, fp = scene_geometry()
    out = {"footprint": fp, "rows": {}}
    sources = [
        ("Measured", lambda m: (lambda r: (r["bins"], r["valid"]))(
            load_depth_image(f"hardware_calibration/{m}_with_bk.png"))),
        ("Twin, before", lambda m: render_depth_bins(m, rig_config(**V1))[:2]),
        ("Twin, after", lambda m: render_depth_bins(m, rig_config(**CAL))[:2]),
    ]
    for title, fn in sources:
        row = {}
        for mat, _ in MATERIALS:
            bins, valid = fn(mat)
            row[mat] = {"bins": bins, "valid": valid,
                        "bloom": bloom_extents(bins, valid, fp, OBJ_BIN, BG_BIN)}
        out["rows"][title] = row
    return out


def _maps(data, out_png):
    fp = data["footprint"]
    titles = list(data["rows"])
    fig, axes = plt.subplots(3, 3, figsize=(15.5, 15.0))
    for r, title in enumerate(titles):
        for c, (mat, _) in enumerate(MATERIALS):
            ax = axes[r, c]
            d = data["rows"][title][mat]
            b = np.where(d["valid"], d["bins"], np.nan).astype(float)
            im = ax.imshow(b, cmap="viridis", vmin=BIN_LO, vmax=BIN_HI,
                           interpolation="nearest")
            m = object_mask(d["bins"], d["valid"], OBJ_BIN, BG_BIN)
            ax.contour(m.astype(float), levels=[0.5], colors=[C["glare"]], linewidths=3.0)
            ax.add_patch(Rectangle((fp.col0 - 0.5, fp.row0 - 0.5), fp.width, fp.height + 1,
                                   fill=False, ec="white", lw=2.6, ls="--"))
            ax.set_xticks([]); ax.set_yticks([])
            if r == 0:
                ax.set_title(LABELS[mat], pad=12)
            if c == 0:
                ax.set_ylabel(title, labelpad=14)
            bl = d["bloom"]
            ax.text(0.5, -0.07, f"halo  x {bl['halo_x_px']:.1f} px   y {bl['halo_y_px']:.0f} px",
                    transform=ax.transAxes, ha="center", va="top", fontsize=18)
    cb = fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.55, pad=0.02, location="right")
    cb.set_label("TDC bin  (0.375 m)")
    fig.suptitle("Depth footprint spread: bench capture vs digital twin", y=0.935)
    fig.text(0.5, 0.055, "dashed white = true target outline    orange = depth claimed by the target",
             ha="center", fontsize=19)
    fig.savefig(out_png, bbox_inches="tight")
    fig.savefig(out_png[:-4] + ".pdf", bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out_png}")


def _bars(data, out_png):
    titles = list(data["rows"])
    mats = [m for m, _ in MATERIALS]
    colours = [C["truth"], C["glare"], C["filtered"]]
    fig, axes = plt.subplots(1, 2, figsize=(16.5, 6.4))
    for ax, key, name in zip(axes, ["halo_x_px", "halo_y_px"],
                             ["Horizontal halo (px per side)", "Vertical halo (px)"]):
        x = np.arange(len(mats)); w = 0.27
        for k, title in enumerate(titles):
            vals = [data["rows"][title][m]["bloom"][key] for m in mats]
            ax.bar(x + (k - 1) * w, vals, w, label=title, color=colours[k],
                   edgecolor="black", linewidth=1.2)
        ax.set_xticks(x); ax.set_xticklabels([LABELS[m] for m in mats])
        ax.set_title(name); ax.axhline(0, color="black", lw=1.4)
        ax.grid(axis="x", alpha=0)
    axes[0].set_ylim(-1.5, 13.0)
    axes[0].legend(frameon=True, loc="upper left")
    # The retro target's measured halo runs into the dead columns, so it is a lower bound;
    # it is also the point held out of the horizontal fit, making it a genuine prediction.
    axes[0].annotate("", xy=(2 - w, 9.6), xytext=(2 - w, 8.2),
                     arrowprops=dict(arrowstyle="->", lw=2.4, color="black"))
    axes[0].text(1.62, 9.9, "measured value is a\nlower bound (clipped);\nheld out of the fit",
                 fontsize=16, ha="center", va="bottom")
    fig.suptitle("Halo size before and after calibration", y=1.02)
    fig.tight_layout()
    fig.savefig(out_png, bbox_inches="tight")
    fig.savefig(out_png[:-4] + ".pdf", bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out_png}")


def main() -> None:
    set_ch5_style()
    data = collect()
    figs = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "figures"))
    os.makedirs(figs, exist_ok=True)
    _maps(data, os.path.join(figs, "fig5-10_sim_vs_real.png"))
    _bars(data, os.path.join(figs, "fig5-10b_halo_calibration.png"))

    print(f"\n{'':>14}" + "".join(f"{LABELS[m]:>18}" for m, _ in MATERIALS))
    for key in ["halo_x_px", "halo_y_px"]:
        print(f"  {key}")
        for title in data["rows"]:
            vals = "".join(f"{data['rows'][title][m]['bloom'][key]:>18.2f}"
                           for m, _ in MATERIALS)
            print(f"{title:>14}{vals}")


if __name__ == "__main__":
    main()
