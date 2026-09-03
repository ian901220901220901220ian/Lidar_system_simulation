# -*- coding: utf-8 -*-
"""Figure 5-10: bench capture vs digital twin, before and after PSF calibration.

Three targets of identical geometry (5.1 x 10.86 cm at 2.889 m, matte black / white /
retroreflective) against a screen at 4.547 m, measured on the 32x32 prototype. The depth
read-out quantises 2.889 m to 8 bins ~ 3.0 m at the 0.375 m step, so both numbers are
correct and refer to different things (CALIBRATION_LOG appendix A). Each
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
from tools.real_bench import render_depth_bins, bench_config
from tools.show_real_bloom import BG_BIN, MATERIALS, OBJ_BIN, scene_geometry

LABELS = {"black": "matte black", "white": "white", "HR": "retroreflective"}
BIN_LO, BIN_HI = 5, 14


def collect() -> dict:
    """Real capture plus the twin rendered before and after calibration."""
    import tools.real_bench as rr

    _, fp = scene_geometry()
    out = {"footprint": fp, "rows": {}}

    def record(title, get_bins):
        row = {}
        for mat, _ in MATERIALS:
            bins, valid = get_bins(mat)
            bl = bloom_extents(bins, valid, fp, OBJ_BIN, BG_BIN)
            # Per-side extents. halo_x_px is their mean, and the two sides differ (the
            # white target reaches 4.5 px left and 8.6 px right); the retro target's right
            # side stops exactly at the dead columns, so that side is a LOWER BOUND.
            #
            # Convention matters here. halo_x_px = (occupied_width - true_width)/2 measures
            # to the OUTER PIXEL EDGE, so the per-side values must too (left_col - 0.5,
            # right_col + 0.5) or they will not average back to it. Measuring to pixel
            # CENTRES instead gives values 0.5 px smaller -- that is where the 6.0 / 9.1
            # pair recorded for the retro target in CALIBRATION_LOG comes from, and both
            # conventions are printed below so the two can never be confused again.
            bl["halo_left_px"] = fp.col0 - (bl["left_col"] - 0.5)
            bl["halo_right_px"] = (bl["right_col"] + 0.5) - fp.col1
            bl["halo_left_centre_px"] = fp.col0 - bl["left_col"]
            bl["halo_right_centre_px"] = bl["right_col"] - fp.col1
            dead = np.where(~valid.any(axis=0))[0]
            bl["right_is_bound"] = bool(np.any(dead == bl["right_col"] + 1))
            bl["left_is_bound"] = bool(np.any(dead == bl["left_col"] - 1))
            row[mat] = {"bins": bins, "valid": valid, "bloom": bl}
        out["rows"][title] = row

    record("Measured", lambda m: (lambda r: (r["bins"], r["valid"]))(
        load_depth_image(f"hardware_calibration/{m}_with_bk.png")))
    with rr.pre_calibration() as (cfg_v1, opt_v1):
        record("Twin, before", lambda m: render_depth_bins(m, cfg_v1, opt_v1)[:2])
    record("Twin, after", lambda m: render_depth_bins(m, bench_config())[:2])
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
    fig.suptitle("Depth footprint spread: bench capture vs digital twin\n"
                 "target at 2.889 m (read out as 8 bins $\\approx$ 3.0 m; step 0.375 m), "
                 "screen at 4.547 m", y=0.945)
    fig.text(0.5, 0.055, "dashed white = true target outline    orange = depth claimed by the target",
             ha="center", fontsize=19)
    fig.savefig(out_png, bbox_inches="tight")
    fig.savefig(out_png[:-4] + ".pdf", bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out_png}")


def _bars(data, out_png):
    """Hold-out check: black and white set the PSF width, the retro target tests it.

    Only two bars per material -- measurement against the CALIBRATED twin. The
    before/after story is already carried by the three rows of fig 5-10; what this figure
    has to isolate is which points were fitted and which one was not.
    """
    mats = [m for m, _ in MATERIALS]
    meas = [data["rows"]["Measured"][m]["bloom"] for m in mats]
    twin = [data["rows"]["Twin, after"][m]["bloom"] for m in mats]

    x = np.arange(len(mats))
    w = 0.34
    fig, ax = plt.subplots(figsize=(12.5, 7.4))

    for i, (m, bl) in enumerate(zip(mats, meas)):
        held = (m == "HR")
        ax.bar(i - w / 2, bl["halo_x_px"], w, color=C["truth"],
               hatch="//" if held else "", edgecolor="white" if held else "black",
               linewidth=1.4, label="Measured" if i == 0 else None, zorder=3)
        # the two sides differ, so show the range rather than implying a single number
        lo, hi = bl["halo_left_px"], bl["halo_right_px"]
        lo, hi = min(lo, hi), max(lo, hi)
        # purple, not black: the lower cap falls INSIDE the (black) measured bar and would
        # otherwise be invisible, while the upper cap sits on the white background
        ax.errorbar(i - w / 2, bl["halo_x_px"],
                    yerr=[[bl["halo_x_px"] - lo], [hi - bl["halo_x_px"]]],
                    fmt="none", ecolor=C["aux"], elinewidth=3.0, capsize=9, capthick=3.0,
                    zorder=5)
        if bl["right_is_bound"] or bl["left_is_bound"]:
            ax.annotate("", xy=(i - w / 2, hi + 1.15), xytext=(i - w / 2, hi + 0.1),
                        arrowprops=dict(arrowstyle="-|>", lw=3.0, color=C["aux"]),
                        zorder=5)

    for i, (m, bl) in enumerate(zip(mats, twin)):
        held = (m == "HR")
        ax.bar(i + w / 2, bl["halo_x_px"], w, color=C["glare"],
               hatch="//" if held else "", edgecolor="white" if held else "black",
               linewidth=1.4, label="Calibrated twin" if i == 0 else None, zorder=3)

    ax.axvspan(1.5, 2.5, color=C["filtered"], alpha=0.12, zorder=0)
    ax.text(2.0, 12.5, "HR was NOT part of the fit",
            ha="center", va="bottom", fontsize=17, color=C["filtered"])

    ax.set_xticks(x)
    ax.set_xticklabels([f"{LABELS[m]}\n{'★ hold-out prediction' if m == 'HR' else 'fitted'}"
                        for m in mats])
    ax.set_ylabel("Horizontal halo (px per side)")
    ax.set_title("PSF width is fitted on two targets and predicted on the third",
                 pad=14)
    ax.set_ylim(0, 14.0)
    ax.grid(axis="x", alpha=0)
    ax.legend(frameon=True, loc="upper left")
    ax.annotate("right side runs into\ndead columns 27-28:\na lower bound",
                xy=(2 - w / 2, meas[2]["halo_right_px"] + 1.3), xytext=(1.02, 11.6),
                fontsize=16, ha="center",
                arrowprops=dict(arrowstyle="->", lw=2.2, color="black"))
    fig.text(0.5, -0.04, "purple bars = the two sides of the halo (they are not symmetric); "
             "bar height = their mean, the quantity the fit uses",
             ha="center", fontsize=16)

    fig.savefig(out_png, bbox_inches="tight")
    fig.savefig(out_png[:-4] + ".pdf", bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out_png}")


# Fixed bench observations this figure must reproduce (docs/CALIBRATION_LOG.md).
# If the script stops matching them, the calibration has drifted -- do NOT hand-write them.
EXPECTED = {
    ("Measured", "black", "halo_x_px"): 1.54,
    ("Measured", "white", "halo_x_px"): 6.54,
    ("Twin, after", "black", "halo_x_px"): 1.54,
    ("Twin, after", "white", "halo_x_px"): 6.54,
    ("Twin, after", "HR", "halo_x_px"): 9.04,      # the held-out prediction
    # The retro target's measured spread, to pixel CENTRES -- the convention the
    # 6.0 / >=9.1 pair in CALIBRATION_LOG was recorded in (see collect()).
    ("Measured", "HR", "halo_left_centre_px"): 6.0,
    ("Measured", "HR", "halo_right_centre_px"): 9.1,   # lower bound (dead columns)
}
EXPECTED_COUNT_RATIO = (1.0, 4.0, 12.0)


def verify(data, tol=0.15):
    """Check the computed values against the recorded bench observations."""
    from tools.real_bench import target_counts

    bad = []
    for (row, mat, key), want in EXPECTED.items():
        got = data["rows"][row][mat]["bloom"][key]
        ok = abs(got - want) <= tol
        print(f"  {'OK ' if ok else 'BAD'}  {row:<13} {LABELS[mat]:<17} {key:<15} "
              f"got {got:6.2f}  expected {want:6.2f}")
        if not ok:
            bad.append((row, mat, key, got, want))

    counts = target_counts()
    base = counts["black"]
    ratio = tuple(round(counts[m] / base, 1) for m, _ in MATERIALS)
    ok = all(abs(a - b) <= 0.2 for a, b in zip(ratio, EXPECTED_COUNT_RATIO))
    print(f"  {'OK ' if ok else 'BAD'}  count ratio black:white:HR = "
          f"{' : '.join(f'{r:.1f}' for r in ratio)}  "
          f"expected {' : '.join(f'{r:.1f}' for r in EXPECTED_COUNT_RATIO)}")
    if not ok:
        bad.append(("counts", "-", "ratio", ratio, EXPECTED_COUNT_RATIO))
    return bad


def main() -> None:
    set_ch5_style()
    data = collect()
    figs = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "figures"))
    os.makedirs(figs, exist_ok=True)
    _maps(data, os.path.join(figs, "fig5-10_sim_vs_real.png"))
    _bars(data, os.path.join(figs, "fig5-10b_halo_calibration.png"))

    print(f"\n{'':>14}" + "".join(f"{LABELS[m]:>18}" for m, _ in MATERIALS))
    for key in ["halo_x_px", "halo_left_px", "halo_right_px",
                "halo_left_centre_px", "halo_right_centre_px", "halo_y_px"]:
        print(f"  {key}")
        for title in data["rows"]:
            vals = "".join(f"{data['rows'][title][m]['bloom'][key]:>18.2f}"
                           for m, _ in MATERIALS)
            print(f"{title:>14}{vals}")

    print("\nacceptance check against the recorded bench observations:")
    bad = verify(data)
    if bad:
        raise SystemExit(f"\n{len(bad)} value(s) no longer match the bench observations. "
                         "The calibration has drifted - investigate before using these "
                         "figures; do not hand-write the numbers.")
    print("\nall acceptance values reproduced.")


if __name__ == "__main__":
    main()
