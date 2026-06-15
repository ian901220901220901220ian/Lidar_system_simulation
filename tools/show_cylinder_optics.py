# -*- coding: utf-8 -*-
"""
show_cylinder_optics.py - Why retro != specular, shown on a CURVED surface.

A cylinder is the ideal demonstrator: across its width the incidence angle sweeps continuously
from 0 deg (center, facing the sensor) to 90 deg (silhouette edges). So a single cylinder shows,
in one frame, how each reflection channel survives vs angle:
  - specular : a NARROW bright needle at the center only (dies within ~10-20 deg)
  - retro    : a WIDE band out to the ~40 deg entrance-angle cutoff, then a cliff to zero
  - diffuse  : a broad cos(theta) falloff

Run:
    python -m tools.show_cylinder_optics                 # HR retro cylinder
    python -m tools.show_cylinder_optics --rho_retro 0   # same cylinder, no retro (for contrast)
"""
import argparse
import os
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir
from simulator.scene import Scene, Background, make_cylinder
from simulator.geometry import raycast_scene, make_intrinsics
from simulator.optics import compute_received_photons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rho_retro", type=float, default=8.0)
    args = ap.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    intr = make_intrinsics(cfg)
    sc = Scene(name="cyl_optics",
               background=Background(z_m=cfg['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    sc.add(make_cylinder(1, center=[0.0, 0.0, 5.0], radius=0.30, height=1.6,
                         rho_specular=0.04, rho_diffuse=0.35, roughness=0.08,
                         rho_retro=args.rho_retro, name="HR_cyl"))

    rc = raycast_scene(sc, cfg, intr)
    _tot, diff, spec, retro = compute_received_photons(
        rc, sc, cfg, OPTICS_CONFIG, return_components=True)
    diff, spec, retro = diff.sum(-1), spec.sum(-1), retro.sum(-1)
    total = diff + spec + retro

    # incidence angle (deg) per pixel, averaged over sub-rays, masked to the cylinder
    cyl = (rc.material_id == 1)
    theta = np.degrees(np.arccos(np.clip(rc.cos_incidence(), 0.0, 1.0)))   # (H,W,R)
    theta_px = np.where(cyl, theta, np.nan)
    theta_px = np.nanmean(theta_px, axis=-1)                                # (H,W)
    cyl_px = cyl.any(axis=-1)

    fig = plt.figure(figsize=(17, 8.5))
    gs = fig.add_gridspec(2, 4, height_ratios=[1.0, 0.9])

    # --- row 1: maps ---
    for col, (data, title, cmap) in enumerate([
            (np.where(cyl_px, theta_px, np.nan), "incidence angle (deg)\n0=center  90=edge", "viridis"),
            (np.log1p(diff), "diffuse (log1p)", "inferno"),
            (np.log1p(spec), "specular (log1p)", "inferno"),
            (np.log1p(retro), "retro (log1p)", "inferno")]):
        a = fig.add_subplot(gs[0, col])
        im = a.imshow(data, cmap=cmap)
        a.set_title(title); a.axis("off")
        fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)

    # --- row 2: horizontal cross-section through the cylinder center ---
    y = cfg['H'] // 2
    cols = np.where(cyl_px[y])[0]
    ax = fig.add_subplot(gs[1, :])
    if len(cols):
        x0, x1 = cols.min(), cols.max()
        xs = np.arange(x0, x1 + 1)
        axr = ax.twinx()
        axr.plot(xs, theta_px[y, xs], color="0.5", ls="--", lw=1.5, label="incidence angle (deg)")
        axr.set_ylabel("incidence angle (deg)", color="0.4"); axr.set_ylim(0, 90)
        axr.axhline(OPTICS_CONFIG['retro_beta_max_deg'], color="green", ls=":", lw=1.2)
        for data, lab, c in [(diff[y], "diffuse", "#1f77b4"),
                             (spec[y], "specular", "#d62728"),
                             (retro[y], "retro", "#111111")]:
            ax.plot(xs, data[xs], color=c, lw=2.2, label=lab)
        ax.set_xlabel("image column across the cylinder"); ax.set_ylabel("returned photons/pulse")
        ax.set_title("cross-section: specular = narrow center needle | retro = wide band to the "
                     f"{OPTICS_CONFIG['retro_beta_max_deg']:.0f} deg cutoff (green dotted) | diffuse = broad cos")
        h1, l1 = ax.get_legend_handles_labels(); h2, l2 = axr.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, fontsize=9, loc="upper right")

    fig.suptitle(f"Cylinder imaging: reflection channels vs incidence angle (rho_retro={args.rho_retro})",
                 fontsize=13)
    fig.tight_layout()
    tag = "retro" if args.rho_retro > 0 else "noretro"
    out = os.path.join(get_debug_dir("optics"), f"cylinder_optics_{tag}.png")
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
