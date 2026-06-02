# -*- coding: utf-8 -*-
"""
probe_noise_and_rp.py - Two simulator calibration probes (before tuning I_sat).

(1) Pure-noise scene: no objects, background wall pushed beyond max_range so NO
    signal echo is recorded -> only ambient. Confirms the noise floor and that the
    argmax "depth" image is just random noise.

(2) HR-object return vs distance: a ~30px HR box at a sweep of distances, measuring
    received photons (rp), histogram peak count, and trigger fraction. Shows the
    1/R^2 falloff and where Geiger saturation clamps the near return.

Saves both figures into results/figures/. Run:
    python -m tools.probe_noise_and_rp
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from config import SYSTEM_CONFIG as C, OPTICS_CONFIG as O, get_figures_dir
from simulator.histogram import Simulator
from simulator.scene import Scene, Background, make_box
from simulator.scenes import (HR_SIGN, WALL, _size_for_px, _grid_break_offset_m,
                              s1_flat_background)

N = C["laser_pulses"]
FAR = 45.0  # background wall beyond max_range (30m) -> no background echo


def probe_noise(sim):
    """Empty scene (only ambient). Show the noise floor and the random argmax image."""
    scene = Scene(name="pure_noise", background=Background(z_m=FAR, **WALL))
    res = sim.run(scene, with_ground_truth=False, return_clean=False)
    h = res.histogram.astype(float)
    floor = h.mean()
    per_pixel_total = h.sum(axis=-1)
    argmax_depth = h.argmax(axis=-1) * 0.375  # "depth" from pure noise = random

    print("=== (1) pure-noise scene (no wall echo, ambient only) ===")
    print(f"  ambient floor: mean={floor:.1f} count/bin  std={h.std():.1f}  "
          f"(theory={C['ambient_kcps']*1e3*C['bin_width_ns']*1e-9*N:.1f})")
    print(f"  per-pixel total counts: mean={per_pixel_total.mean():.0f} (<= N={N})")
    print(f"  argmax-depth spread: std={argmax_depth.std():.2f} m "
          f"(large = uniform/random, as expected for noise)")

    fig, ax = plt.subplots(1, 3, figsize=(16, 4.5))
    im = ax[0].imshow(argmax_depth, cmap="viridis", vmin=0, vmax=30)
    ax[0].set_title("argmax 'depth' (pure noise -> random)"); ax[0].set_xticks([]); ax[0].set_yticks([])
    plt.colorbar(im, ax=ax[0], fraction=0.046, label="m")
    im2 = ax[1].imshow(h.sum(axis=-1), cmap="magma")
    ax[1].set_title("total counts / pixel (flat = ambient only)"); ax[1].set_xticks([]); ax[1].set_yticks([])
    plt.colorbar(im2, ax=ax[1], fraction=0.046)
    ax[2].bar(np.arange(C["T"]), h[64, 64], color="tab:gray")
    ax[2].axhline(floor, color="red", ls="--", label=f"floor~{floor:.0f}")
    ax[2].set_title("central-pixel histogram (no peak)"); ax[2].set_xlabel("time bin")
    ax[2].set_ylabel("count"); ax[2].legend()
    fig.suptitle(f"Pure-noise scene: ambient_kcps={C['ambient_kcps']:.0f} -> floor~{floor:.0f} count/bin",
                 fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(get_figures_dir(), "probe_pure_noise.png")
    fig.savefig(out, dpi=140); plt.close(fig)
    print(f"  wrote {out}\n")


def probe_rp_vs_distance(sim):
    """HR box at a sweep of distances: received photons, peak count, trigger fraction."""
    dists = [3.0, 5.0, 7.5, 10.0, 15.0, 20.0, 25.0]
    PDP, FF = C["pdp"], C["fill_factor"]
    rp = []
    for d in dists:
        scene = Scene(name=f"hr_{d}", background=Background(z_m=FAR, **WALL))
        w = _size_for_px(C, 30, d)
        ox = _grid_break_offset_m(C, d)
        scene.add(make_box(1, center=[ox, 0.0, d], size_xyz=[w, w, 0.5], name="hr", **HR_SIGN))
        res = sim.run(scene, with_ground_truth=True, return_clean=True)
        obj = res.ground_truth.object_id == 1            # object-pixel average (optics-only -> PDP-independent)
        rp.append(float(res.received.reshape(C["H"], C["W"], -1)[obj].mean()))
    rp = np.array(rp)
    lam = rp * PDP * FF                                   # expected signal detections / pulse
    return_prob = 1.0 - np.exp(-lam)                      # per-pulse echo detection probability
    return_prob_05 = 1.0 - np.exp(-rp * 0.05 * FF)        # for comparison: the old PDP

    # 28m background wall (rho 0.5): central pixel + whole-wall average
    cy, cx = C["H"] // 2, C["W"] // 2
    resw = sim.run(s1_flat_background(C), with_ground_truth=True, return_clean=True)
    bg = resw.ground_truth.object_id == 0
    rp_wall_avg = float(resw.received.reshape(C["H"], C["W"], -1)[bg].mean())
    rp_wall_cen = float(resw.received.reshape(C["H"], C["W"], -1)[cy, cx].mean())
    rprob_wall_avg = 1.0 - np.exp(-rp_wall_avg * PDP * FF)
    rprob_wall_cen = 1.0 - np.exp(-rp_wall_cen * PDP * FF)

    print(f"=== (2) HR box (rho 0.95, ~30px) RETURN PROBABILITY vs distance  [PDP={PDP}] ===")
    print("  (object-pixel avg rp = optics only, PDP-independent; return_prob = 1 - exp(-rp*PDP*FF))")
    print("  dist(m)   rp(photons)   lam=rp*PDP*FF   return_prob   (PDP=0.05)")
    for d, r, lm, rprob, rp05 in zip(dists, rp, lam, return_prob, return_prob_05):
        print(f"   {d:5.1f}   {r:11.1f}   {lm:11.3f}   {rprob:9.4f}   {rp05:9.4f}")
    print(f"  28m WALL (rho 0.5): central return_prob={rprob_wall_cen:.4f} "
          f"({100*rprob_wall_cen:.1f}%)  whole-wall avg={rprob_wall_avg:.4f} "
          f"({100*rprob_wall_avg:.1f}%)  [rp_cen={rp_wall_cen:.2f}, rp_avg={rp_wall_avg:.2f}]")

    ref = rp[-1] * (dists[-1] / np.array(dists)) ** 2     # 1/R^2 ref anchored @ farthest

    fig, ax = plt.subplots(1, 2, figsize=(13, 5))
    ax[0].plot(dists, rp, "o-", color="tab:blue", label="received photons (rp)")
    ax[0].plot(dists, ref, "k--", alpha=0.6, label="1/R^2 ref (@25m)")
    ax[0].set_yscale("log"); ax[0].set_title("received photons vs distance (optics, PDP-independent)")
    ax[0].set_xlabel("distance (m)"); ax[0].set_ylabel("rp (photons)"); ax[0].legend(); ax[0].grid(alpha=0.3)
    ax[1].plot(dists, return_prob, "o-", color="tab:red", label=f"PDP={PDP} (current)")
    ax[1].plot(dists, return_prob_05, "s--", color="gray", alpha=0.7, label="PDP=0.05 (old)")
    ax[1].axhline(rprob_wall_cen, color="tab:green", ls=":", label=f"28m wall (central) {100*rprob_wall_cen:.1f}%")
    ax[1].set_ylim(0, 1.05)
    ax[1].set_title("RETURN PROBABILITY vs distance (monotonic: lower rp -> harder)")
    ax[1].set_xlabel("distance (m)"); ax[1].set_ylabel("P(echo detected / pulse)")
    ax[1].legend(fontsize=8); ax[1].grid(alpha=0.3)
    fig.suptitle("HR object: rp ~ 1/R^2; lower PDP (0.05->0.02) lowers return prob & "
                 "de-saturates the far range", fontsize=12)
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    out = os.path.join(get_figures_dir(), "probe_rp_vs_distance.png")
    fig.savefig(out, dpi=140); plt.close(fig)
    print(f"  wrote {out}")


if __name__ == "__main__":
    sim = Simulator(C, O)
    probe_noise(sim)
    probe_rp_vs_distance(sim)
