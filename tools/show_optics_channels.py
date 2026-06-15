# -*- coding: utf-8 -*-
"""
show_optics_channels.py - Visualize the post-revision optics on a scene (default S2):
  Row 1: per-pixel returned photons split into diffuse / specular / retro channels (log).
  Row 2: total received, the channel-fraction at the HR object, and the B1 depth map
         (which must now be CLEAN - no veiling ghost curtain around the HR object).

Run:
    python -m tools.show_optics_channels            # S2
    python -m tools.show_optics_channels --scene s3 # S3 multi-object
"""
import argparse
import os
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir, bin_to_meter
from simulator.histogram import Simulator
from simulator.geometry import raycast_scene
from simulator.optics import compute_received_photons
from simulator import scenes as S

_SCENES = {"s1": S.s1_flat_background, "s2": S.s2_single_hr, "s3": S.s3_multi_object}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default="s2", choices=list(_SCENES))
    args = ap.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    scene = _SCENES[args.scene](cfg)
    res = sim.run(scene, with_ground_truth=True)
    gt = res.ground_truth
    depth = bin_to_meter(np.argmax(res.histogram, axis=-1))        # B1 strongest-echo depth

    # optics channels (expected photons/pulse, summed over the 2x2 sub-rays) -> (H, W)
    rc = raycast_scene(scene, cfg, sim.intr)
    _tot, diff, spec, retro = compute_received_photons(
        rc, scene, cfg, OPTICS_CONFIG, return_components=True)
    diff, spec, retro = diff.sum(-1), spec.sum(-1), retro.sum(-1)
    total = diff + spec + retro

    hr = np.asarray(getattr(gt, "is_hr", np.zeros_like(depth, bool)))
    bg_z = float(cfg['background_z_m'])

    fig, ax = plt.subplots(2, 3, figsize=(16, 9))
    for a, data, title in zip(
            ax[0], [diff, spec, retro],
            ["diffuse (Lambertian rho/pi)", "specular (Cook-Torrance)", "retro channel"]):
        im = a.imshow(np.log1p(data), cmap="inferno")
        a.set_title(f"{title}\nreturned photons/pulse (log1p)"); a.axis("off")
        fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)

    im = ax[1, 0].imshow(np.log1p(total), cmap="inferno")
    ax[1, 0].set_title("total received (log1p)"); ax[1, 0].axis("off")
    fig.colorbar(im, ax=ax[1, 0], fraction=0.046, pad=0.04)

    # channel fractions over the HR object pixels (calibration-independent shape)
    axf = ax[1, 1]
    if hr.any():
        fr = np.array([diff[hr].sum(), spec[hr].sum(), retro[hr].sum()])
        fr = fr / max(fr.sum(), 1e-9)
        bars = axf.bar(["diffuse", "specular", "retro"], fr,
                       color=["#1f77b4", "#d62728", "#111111"])
        for b, v in zip(bars, fr):
            axf.text(b.get_x() + b.get_width() / 2, v, f"{v*100:.1f}%",
                     ha="center", va="bottom", fontsize=10)
        axf.set_ylim(0, 1); axf.set_ylabel("fraction of returned photons")
        axf.set_title("channel split ON the HR object\n(retro dominates the glare)")
    else:
        axf.text(0.5, 0.5, "no HR object in this scene", ha="center"); axf.axis("off")

    a = ax[1, 2]
    im = a.imshow(depth, cmap="turbo", vmin=3, vmax=30)
    a.set_title(f"B1 measured depth (m)\nbackground {bg_z:.0f} m - NO veiling ghost curtain")
    a.axis("off"); fig.colorbar(im, ax=a, fraction=0.046, pad=0.04, label="depth (m)")

    fig.suptitle(f"Optics channels + measured depth - scene {args.scene.upper()} "
                 f"(post veiling-removal, retro channel added)", fontsize=13)
    fig.tight_layout()
    out = os.path.join(get_debug_dir("optics"), f"channels_{args.scene}.png")
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
