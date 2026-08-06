"""Step check: pin the bench photometry with the measured count ratio, then re-test the PSF.

The capture's per-target count ratio (black : white : HR = 1 : 4 : 12) is an observable
independent of the halo, so it can pin the material brightnesses without touching the PSF.
This script shows (a) whether the twin reproduces that ratio and (b) what the ratio then
implies for the halo-vs-brightness curve, which is where the Gaussian PSF runs into trouble.

    python -m tools.show_photometry_calibration
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import tools.real_rig as rr
from algorithms.b1_strongest import B1StrongestEcho
from simulator.histogram import Simulator
from tools.bloom_metrics import bloom_extents
from tools.show_real_bloom import scene_geometry

MEASURED_COUNTS = {"black": 1.0, "white": 4.0, "HR": 12.0}
# Halo per side. The retro target's right edge runs into the dead columns, but its LEFT
# edge stops at column 2 with clear background beyond, so that side is a real measurement.
MEASURED_HALO = {"black": (1.54, 1.54), "white": (6.54, 6.54), "HR": (6.0, 9.1)}
MATS = ["black", "white", "HR"]

# Pre-calibration photometry, for the before/after bars.
OLD_BLACK = dict(rho_specular=0.02, rho_diffuse=0.05, roughness=0.60)
OLD_OPTICS_CONSTANT = 0.047
OLD_AMBIENT = 4200.0


def _counts(black_mat, optics_constant, ambient) -> dict:
    keep = rr.MATERIALS["black"]
    rr.MATERIALS["black"] = black_mat
    try:
        cfg = rr.rig_config(psf_sigma_x_px=3.5, psf_sigma_y_px=0.5, ambient_kcps=ambient)
        return rr.target_counts(cfg, rr.rig_optics(optics_constant=optics_constant))
    finally:
        rr.MATERIALS["black"] = keep


def _halos(sx: float, sy: float = 0.5) -> dict:
    _, fp = scene_geometry()
    cfg = rr.rig_config(psf_sigma_x_px=sx, psf_sigma_y_px=sy)
    out = {}
    for m in MATS:
        res = Simulator(cfg, rr.rig_optics()).run(rr.rig_scene(m, cfg),
                                                  rng=np.random.RandomState(42))
        b = np.clip(np.round(B1StrongestEcho().process_frame(res.histogram).depth_map
                             / rr.BIN_M), 0, 25).astype(int)
        out[m] = bloom_extents(b, np.ones_like(b, bool), fp, rr.OBJ_BIN, rr.BG_BIN)["halo_x_px"]
    return out


def main() -> None:
    before = _counts(OLD_BLACK, OLD_OPTICS_CONSTANT, OLD_AMBIENT)
    after = _counts(rr.MATERIALS["black"], rr.RIG_OPTICS_CONSTANT, rr.RIG_AMBIENT_KCPS)
    norm = lambda d: [d[m] / d["black"] for m in MATS]

    print(f"{'':>10}" + "".join(f"{m:>10}" for m in MATS))
    print(f"{'measured':>10}" + "".join(f"{MEASURED_COUNTS[m]:>10.1f}" for m in MATS))
    print(f"{'before':>10}" + "".join(f"{v:>10.1f}" for v in norm(before)))
    print(f"{'after':>10}" + "".join(f"{v:>10.1f}" for v in norm(after)))

    sigmas = [3.0, 4.0, 5.0, 6.0]
    halos = {s: _halos(s) for s in sigmas}

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.0, 5.8))

    x = np.arange(3); w = 0.27
    for k, (lab, vals, col) in enumerate([
            ("measured", [MEASURED_COUNTS[m] for m in MATS], "black"),
            ("twin, before", norm(before), "#D55E00"),
            ("twin, after", norm(after), "#009E73")]):
        ax1.bar(x + (k - 1) * w, vals, w, label=lab, color=col, edgecolor="black")
        for xi, v in zip(x + (k - 1) * w, vals):
            ax1.text(xi, v + 0.3, f"{v:.1f}", ha="center", fontsize=11)
    ax1.set_xticks(x); ax1.set_xticklabels(MATS)
    ax1.set_ylabel("count, relative to black")
    ax1.set_title("Per-target count ratio")
    ax1.legend(fontsize=11)

    cnt = [MEASURED_COUNTS[m] for m in MATS]
    lo = [MEASURED_HALO[m][0] for m in MATS]
    hi = [MEASURED_HALO[m][1] for m in MATS]
    ax2.fill_between(cnt, lo, hi, color="black", alpha=0.18)
    ax2.plot(cnt, lo, "o-", color="black", lw=2.6, ms=10, label="measured")
    ax2.plot(cnt, hi, "o--", color="black", lw=1.6, ms=6, alpha=0.6)
    for s in sigmas:
        ax2.plot(cnt, [halos[s][m] for m in MATS], "s--", ms=7,
                 label=f"twin, Gaussian PSF $\\sigma_x$={s:.0f}")
    ax2.set_xscale("log"); ax2.set_xticks(cnt); ax2.set_xticklabels([f"{c:.0f}x" for c in cnt])
    ax2.set_xlabel("target count (relative to black)")
    ax2.set_ylabel("horizontal halo (px per side)")
    ax2.set_title("Halo vs brightness: the Gaussian PSF is too steep")
    ax2.legend(fontsize=10, loc="upper left")
    ax2.axhline(0, color="grey", lw=1)

    fig.tight_layout()
    out = Path("results/debug/real_calibration/photometry_calibration.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=140)
    print(f"\nwrote {out}")
    print("\nhalo per sigma_x:")
    for s in sigmas:
        print(f"  sx={s:.0f}  " + "  ".join(f"{m}={halos[s][m]:6.2f}" for m in MATS))


if __name__ == "__main__":
    main()
