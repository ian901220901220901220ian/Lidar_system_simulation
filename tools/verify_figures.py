# -*- coding: utf-8 -*-
"""
verify_figures.py - Render visual evidence for each algorithm mechanism check.

pytest only asserts (no artifacts), so this tool reproduces each check, computes the
PASS/value live, and saves an annotated figure to results/debug/verify/. One panel per
check, mirroring tests/test_ours.py and tests/test_b1_strongest.py.

Usage: python -m tools.verify_figures
"""

import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter, get_debug_dir
from algorithms.ours import OursAdaptiveGlare
from algorithms.b1_strongest import B1StrongestEcho
from simulator.scenes import s1_flat_background, s2_single_hr
from simulator.histogram import Simulator
from simulator.geometry import horizontal_beam_profile

T = SYSTEM_CONFIG['T']


def _two_echo_hist(H, W, near_bin, far_bin, near_cnt, far_cnt, floor=20.0):
    h = np.full((H, W, T), floor, dtype=np.float64)
    h[:, :, near_bin] = near_cnt
    h[:, :, far_bin] = far_cnt
    return h


def _tag(ax, ok, detail):
    """Annotate a panel with a PASS/FAIL badge and detail text."""
    color = "#1a7f37" if ok else "#c00"
    ax.text(0.02, 0.98, ("PASS " if ok else "FAIL ") + detail,
            transform=ax.transAxes, va="top", ha="left", fontsize=8, color="white",
            bbox=dict(boxstyle="round", fc=color, ec="none", alpha=0.9))


def verify_ours(out_path):
    cfg = SYSTEM_CONFIG
    tb = np.arange(T)
    fig, axes = plt.subplots(2, 3, figsize=(17, 9))

    # 1) i_sat bit-shift zones
    ax = axes[0, 0]
    algo = OursAdaptiveGlare(); algo._N_pulses = 10000
    bins = np.array([[13, 40, 60]])
    i_sat = algo._i_sat(bins)[0]
    exp = [10000 >> 2, 10000 >> 4, 10000 >> 6]
    ax.bar(["near 5m\n(N>>2)", "mid 15m\n(N>>4)", "far 22m\n(N>>6)"], i_sat, color="steelblue")
    for i, e in enumerate(exp):
        ax.plot([i - 0.4, i + 0.4], [e, e], 'r--')
    ax.set_title("check 1: i_sat bit-shift zones")
    ax.set_ylabel("I_sat (counts)")
    _tag(ax, list(i_sat) == exp, f"i_sat={list(i_sat.astype(int))} == N>>2/4/6")

    # 2) top-2 + refine positions
    ax = axes[0, 1]
    h = _two_echo_hist(2, 2, 13, 40, 8000, 800)
    S = algo._sliding_com_sum(h)
    p1i, p1v, p2i, p2v = algo._top2_peaks(S, np.full((2, 2), 150.0))
    rb1 = int(algo._refine_bin(h, p1i)[0, 0]); rb2 = int(algo._refine_bin(h, p2i)[0, 0])
    ax.bar(tb, h[0, 0], width=1.0, color="0.7")
    ax.axvline(rb1, color="crimson", lw=2, label=f"peak1 -> bin{rb1}")
    ax.axvline(rb2, color="navy", lw=2, ls="--", label=f"peak2 -> bin{rb2}")
    ax.set_title("check 2: top-2 search + position refine")
    ax.set_xlabel("time bin"); ax.legend(fontsize=8)
    _tag(ax, rb1 == 13 and rb2 == 40, f"peak1=bin{rb1}, peak2=bin{rb2}")

    # 3) glare recovery on clean two-echo
    ax = axes[0, 2]
    h = _two_echo_hist(8, 8, 13, 40, 8000, 800)
    fr = OursAdaptiveGlare().run(h, dict(cfg, H=8, W=8))
    inner_glare = fr.glare_flag[1:-1, 1:-1].all()
    depth_ok = np.allclose(fr.depth_map[1:-1, 1:-1], bin_to_meter(40), atol=bin_to_meter(1))
    ax.bar(tb, h[4, 4], width=1.0, color="0.7")
    ax.axvline(13, color="crimson", lw=2, label="peak1 (HR ghost)")
    ax.axvline(40, color="navy", lw=2, ls="--", label="peak2 (background)")
    ax.set_title("check 3: glare recovery (clean 2-echo)")
    ax.set_xlabel("time bin"); ax.legend(fontsize=8)
    _tag(ax, inner_glare and depth_ok,
         f"glare on interior, depth={fr.depth_map[4,4]:.1f}m=bin40 (bg recovered)")

    # 4) no glare on single echo
    ax = axes[1, 0]
    h = np.full((8, 8, T), 20.0); h[:, :, 40] = 800.0
    fr = OursAdaptiveGlare().run(h, dict(cfg, H=8, W=8))
    ok = (not fr.glare_flag.any()) and np.allclose(fr.depth_map, bin_to_meter(40), atol=bin_to_meter(1))
    ax.bar(tb, h[4, 4], width=1.0, color="0.7")
    ax.axvline(40, color="navy", lw=2)
    ax.set_title("check 4: single echo -> no glare")
    ax.set_xlabel("time bin")
    _tag(ax, ok, f"glare_flag sum={int(fr.glare_flag.sum())}, depth=bin40")

    # 5) weak near peak (not saturated) -> no recovery
    ax = axes[1, 1]
    h = _two_echo_hist(8, 8, 13, 40, 400, 200)
    fr = OursAdaptiveGlare().run(h, dict(cfg, H=8, W=8))
    ok = (not fr.glare_flag.any()) and np.allclose(fr.depth_map[1:-1, 1:-1], bin_to_meter(13), atol=bin_to_meter(1))
    ax.bar(tb, h[4, 4], width=1.0, color="0.7")
    ax.axvline(13, color="crimson", lw=2, label="near (not saturated)")
    ax.axvline(40, color="navy", lw=2, ls="--", label="far")
    ax.set_title("check 5: near not saturated -> keep near")
    ax.set_xlabel("time bin"); ax.legend(fontsize=8)
    _tag(ax, ok, f"glare sum={int(fr.glare_flag.sum())}, depth=bin13 (no false recovery)")

    # 6) neighbors misaligned -> cond_C blocks glare
    ax = axes[1, 2]
    rng = np.random.RandomState(0)
    h = np.full((8, 8, T), 20.0)
    for i in range(8):
        for j in range(8):
            h[i, j, rng.choice([8, 13, 18, 23])] = 8000
            h[i, j, 40] = 800
    fr = OursAdaptiveGlare().run(h, dict(cfg, H=8, W=8))
    frac = fr.glare_flag.mean()
    im = ax.imshow(fr.glare_flag, cmap="hot", vmin=0, vmax=1)
    ax.set_title("check 6: misaligned neighbors -> cond_C blocks")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    _tag(ax, frac < 0.5, f"glare fraction={frac:.2f} < 0.5 (spatial corr. gates)")

    fig.suptitle("OURS mechanism verification (tests/test_ours.py) - 7 checks", fontsize=13)
    plt.tight_layout()
    plt.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)


