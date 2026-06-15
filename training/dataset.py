# -*- coding: utf-8 -*-
"""
dataset.py - Generate and cache the structured glare dataset (CLAUDE.md 5.5, 11 stage 3).

Scenes are drawn from 11 TYPES (T0-T10, see training.scene_factory): big-picture
categories (single HR, overlap pairs, lateral pairs, multi-object, open road, negative
controls), each enforcing its defining invariant. Within a type the details (distance /
size / overlap / lateral gap / reflectivity / ambient) are randomly sampled.

Layout (one subfolder PER TYPE, so a human can verify a category at a glance):
    data/T01_single_hr/scene_00000.npz, ...   + _montage_gtdepth.png + _montage_topdown.png
    data/manifest.json    (every scene: path, type, split, factors)

Per-scene .npz (the histogram is the SUPERSET - B1/B2/OURS need it; B3/B4 derive their
multi-echo point cloud from it via base.extract_top_k_echoes, so the point cloud is NOT
stored):
    histogram, true_distance, object_id, is_hr, is_glare_affected,
    is_mixed_pixel, layer_distances

Usage:
    python -m training.dataset --num_scenes 100 --viz
    python -m training.dataset --num_scenes 5000              # full set
"""
import argparse
import json
import os
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, PROJECT_ROOT
# NOTE: simulator.histogram (Simulator) and training.scene_factory (build_scene, SCENE_TYPES)
# are imported LAZILY inside the generation/montage functions. This keeps iter_split() (the
# only thing the B4 training pipeline needs) usable without the simulator package present -
# which is what lets the slim Colab training bundle drop the whole simulator/ tree.

DEFAULT_OUT = os.path.join(PROJECT_ROOT, "data")
_NOISE_SEED_OFFSET = 1_000_000

# Weights double as the per-type counts of the planned ~7700-scene full set (T7/T8/T9 boosted
# for their new roll-angle dimension; T11 = glare-behind-a-weak-target, emphasized like T4).
DEFAULT_WEIGHTS = {"T0": 250, "T1": 850, "T2": 480, "T3": 700, "T4": 850, "T5": 450,
                   "T6": 720, "T7": 850, "T8": 450, "T9": 720, "T10": 480, "T11": 850}

_GT_SAVE_FIELDS = ("true_distance", "object_id", "is_hr", "is_glare_affected",
                   "is_mixed_pixel", "layer_distances")


def _counts_for_total(total, weights=DEFAULT_WEIGHTS):
    """Distribute `total` scenes across types proportional to weights (>=1 each non-zero)."""
    w_sum = sum(weights.values())
    counts = {t: max(1, round(total * w / w_sum)) for t, w in weights.items()}
    return counts


def _save_scene(path, hist, gt):
    arrs = {"histogram": hist.astype(np.int32)}
    for f in _GT_SAVE_FIELDS:
        v = getattr(gt, f)
        arrs[f] = v.astype(np.float32) if v.dtype.kind == "f" else v
    np.savez_compressed(path, **arrs)


def generate_dataset(num_scenes=100, out_dir=DEFAULT_OUT, seed0=0, weights=DEFAULT_WEIGHTS,
                     split=(0.7, 0.15, 0.15), vary_ambient=True, viz=False,
                     config=SYSTEM_CONFIG, optics_config=OPTICS_CONFIG, force=False, verbose=True):
    """Generate the dataset: per-type subfolders, per-type train/val/test split, manifest."""
    from simulator.histogram import Simulator
    from training.scene_factory import build_scene, SCENE_TYPES
    os.makedirs(out_dir, exist_ok=True)
    counts = _counts_for_total(num_scenes, weights)
    rng_master = np.random.RandomState(seed0)
    entries = []
    sidx = 0
    for stype, n in counts.items():
        folder = SCENE_TYPES[stype][0]
        fdir = os.path.join(out_dir, folder)
        os.makedirs(fdir, exist_ok=True)
        for k in range(n):
            geo_rng = np.random.RandomState(seed0 + sidx)
            scene, factors = build_scene(stype, geo_rng, config)
            # per-scene ambient (diversity for B4 generalization); benchmark stays fixed 3000
            amb = float(rng_master.uniform(2000, 5000)) if vary_ambient else config['ambient_kcps']
            scfg = dict(config); scfg['ambient_kcps'] = amb
            factors["ambient_kcps"] = round(amb, 0)
            path = os.path.join(fdir, f"scene_{k:05d}.npz")
            rel = f"{folder}/scene_{k:05d}.npz"   # POSIX separator: manifest must be portable (Win->Colab)
            if force or not os.path.exists(path):
                sim = Simulator(scfg, optics_config)
                noise_rng = np.random.RandomState(seed0 + sidx + _NOISE_SEED_OFFSET)
                res = sim.run(scene, rng=noise_rng, with_ground_truth=True, return_clean=False)
                _save_scene(path, res.histogram, res.ground_truth)
            # split (per type, so every type appears in every split)
            r = (k + 0.5) / n
            spl = "train" if r < split[0] else ("val" if r < split[0] + split[1] else "test")
            entries.append({"path": rel, "type": stype, "split": spl, "factors": factors})
            sidx += 1
        if verbose:
            print(f"  {stype} {folder:22s}: {n} scenes")

    manifest = {"n_scenes": len(entries), "counts": counts, "split": split,
                "vary_ambient": vary_ambient, "types": {t: SCENE_TYPES[t][1] for t in SCENE_TYPES},
                "scenes": entries}
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    if verbose:
        print(f"wrote {len(entries)} scenes -> {out_dir} (manifest.json)")
    if viz:
        _render_all_montages(out_dir, manifest, config)
    return manifest


