# -*- coding: utf-8 -*-
"""Figure 5-11: bloom check -- glare comes out of the material, it is not injected.

Two scenes with IDENTICAL geometry (one box at z = 5 m, same size) that differ ONLY in
material: a normal diffuse box (rho 0.40) versus a retroreflective one. Forward-model each
and take the B1 strongest-echo depth. Both bloom a ghost halo onto the far wall and both
read too near from pile-up; the retro box does measurably more of each.

WHAT THIS FIGURE CLAIMS, POST-CALIBRATION. The 2026-08 bench capture removed the material
gate from the forward model: matte black blooms too (1.54 px/side), so a cliff at rho =
0.7 cannot be right, and the twin now convolves the whole frame with ONE fixed Gaussian
PSF (sigma_x 6.97, sigma_y 1.39 px). So the claim is NOT "only HR blooms" -- nothing in
the model looks at reflectivity. It is that halo width EMERGES from brightness: a brighter
return pushes more of the same PSF's wing above the background echo. Material enters only
through how much light comes back, which is exactly what makes this a physical prediction
rather than a hand-placed effect.

The non-linearity is the second point. Before the SPAD the retro box returns roughly an
order of magnitude more light than the normal one; after Geiger saturation and dead-time
the peak count ratio is only ~1.5x. Both numbers are computed by this run and printed.

    .venv-figs/Scripts/python.exe plots/fig5_11_bloom_check.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np

from config import OPTICS_CONFIG, SYSTEM_CONFIG
from evaluation.runner import SceneData, run_algorithm
from plots.ch5_style import C, set_ch5_style
from simulator.histogram import Simulator
from simulator.scene import Scene, make_box
from simulator.scenes import HR_SIGN, MEDIUM, _background, _size_for_px

DEPTH_VMIN, DEPTH_VMAX = 0.0, 30.0     # shared with fig5-9 / fig5-14 / chapter 6


def render(cfg, material, name):
    """Forward-model one box and return the B1 depth plus the pre/post-SPAD intensities."""
    sc = Scene(name=name, background=_background(cfg))
    w = _size_for_px(cfg, 26, 5.0)
    sc.add(make_box(1, center=[0.0, 0.0, 5.0], size_xyz=[w, w, 0.5], name="obj", **material))
    sim = Simulator(cfg, OPTICS_CONFIG)
    rng = np.random.RandomState(cfg["random_seed"])
    res = sim.run(sc, rng=rng, with_ground_truth=True, return_clean=False)
    sd = SceneData(name=name, histogram=res.histogram,
                   ground_truth=res.ground_truth, config=cfg)
    b1 = run_algorithm("b1", sd)
    return {
        "depth": np.where(b1.valid_mask, b1.depth_map, np.nan),
        "gt": res.ground_truth,
        # pre-SPAD: true optical return, photons/pulse, summed over the sub-rays
        "intensity": res.received.sum(axis=-1),
        # post-SPAD: peak count per pixel, after Geiger saturation and dead-time
        "counts": res.histogram.max(axis=-1).astype(float),
    }


def rmse(depth, gt_depth):
    """Depth RMSE over the pixels where both are finite."""
    e = depth - gt_depth
    m = np.isfinite(e)
    return float(np.sqrt((e[m] ** 2).mean()))


def halo_metrics(depth, gt, tol=0.75):
    """Halo width per side on the centre row, and how much background the box claims."""
    gtd = gt.true_distance
    obj = gt.object_id > 0
    wall = float(np.nanmax(gtd))
    ghost = (~obj) & (np.abs(depth - wall) > tol)          # background not reading the wall

    rows = np.where(obj.any(axis=1))[0]
    r = rows[len(rows) // 2]
    cols = np.where(obj[r])[0]
    claimed = np.where(np.abs(depth[r] - wall) > tol)[0]
    width = ((claimed.max() - claimed.min() + 1) - (cols.max() - cols.min() + 1)) / 2 \
        if claimed.size else 0.0
    return {"halo_px": float(width), "ghost_px": int(ghost.sum()),
            "rmse_object": rmse(depth[obj], gtd[obj]),
            "rmse_background": rmse(depth[~obj], gtd[~obj])}


def main():
    set_ch5_style()
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    normal = render(cfg, MEDIUM, "bloomchk_normal")
    hr = render(cfg, HR_SIGN, "bloomchk_hr")
    gt_d = normal["gt"].true_distance                     # identical geometry

    r_normal = rmse(normal["depth"], gt_d)
    r_hr = rmse(hr["depth"], gt_d)
    m_normal = halo_metrics(normal["depth"], normal["gt"])
    m_hr = halo_metrics(hr["depth"], hr["gt"])

    # HR-vs-normal ratio measured over the object's own pixels, before and after the SPAD
    obj = normal["gt"].object_id > 0
    r_int = float(hr["intensity"][obj].mean() / normal["intensity"][obj].mean())
    r_cnt = float(hr["counts"][obj].mean() / normal["counts"][obj].mean())

    fig, axes = plt.subplots(1, 3, figsize=(16.5, 6.6))
    kw = dict(cmap="viridis", vmin=DEPTH_VMIN, vmax=DEPTH_VMAX)
    panels = [("(a) Ground truth", gt_d, None, None),
              ("(b) Normal $\\rho$ = 0.40", normal["depth"], r_normal, m_normal),
              ("(c) Retroreflective", hr["depth"], r_hr, m_hr)]
    for ax, (title, data, r, mm) in zip(axes, panels):
        im = ax.imshow(data, **kw)
        ax.set_title(title, fontsize=24, pad=10)
        ax.set_xticks([]); ax.set_yticks([])
        if r is not None:
            ax.set_xlabel(f"RMSE {r:.2f} m\nhalo {mm['halo_px']:.0f} px/side",
                          fontsize=20, labelpad=8)

    H, W = hr["depth"].shape
    axes[2].annotate("glare halo", xy=(0.30 * W, 0.36 * H), xytext=(0.02 * W, 0.06 * H),
                     fontsize=19, color="white", fontweight="bold",
                     arrowprops=dict(arrowstyle="->", color="white", lw=2.4))

    cb = fig.colorbar(im, ax=axes.tolist(), shrink=0.82, pad=0.02, location="right")
    cb.set_label("Depth (m)")
    fig.text(0.5, -0.08,
             f"Same geometry, only the material differs. The model applies ONE fixed PSF to "
             f"the whole frame\nand never looks at reflectivity, so BOTH boxes bloom - the "
             f"retro halo is just "
             f"{m_hr['halo_px'] / m_normal['halo_px']:.1f}$\\times$ wider\n"
             f"({m_hr['ghost_px']} vs {m_normal['ghost_px']} ghost pixels), purely because "
             f"more light comes back.\n"
             f"Optical return before the SPAD $\\approx$ {r_int:.1f}$\\times$; "
             f"peak count after it only $\\approx$ {r_cnt:.1f}$\\times$ "
             f"(Geiger saturation + dead-time).",
             ha="center", va="top", fontsize=18)

    out_png = os.path.normpath(os.path.join(
        os.path.dirname(__file__), "..", "figures", "fig5-11_bloom_check.png"))
    fig.savefig(out_png, bbox_inches="tight")
    fig.savefig(out_png[:-4] + ".pdf", bbox_inches="tight")
    plt.close(fig)

    print(f"saved -> {out_png}")
    print(f"  PSF: sigma_x {cfg['psf_sigma_x_px']:.2f} px, sigma_y "
          f"{cfg['psf_sigma_y_px']:.2f} px, gate threshold "
          f"{cfg['bloom_threshold_photons']:.1f} photons (0 = no gate)")
    print(f"  depth RMSE  all       normal {r_normal:6.3f} m   retro {r_hr:6.3f} m")
    print(f"              object    normal {m_normal['rmse_object']:6.3f} m   "
          f"retro {m_hr['rmse_object']:6.3f} m")
    print(f"              backgrnd  normal {m_normal['rmse_background']:6.3f} m   "
          f"retro {m_hr['rmse_background']:6.3f} m")
    print(f"  halo px/side          normal {m_normal['halo_px']:6.1f}     "
          f"retro {m_hr['halo_px']:6.1f}     "
          f"({m_hr['halo_px'] / m_normal['halo_px']:.2f}x)")
    print(f"  ghost pixels          normal {m_normal['ghost_px']:6d}     "
          f"retro {m_hr['ghost_px']:6d}")
    print(f"  retro/normal pre-SPAD optical  {r_int:6.2f}x")
    print(f"  retro/normal post-SPAD count   {r_cnt:6.2f}x")

    # Acceptance. The pre-calibration version of this figure claimed the normal box images
    # CLEANLY and only HR blooms. That claim died with the material gate (STATUS decision 7,
    # and the bench: matte black blooms 1.54 px/side). What survives, and what is checked
    # here, is that the retro box blooms measurably WIDER off the same fixed PSF.
    if m_hr["halo_px"] <= m_normal["halo_px"] or r_hr <= r_normal:
        raise SystemExit("ACCEPTANCE FAILED: the retro box must bloom wider than the normal "
                         "one; check the material definitions and the PSF config.")
    print(f"  acceptance OK: retro blooms {m_hr['halo_px'] / m_normal['halo_px']:.2f}x wider "
          f"off the same PSF.")
    print("  NOTE: the normal box is NOT clean (halo "
          f"{m_normal['halo_px']:.0f} px/side, RMSE {r_normal:.2f} m). Post-calibration the "
          "model gates nothing on material, so a bright near target blooms whatever it is "
          "made of. Any text claiming 'only HR blooms' needs rewriting.")


if __name__ == "__main__":
    main()
