# -*- coding: utf-8 -*-
"""
show_roll_effect.py - Visual check of in-plane object roll (TODO #4).

Renders a single tall thin HR stripe (PLANE) rolled at several angles. Top row: the raycast
object mask (geometry only - confirms the stripe rotates in the image plane). Bottom row: the
forward-model B1 depth map (blooming + pile-up) so the rolled stripe + its halo are visible.

Run: python -m tools.show_roll_effect
"""
import os
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir, bin_to_meter
from simulator.scene import Scene, Background, make_plane
from simulator.geometry import raycast_scene, make_intrinsics
from simulator.histogram import Simulator

_ANGLES = [0, 30, 45, 60, 90]


def _stripe_scene(cfg, roll_deg):
    """A 5m HR retro stripe (tall + thin) rolled in-plane, on a 28m wall."""
    sc = Scene(name=f"roll_{roll_deg}",
               background=Background(z_m=cfg['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    sc.add(make_plane(1, center=[0.0, 0.0, 5.0], width_x=0.12, height_y=1.2,
                      rho_specular=0.04, rho_diffuse=0.35, roughness=0.08,
                      rho_retro=8.0, name="HR_stripe", roll_deg=roll_deg))
    return sc


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cfg = dict(SYSTEM_CONFIG)
    intr = make_intrinsics(cfg)
    sim = Simulator(cfg, OPTICS_CONFIG)

    fig, ax = plt.subplots(2, len(_ANGLES), figsize=(3.0 * len(_ANGLES), 6.2))
    for k, ang in enumerate(_ANGLES):
        sc = _stripe_scene(cfg, ang)
        rc = raycast_scene(sc, cfg, intr)
        mask = (rc.material_id == 1).any(axis=-1)              # object pixels (any sub-ray)
        res = sim.run(sc, with_ground_truth=True)
        depth = bin_to_meter(np.argmax(res.histogram, axis=-1))

        ax[0, k].imshow(mask, cmap="gray", origin="upper")
        ax[0, k].set_title(f"roll {ang} deg\nraycast object mask"); ax[0, k].axis("off")
        im = ax[1, k].imshow(depth, cmap="turbo", vmin=3, vmax=30, origin="upper")
        ax[1, k].set_title("B1 measured depth"); ax[1, k].axis("off")
    fig.colorbar(im, ax=ax[1, :], fraction=0.025, pad=0.02, label="depth (m)")
    fig.suptitle("Object in-plane roll (TODO #4): a 5m HR stripe rotated 0->90 deg "
                 "(geometry + blooming follow the roll)", fontsize=13)
    out = os.path.join(get_debug_dir("geometry"), "roll_effect.png")
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    print(f"saved -> {out}")


if __name__ == "__main__":
    main()