def iter_split(data_dir, split="test"):
    """Yield (index, scene_dict) for every scene in `split` (scene_dict = npz arrays)."""
    with open(os.path.join(data_dir, "manifest.json")) as f:
        manifest = json.load(f)
    i = 0
    for e in manifest["scenes"]:
        if e["split"] != split:
            continue
        rel = e["path"].replace("\\", "/")          # tolerate Windows-generated manifests on Linux
        d = dict(np.load(os.path.join(data_dir, *rel.split("/"))))
        yield i, d
        i += 1


# --------------------------------------------------------------------------- #
# Visualization: per-type montages (GT depth + top-down schematic)
# --------------------------------------------------------------------------- #
def _render_all_montages(out_dir, manifest, config, max_per_type=12):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from training.scene_factory import SCENE_TYPES

    by_type = {}
    for e in manifest["scenes"]:
        by_type.setdefault(e["type"], []).append(e)

    for stype, ents in by_type.items():
        folder = SCENE_TYPES[stype][0]
        ents = ents[:max_per_type]
        # ---- GT depth montage ----
        ncol = min(4, len(ents)); nrow = int(np.ceil(len(ents) / ncol))
        fig, axes = plt.subplots(nrow, ncol, figsize=(3.2 * ncol, 3.0 * nrow), squeeze=False)
        for ax in axes.ravel():
            ax.axis("off")
        for ax, e in zip(axes.ravel(), ents):
            d = dict(np.load(os.path.join(out_dir, e["path"])))
            im = ax.imshow(d["true_distance"], cmap="turbo", vmin=3, vmax=30)
            ax.set_title(os.path.basename(e["path"]).replace("scene_", "").replace(".npz", ""),
                         fontsize=8)
            ax.axis("on"); ax.set_xticks([]); ax.set_yticks([])
        fig.suptitle(f"{stype} {folder} - GT depth (m)  | {SCENE_TYPES[stype][1]}", fontsize=11)
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, folder, "_montage_gtdepth.png"), dpi=100, bbox_inches="tight")
        plt.close(fig)

        # ---- top-down schematic montage (X-Z), from manifest factors + a quick GT read ----
        fig, axes = plt.subplots(nrow, ncol, figsize=(3.2 * ncol, 3.0 * nrow), squeeze=False)
        for ax in axes.ravel():
            ax.axis("off")
        for ax, e in zip(axes.ravel(), ents):
            d = dict(np.load(os.path.join(out_dir, e["path"])))
            _topdown_from_gt(ax, d, config)
            ax.set_title(os.path.basename(e["path"]).replace("scene_", "").replace(".npz", ""),
                         fontsize=8)
        fig.suptitle(f"{stype} {folder} - top-down (X-Z): red=HR  blue=normal  gray=wall", fontsize=11)
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, folder, "_montage_topdown.png"), dpi=100, bbox_inches="tight")
        plt.close(fig)
    print(f"  wrote per-type montages (_montage_gtdepth.png / _montage_topdown.png) in each folder")


def _topdown_from_gt(ax, d, config):
    """Top-down (X-Z) schematic reconstructed from the GT maps: each object_id -> a marker
    at its (mean x, mean depth), red if HR. Wall drawn as a gray line. Sensor at origin."""
    oid = d["object_id"]; dist = d["true_distance"]; is_hr = d["is_hr"]
    H, W = oid.shape
    fx = (config['W'] / 2.0) / np.tan(np.deg2rad(config['fov_x_deg'] / 2.0))
    cx = (W - 1) / 2.0
    # wall: the dominant far depth
    wall = float(np.median(dist[oid == 0])) if (oid == 0).any() else 28.0
    if wall <= 30:
        ax.plot([-3, 3], [wall, wall], color="gray", lw=3, alpha=0.6)
    ax.plot(0, 0, "k^", ms=8)                                   # sensor
    for l in np.unique(oid):
        if l == 0:
            continue
        m = oid == l
        z = float(np.median(dist[m]))
        cols = np.where(m.any(axis=0))[0]
        xm = ((cols.mean() - cx) / fx) * z                     # mean lateral pos (m)
        wpx = cols.size
        w_m = (wpx / fx) * z
        hr = bool(is_hr[m].mean() > 0.5)
        ax.plot([xm - w_m / 2, xm + w_m / 2], [z, z],
                color="crimson" if hr else "steelblue", lw=5, solid_capstyle="butt")
    ax.set_xlim(-3, 3); ax.set_ylim(0, 30); ax.set_xlabel("X (m)", fontsize=7)
    ax.set_ylabel("Z (m)", fontsize=7); ax.tick_params(labelsize=6); ax.grid(alpha=0.3)


def main():
    p = argparse.ArgumentParser(description="Generate the structured glare dataset (T0-T10).")
    p.add_argument("--num_scenes", type=int, default=100)
    p.add_argument("--output", default=DEFAULT_OUT)
    p.add_argument("--no-vary-ambient", action="store_true", help="fix ambient at config value")
    p.add_argument("--viz", action="store_true", help="render per-type montages")
    p.add_argument("--force", action="store_true", help="regenerate existing scenes")
    p.add_argument("--split", type=float, nargs=3, metavar=("TRAIN", "VAL", "TEST"),
                   default=(0.7, 0.15, 0.15),
                   help="train/val/test fractions per type (e.g. 0.7143 0.1429 0.1429 "
                        "for ~5000/1000/1000 at --num_scenes 7000)")
    args = p.parse_args()
    generate_dataset(num_scenes=args.num_scenes, out_dir=args.output, split=tuple(args.split),
                     vary_ambient=not args.no_vary_ambient, viz=args.viz, force=args.force)


if __name__ == "__main__":
    main()
