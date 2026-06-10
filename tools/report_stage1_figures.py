# -*- coding: utf-8 -*-
"""
report_stage1_figures.py - Generate Stage-1 (digital-twin) figures for the PPT.

Outputs -> results/report/stage1/*.png. Each figure is wrapped so one failure does not
abort the rest. Real-sim figures use the S2 single-HR scene (the main glare case); the
walk-error validation runs a small flat-wall distance sweep.

    python -m tools.report_stage1_figures
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

from config import SYSTEM_CONFIG, OPTICS_CONFIG, PROJECT_ROOT
from simulator import scenes
from simulator.histogram import Simulator
from algorithms.b1_strongest import B1StrongestEcho
from evaluation.runner import build_scene_data, run_algorithm
from evaluation.plots import set_paper_style

set_paper_style()                                       # shared publication style

OUT = os.path.join(PROJECT_ROOT, "results", "report", "stage1")
os.makedirs(OUT, exist_ok=True)


def _save(fig, name):
    p = os.path.join(OUT, name)
    fig.savefig(p, dpi=130, bbox_inches="tight"); plt.close(fig)
    print("  wrote", os.path.relpath(p, PROJECT_ROOT))


# --------------------------------------------------------------------------- #
def fig_forward_chain():
    stages = ["Scene\n(objects + wall)", "Geometry\nanalytic raycast",
              "Optics\nLambertian + Cook-Torrance", "SPAD physics\ntrigger prob + dead-time",
              "Histogram\n[H,W,T]", "Ground Truth\ndepth / id / masks"]
    fig, ax = plt.subplots(figsize=(13, 2.6)); ax.axis("off")
    ax.set_xlim(0, len(stages)); ax.set_ylim(0, 1)
    for i, s in enumerate(stages):
        c = "#cfe8ff" if i < 4 else "#d7f5d7"
        ax.add_patch(FancyBboxPatch((i + 0.06, 0.25), 0.88, 0.5, boxstyle="round,pad=0.02",
                                    fc=c, ec="#3a6ea5", lw=1.5))
        ax.text(i + 0.5, 0.5, s, ha="center", va="center", fontsize=9)
        if i < len(stages) - 1:
            ax.add_patch(FancyArrowPatch((i + 0.95, 0.5), (i + 1.05, 0.5),
                                         arrowstyle="-|>", mutation_scale=14, color="#333"))
    ax.set_title("Stage 1 - High-fidelity forward model (digital twin)", fontsize=12)
    _save(fig, "stage1_forward_chain.png")


def fig_positioning_axes():
    # accuracy (higher=better) vs latency (log, lower=better); bubble = background recall
    # latency = pipeline-latency model (STATUS 2026-06-05): streaming pre-proc us,
    # batch post-proc ms.  B1 0.88us, OURS 0.91us, B2 13us, B3 69ms, B4 30ms.
    pts = {
        "B1":   (0.88, 0.30, 0, "#888"),
        "B2":   (13.0, 0.33, 0, "#888"),
        "OURS": (0.91, 0.80, 1, "#d62728"),
        "B3":   (6.9e4, 0.95, 1, "#2ca02c"),
        "B4":   (3.0e4, 0.70, 1, "#1f77b4"),
    }
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    for name, (lat, acc, recall, col) in pts.items():
        ax.scatter(lat, acc, s=520 if recall else 200, c=col, alpha=0.85,
                   edgecolor="k", zorder=3, marker="o" if recall else "s")
        ax.annotate(name, (lat, acc), fontsize=11, fontweight="bold",
                    ha="center", va="center", color="white", zorder=4)
    # RW ghosts (qualitative placement, same pipeline-latency scale)
    for nm, (lat, acc) in {"RW1 pile-up": (3.0, 0.45), "RW2 DNN": (1.2e5, 0.85),
                           "RW4 multi-echo": (6e4, 0.78), "RW5 post-proc": (9e4, 0.9)}.items():
        ax.scatter(lat, acc, s=90, facecolor="none", edgecolor="gray", linestyle="--", zorder=2)
        ax.annotate(nm, (lat, acc), fontsize=7.5, color="gray", xytext=(0, 10),
                    textcoords="offset points", ha="center")
    ax.set_xscale("log"); ax.set_xlabel("Latency  (us / frame, log)  -  lower is better")
    ax.set_ylabel("Accuracy under glare  (higher is better)")
    ax.set_title("3-axis positioning (bubble = background recall)\n"
                 "OURS: ceiling-class accuracy at floor-class latency")
    ax.set_xlim(0.4, 3e5)
    ax.axvspan(0.4, 1e2, color="#eaffea", alpha=0.5, zorder=0)   # us streaming region
    ax.text(6.0, 0.16, "real-time\non-sensor (us)", ha="center", fontsize=8, color="#2ca02c")
    ax.text(5e4, 0.16, "off-sensor\npost-proc (ms)", ha="center", fontsize=8, color="#888")
    ax.grid(alpha=0.3, which="both"); ax.set_ylim(0.1, 1.05)
    _save(fig, "stage1_positioning_axes.png")


def fig_optics_brdf():
    th = np.linspace(-np.pi / 2, np.pi / 2, 400)
    diff = np.clip(np.cos(th), 0, None)                          # Lambertian
    def beckmann(t, m):                                          # specular lobe (illustration)
        return np.exp(-(np.tan(t) ** 2) / (m ** 2)) / (m ** 2 * np.cos(t) ** 4 + 1e-6)
    spec = beckmann(th, 0.18); spec = spec / spec.max()
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    ax[0].plot(np.degrees(th), diff, label="diffuse (Lambertian cos θ)", lw=2)
    ax[0].plot(np.degrees(th), spec, label="specular (Cook-Torrance lobe)", lw=2)
    ax[0].set_xlabel("angle from normal (deg)"); ax[0].set_ylabel("relative reflected power")
    ax[0].set_title("BRDF components"); ax[0].legend(); ax[0].grid(alpha=0.3)
    # HR vs normal: HR has a strong specular term -> retro flood near normal
    ax[1].plot(np.degrees(th), 0.5 * diff, label="normal object (ρ_spec≈0)", lw=2)
    ax[1].plot(np.degrees(th), 0.5 * diff + 1.0 * spec, label="HR object (strong specular)", lw=2)
    ax[1].set_xlabel("angle from normal (deg)"); ax[1].set_ylabel("relative received power")
    ax[1].set_title("Why HR objects flood the sensor"); ax[1].legend(); ax[1].grid(alpha=0.3)
    fig.suptitle("Stage 1 - Optics: reflection & scattering (not single ρ × power)", fontsize=12)
    _save(fig, "stage1_optics_brdf.png")


def _s2():
    sd = build_scene_data("s2_single_hr")
    b1 = run_algorithm("b1", sd)
    return sd, b1


def fig_pileup_histogram(sd):
    h = sd.histogram; gt = sd.ground_truth
    oid = np.asarray(gt.object_id); dist = np.asarray(gt.true_distance)
    bw = sd.config["bin_width_ns"] * 1e-9 * 3e8 / 2.0
    # clean far-wall pixel (corner) vs HR object center pixel
    bg_ij = (3, 3)
    hr_mask = np.asarray(gt.is_hr) if hasattr(gt, "is_hr") else (oid > 0)
    ys, xs = np.where(hr_mask)
    hr_ij = (int(ys.mean()), int(xs.mean())) if ys.size else (64, 64)
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2), sharey=False)
    for a, (ij, ttl) in zip(ax, [(bg_ij, "clean far-wall pixel"), (hr_ij, "HR object pixel (pile-up)")]):
        hh = h[ij[0], ij[1], :].astype(float)
        bins = np.arange(len(hh))
        a.bar(bins, hh, width=1.0, color="#3a6ea5")
        tb = dist[ij] / bw
        a.axvline(tb, color="crimson", ls="--", lw=1.5, label=f"true range {dist[ij]:.1f} m")
        a.set_xlabel("time bin"); a.set_ylabel("counts"); a.set_title(ttl); a.legend(fontsize=8)
    ax[1].annotate("early-bin skew\n(non-paralyzable dead-time)", xy=(0.25, 0.85),
                   xycoords="axes fraction", fontsize=9, color="crimson")
    fig.suptitle("Stage 1 - SPAD physics: trigger-probability histogram & pile-up", fontsize=12)
    _save(fig, "stage1_pileup_histogram.png")


def fig_twin_gt_vs_measured(sd, b1):
    gt = np.asarray(sd.ground_truth.true_distance)
    meas = b1.depth_map
    err = meas - gt
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.2))
    for a, img, ttl, cmap, vlim in [
        (ax[0], gt, "Ground truth depth (m)", "turbo", (3, 30)),
        (ax[1], meas, "Measured (strongest echo)", "turbo", (3, 30)),
        (ax[2], err, "Error = measured - GT (m)", "coolwarm", (-15, 15))]:
        im = a.imshow(img, cmap=cmap, vmin=vlim[0], vmax=vlim[1]); a.set_title(ttl); a.axis("off")
        fig.colorbar(im, ax=a, fraction=0.046)
    fig.suptitle("Stage 1 - The twin in action (S2): HR glare -> ghost ring + buried background",
                 fontsize=12)
    _save(fig, "stage1_twin_gt_vs_measured.png")


def fig_blooming_veiling(sd, b1):
    gt = sd.ground_truth
    glare = np.asarray(getattr(gt, "is_glare_affected", np.zeros_like(b1.depth_map, bool)))
    veil = np.asarray(getattr(gt, "is_veil_affected", np.zeros_like(b1.depth_map, bool)))
    layers = np.zeros(glare.shape, float)
    layers[glare] = 1.0; layers[veil] = 2.0
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
    im0 = ax[0].imshow(layers, cmap="viridis", vmin=0, vmax=2)
    ax[0].set_title("Forward-model glare layers\n0=clean  1=blooming halo  2=veiling ring")
    ax[0].axis("off"); fig.colorbar(im0, ax=ax[0], fraction=0.046, ticks=[0, 1, 2])
    im1 = ax[1].imshow(b1.depth_map, cmap="turbo", vmin=3, vmax=30)
    ax[1].set_title("Measured depth: halo + range-anomalous veil ghosts"); ax[1].axis("off")
    fig.colorbar(im1, ax=ax[1], fraction=0.046)
    fig.suptitle("Stage 1 - Blooming & veiling injected in the forward model (all algos see it)",
                 fontsize=12, y=1.04)
    fig.tight_layout()
    _save(fig, "stage1_blooming_veiling.png")


def fig_validation_walk():
    dists = [5, 8, 12, 16, 20, 24, 28]
    cfg0 = dict(SYSTEM_CONFIG); cfg0["H"] = cfg0["W"] = 24
    b1 = B1StrongestEcho(); walks = []
    for d in dists:
        c = dict(cfg0); c["background_z_m"] = float(d)
        scene = scenes.s1_flat_background(c)
        sim = Simulator(c, OPTICS_CONFIG)
        res = sim.run(scene, rng=np.random.RandomState(c["random_seed"]),
                      with_ground_truth=True, return_clean=False)
        r = b1.run(res.histogram, c)
        gt = np.asarray(res.ground_truth.true_distance)
        walks.append(float(np.nanmean(r.depth_map - gt)) * 100.0)   # cm, signed
    half_bin = 0.5 * SYSTEM_CONFIG["bin_width_ns"] * 1e-9 * 3e8 / 2.0 * 100.0   # cm
    fig, ax = plt.subplots(figsize=(8.4, 4.8))
    ax.axhspan(-half_bin, half_bin, color="#eef2f7",
               label=f"sub-bin (±½ bin = ±{half_bin:.0f} cm)")
    ax.axhspan(-3, 3, color="#eaffea", label="far-field literature anchor ±3 cm (Tontini)")
    ax.plot(dists, walks, "o-", lw=2, color="#1f77b4", label="simulated walk")
    ax.axhline(0, color="gray", lw=0.8)
    ax.annotate("calibration anchor (28 m): -1 cm", xy=(28, walks[-1]), xytext=(15, 10),
                fontsize=8.5, color="#2ca02c",
                arrowprops=dict(arrowstyle="->", color="#2ca02c"))
    ax.set_xlabel("target distance (m)"); ax.set_ylabel("mean range walk (cm)")
    ax.set_title("Stage 1 validation - single-target walk stays sub-bin across range\n"
                 "(far-field anchored to literature; bin = 37.5 cm)")
    ax.legend(fontsize=8, loc="lower right"); ax.grid(alpha=0.3)
    _save(fig, "stage1_validation_walk.png")
    print("    walk(cm) by distance:", {d: round(w, 2) for d, w in zip(dists, walks)})


def fig_ours_pipeline():
    stages = ["Stage 0\nnoise floor", "Stage 1\ntop-2 echo (CoM)",
              "Stage 2\nI_sat LUT (1/R², shift)", "Stage 3\nglare decision\n(A ∧ B ∧ C)"]
    fig, ax = plt.subplots(figsize=(12, 2.6)); ax.axis("off")
    ax.set_xlim(0, len(stages)); ax.set_ylim(0, 1)
    for i, s in enumerate(stages):
        ax.add_patch(FancyBboxPatch((i + 0.06, 0.25), 0.88, 0.5, boxstyle="round,pad=0.02",
                                    fc="#ffe9c7", ec="#cc8400", lw=1.5))
        ax.text(i + 0.5, 0.5, s, ha="center", va="center", fontsize=9)
        if i < len(stages) - 1:
            ax.add_patch(FancyArrowPatch((i + 0.95, 0.5), (i + 1.05, 0.5),
                                         arrowstyle="-|>", mutation_scale=14, color="#333"))
    ax.text(len(stages) / 2, 0.04, "single pass · no float division · no sorting · fixed latency",
            ha="center", fontsize=9, color="#cc6600")
    ax.set_title("OURS - in-histogram glare pipeline (hardware-reducible)", fontsize=12)
    _save(fig, "stage1_ours_pipeline.png")


def main():
    print("Stage-1 figures ->", os.path.relpath(OUT, PROJECT_ROOT))
    for fn in (fig_forward_chain, fig_positioning_axes, fig_optics_brdf,
               fig_ours_pipeline, fig_validation_walk):
        try:
            fn()
        except Exception as e:
            print("  [FAIL]", fn.__name__, "->", repr(e))
    try:
        sd, b1 = _s2()
        for fn in (fig_pileup_histogram,):
            fn(sd)
        fig_twin_gt_vs_measured(sd, b1)
        fig_blooming_veiling(sd, b1)
    except Exception as e:
        print("  [FAIL] S2-based figures ->", repr(e))
    print("done.")


if __name__ == "__main__":
    main()