def verify_b1(out_path):
    cfg = SYSTEM_CONFIG
    tb = np.arange(T)
    sim = Simulator(cfg, OPTICS_CONFIG)
    beam = horizontal_beam_profile(cfg)
    central = (beam > 0.1)[None, :] & np.ones((cfg['H'], 1), bool)
    fig, axes = plt.subplots(2, 3, figsize=(17, 9))

    # 1) argmax picks known peak
    ax = axes[0, 0]
    h = np.full((4, 4, T), 5.0); h[:, :, 30] = 1000.0
    fr = B1StrongestEcho(noise_threshold=50.0).run(h, dict(cfg, H=4, W=4))
    ok = np.allclose(fr.depth_map, bin_to_meter(30)) and fr.valid_mask.all()
    ax.bar(tb, h[0, 0], width=1.0, color="0.7"); ax.axvline(30, color="crimson", lw=2)
    ax.set_title("check 1: argmax picks peak bin30"); ax.set_xlabel("time bin")
    _tag(ax, ok, f"depth={fr.depth_map[0,0]:.2f}m = bin30")

    # 2) noise threshold -> invalid
    ax = axes[0, 1]
    h = np.full((4, 4, T), 10.0)
    fr = B1StrongestEcho(noise_threshold=50.0).run(h, dict(cfg, H=4, W=4))
    ok = (not fr.valid_mask.any()) and np.isnan(fr.depth_map).all()
    ax.bar(tb, h[0, 0], width=1.0, color="0.7"); ax.axhline(50, color="crimson", ls="--", label="threshold")
    ax.set_title("check 2/3: below threshold -> invalid, glare=0")
    ax.set_xlabel("time bin"); ax.legend(fontsize=8)
    _tag(ax, ok and not fr.glare_flag.any(), f"valid={int(fr.valid_mask.sum())}, all depth=nan, glare=0")

    # 3) latency/flops positive
    ax = axes[0, 2]
    fr = B1StrongestEcho().run(np.full((4, 4, T), 100.0), dict(cfg, H=4, W=4))
    ax.axis("off")
    ax.set_title("check 5: latency & flops")
    ax.text(0.1, 0.6, f"latency_us = {fr.latency_us:.0f}\nflops = {fr.flops:,}", fontsize=12)
    _tag(ax, fr.latency_us > 0 and fr.flops > 0, "both > 0")

    # 4) flat scene central RMSE bin-quantization-limited
    ax = axes[1, 0]
    res = sim.run(s1_flat_background(cfg))
    fr = B1StrongestEcho().run(res.histogram, cfg)
    err = fr.depth_map - res.ground_truth.true_distance
    m = fr.valid_mask & np.isfinite(err) & central
    rmse = float(np.sqrt((err[m] ** 2).mean()))
    im = ax.imshow(np.where(central, fr.depth_map, np.nan), cmap="viridis")
    ax.set_title("check 6: S1 flat, central region"); fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    _tag(ax, rmse < 0.20, f"central RMSE={rmse*100:.1f}cm < 20cm (bin-quant limited)")

    # 5) ghosts in glare halo
    ax = axes[1, 1]
    res = sim.run(s2_single_hr(cfg))
    fr = B1StrongestEcho().run(res.histogram, cfg)
    gt = res.ground_truth
    halo = gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel) & central
    med = float(np.nanmedian(np.abs(fr.depth_map - gt.true_distance)[halo]))
    im = ax.imshow(fr.depth_map, cmap="viridis")
    ax.set_title("check 7: B1 ghosts in glare halo (S2)"); fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    _tag(ax, med > 1.0, f"halo median |err|={med:.1f}m > 1m (ghosts)")

    axes[1, 2].axis("off")
    fig.suptitle("B1 mechanism verification (tests/test_b1_strongest.py) - 7 checks", fontsize=13)
    plt.tight_layout()
    plt.savefig(out_path, dpi=120, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    sys.path.insert(0, ".")
    d = get_debug_dir("verify")
    o1 = os.path.join(d, "verify_ours_checks.png")
    o2 = os.path.join(d, "verify_b1_checks.png")
    verify_ours(o1)
    verify_b1(o2)
    print("[verify_figures] saved:")
    print(f"  {o1}")
    print(f"  {o2}")
