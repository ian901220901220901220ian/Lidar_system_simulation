# -*- coding: utf-8 -*-
"""
show_veil.py - Visualize the veiling CURTAIN on S2: HR object + blooming halo + veiling
ghost cloud (scattered in range, with per-pixel jitter, reaching toward the background).

Panels: B1 depth (ghost curtain) | OURS depth (recovers strong halo, faint veil remains)
        | veil-ghost depth histogram (scattered, NOT clamped at the object depth)
        | one veil pixel's time histogram (ghost peak displaced from the object).

Run:  python -m tools.show_veil
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir, bin_to_meter, meter_to_bin
from simulator.scenes import s2_single_hr
from simulator.histogram import Simulator
from algorithms.b1_strongest import B1StrongestEcho
from algorithms.ours import OursAdaptiveGlare


def main():
    c = dict(SYSTEM_CONFIG); c['beam_uniform'] = True
    sim = Simulator(c, OPTICS_CONFIG)
    res = sim.run(s2_single_hr(c), with_ground_truth=True)
    gt = res.ground_truth
    b1 = B1StrongestEcho().run(res.histogram, c)
    ours = OursAdaptiveGlare().run(res.histogram, c)

    obj_m = float(np.nanmin(gt.true_distance))          # object depth (nearest)
    bg_m = float(np.nanmax(gt.true_distance))           # background depth
    halo = gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel)
    veil = ((gt.object_id == 0) & (~halo)
            & (b1.depth_map < bg_m - 2) & np.isfinite(b1.depth_map))   # bg pixels pulled near
    d = b1.depth_map[veil]

    print(f"S2 uniform beam | object~{obj_m:.1f}m background~{bg_m:.1f}m")
    if veil.any():
        print(f"veil ghosts: n={int(veil.sum())}  depth min/median/max = "
              f"{d.min():.1f}/{np.median(d):.1f}/{d.max():.1f} m")

    # a veil pixel with a deep ghost, for the time-histogram panel
    ys, xs = np.where(veil & (b1.depth_map > obj_m + 4))
    yy, xx = (ys[len(ys) // 2], xs[len(xs) // 2]) if len(ys) else (c['H'] // 2, 5)

    fig, ax = plt.subplots(2, 2, figsize=(14, 10))
    im = ax[0, 0].imshow(b1.depth_map, cmap="turbo", vmin=obj_m - 1, vmax=bg_m)
    ax[0, 0].set_title("B1 depth: HR + blooming halo + VEILING curtain (scattered ghosts)")
    fig.colorbar(im, ax=ax[0, 0], fraction=0.046, pad=0.04)
    ax[0, 0].plot(xx, yy, 'w+', ms=14, mew=2)

    im = ax[0, 1].imshow(ours.depth_map, cmap="turbo", vmin=obj_m - 1, vmax=bg_m)
    ax[0, 1].set_title("OURS depth (recovers strong halo; faint veiling remains = B3 job)")
    fig.colorbar(im, ax=ax[0, 1], fraction=0.046, pad=0.04)

    ax[1, 0].hist(d, bins=np.arange(obj_m - 1, bg_m + 1, 1.0), color="crimson", alpha=0.85)
    ax[1, 0].axvline(obj_m, color='k', ls='--', label=f'object {obj_m:.0f}m')
    ax[1, 0].axvline(bg_m, color='b', ls='--', label=f'background {bg_m:.0f}m')
    ax[1, 0].set_title(f"Veil ghost DEPTH distribution (n={int(veil.sum())}): scattered, not clamped")
    ax[1, 0].set_xlabel("depth (m)"); ax[1, 0].legend()

    tb = np.arange(c['T'])
    ax[1, 1].bar(tb, res.histogram[yy, xx], width=1.0, color="steelblue")
    ax[1, 1].axvline(meter_to_bin(obj_m), color='k', ls='--', label=f'object {obj_m:.0f}m')
    ax[1, 1].axvline(meter_to_bin(bg_m), color='b', ls='--', label=f'background {bg_m:.0f}m')
    ax[1, 1].set_title(f"veil pixel ({yy},{xx}): ghost peak ~{b1.depth_map[yy,xx]:.1f}m, displaced")
    ax[1, 1].set_xlabel("time bin"); ax[1, 1].legend()

    out = os.path.join(get_debug_dir("compare"), "veil_curtain_s2.png")
    plt.tight_layout(); plt.savefig(out, dpi=110, bbox_inches="tight"); plt.close(fig)
    print(f"  saved -> {out}")


if __name__ == "__main__":
    main()
