# -*- coding: utf-8 -*-
"""
verify_veiling_removed.py - Visual before/after check that the veiling layer is gone.

Renders the S2 single-HR forward model, takes the B1 (strongest-echo) depth map, and
isolates the former veil ring (background pixels just OUTSIDE the HR blooming halo,
x-only dilation guard=5 / band=4 - the band the old forward model painted veil ghosts on).

Two modes:
    --dump TAG   render once and save arrays to results/debug/veil_check/TAG.npz
    --figure     load before.npz + after.npz and write the comparison PNG

Orchestration (run from repo root):
    python -m tools.verify_veiling_removed --dump after     # current tree (veil removed)
    git stash                                               # back to HEAD (veil present)
    python -m tools.verify_veiling_removed --dump before
    git stash pop
    python -m tools.verify_veiling_removed --figure

The ring mask + probe pixel are GEOMETRY-derived (HR mask dilation), identical in both
states, so the two histograms compare the SAME pixel.
"""
import argparse
import os
import numpy as np
from scipy.ndimage import binary_dilation

from config import SYSTEM_CONFIG, OPTICS_CONFIG, get_debug_dir, bin_to_meter
from simulator.histogram import Simulator
from simulator.ground_truth import hr_pixel_mask
from simulator.geometry import raycast_scene
from simulator.scenes import s2_single_hr

_GUARD, _BAND = 5, 4          # former veil ring: lateral offset [guard, guard+band) from HR edge


def _outdir():
    return os.path.join(get_debug_dir("compare"), "veil_check")


def render():
    """Run S2 forward model; return depth map, ring mask, probe pixel + its histogram."""
    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    scene = s2_single_hr(cfg)
    res = sim.run(scene, with_ground_truth=True)
    hist = res.histogram                                  # (H,W,T)
    gt = res.ground_truth
    depth = bin_to_meter(np.argmax(hist, axis=-1))        # B1 strongest-echo depth

    rc = raycast_scene(scene, cfg, sim.intr)
    hr = hr_pixel_mask(scene, rc)
    hs = np.array([[0, 0, 0], [1, 1, 1], [0, 0, 0]], dtype=bool)   # x-only dilation
    inner = binary_dilation(hr, hs, iterations=_GUARD)
    outer = binary_dilation(hr, hs, iterations=_GUARD + _BAND)
    ring = (outer & ~inner) & (gt.object_id == 0)         # former veil region, background only

    # probe pixel: center row, the ring column nearest the frame center (stable across states)
    y = cfg['H'] // 2
    ring_cols = np.where(ring[y])[0]
    if len(ring_cols) == 0:                               # fall back to any ring row
        ys, xs = np.where(ring); y, x = int(ys[0]), int(xs[0])
    else:
        x = int(ring_cols[np.argmin(np.abs(ring_cols - cfg['W'] // 2))])

    return dict(depth=depth, ring=ring, probe_hist=hist[y, x],
                probe_yx=np.array([y, x]), bg_z=float(cfg['background_z_m']),
                obj_depth=float(np.nanmin(gt.true_distance)),
                bin_width_ns=float(cfg['bin_width_ns']))


def dump(tag):
    d = render()
    os.makedirs(_outdir(), exist_ok=True)
    path = os.path.join(_outdir(), f"{tag}.npz")
    np.savez(path, **d)
    ring = d["ring"]; depth = d["depth"]
    dr = depth[ring]
    ghost = (dr > 4.0) & (dr < d["bg_z"] - 3.0)
    print(f"[{tag}] ring px={int(ring.sum())} | reading background(+-2m)="
          f"{int((np.abs(dr - d['bg_z']) < 2.0).sum())} | "
          f"range-anomalous near(4-25m)={int(ghost.sum())} ({100 * ghost.mean():.1f}%)")
    print(f"        saved -> {path}")


def figure():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    od = _outdir()
    before = dict(np.load(os.path.join(od, "before.npz")))
    after = dict(np.load(os.path.join(od, "after.npz")))
    bg_z = float(after["bg_z"]); T = before["probe_hist"].shape[0]
    binm = bin_to_meter(np.arange(T))

    fig, ax = plt.subplots(2, 2, figsize=(12, 9))
    for col, (tag, d) in enumerate([("BEFORE  (veiling ON)", before),
                                    ("AFTER  (veiling removed)", after)]):
        # --- depth map ---
        a = ax[0, col]
        im = a.imshow(d["depth"], cmap="turbo", vmin=3, vmax=30)
        # outline the former veil ring
        a.contour(d["ring"].astype(float), levels=[0.5], colors="white", linewidths=0.6)
        yx = d["probe_yx"]; a.plot(yx[1], yx[0], "wx", ms=11, mew=2)
        a.set_title(f"{tag}\nB1 depth map (white = former veil ring)")
        a.axis("off"); fig.colorbar(im, ax=a, fraction=0.046, pad=0.04, label="depth (m)")

        # --- probe pixel histogram ---
        b = ax[1, col]
        b.bar(binm, d["probe_hist"], width=binm[1] - binm[0], color="steelblue")
        b.axvline(bg_z, color="green", ls="--", lw=1.4, label=f"true background {bg_z:.0f} m")
        b.axvline(float(d["obj_depth"]), color="red", ls=":", lw=1.4,
                  label=f"HR object {float(d['obj_depth']):.1f} m")
        b.set_title(f"ring pixel {tuple(d['probe_yx'].tolist())} histogram")
        b.set_xlabel("range (m)"); b.set_ylabel("photon count"); b.legend(fontsize=8)

    fig.suptitle("Veiling removal check (S2): the range-anomalous ghost curtain in the ring "
                 "vanishes; the ring reads the true 28 m background", fontsize=12)
    fig.tight_layout()
    out = os.path.join(od, "veiling_removed_check.png")
    fig.savefig(out, dpi=130, bbox_inches="tight")
    plt.close(fig)
    print(f"saved comparison figure -> {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", metavar="TAG", help="render + save arrays under this tag")
    ap.add_argument("--figure", action="store_true", help="combine before/after into a PNG")
    args = ap.parse_args()
    if args.dump:
        dump(args.dump)
    elif args.figure:
        figure()
    else:
        ap.error("pass --dump TAG or --figure")
