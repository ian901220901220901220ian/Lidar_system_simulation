# -*- coding: utf-8 -*-
"""
dataset.py - Generate and cache a dataset of realistic scenes (CLAUDE.md 5.5, 11 stage 3).

Each sample = one randomized automotive-flavored scene (signs / reflectors / people /
poles, see simulator.scenes.random_scene) run through the simulator, saved to disk so
verification/evaluation do not re-generate every time.

Per-scene file (compressed .npz) stores the noisy histogram + the GT fields needed by
evaluation:
    histogram          (H,W,T) int32
    true_distance      (H,W)   float32
    object_id          (H,W)   int16
    is_hr              (H,W)   bool
    is_glare_affected  (H,W)   bool
    is_mixed_pixel     (H,W)   bool
    layer_distances    (H,W,2) float32

A manifest.json records the train/val/test split and per-scene metadata (seed, name,
n_objects). Existing files are skipped unless --force.

Usage:
    python -m training.dataset --num_scenes 64 --output data/ --preview
"""

import argparse
import json
import os
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, PROJECT_ROOT
from simulator.histogram import Simulator
from simulator.scenes import random_scene

DEFAULT_OUT = os.path.join(PROJECT_ROOT, "data")
_SCENE_SEED_BASE = 1_000_000     # offset between scene-geometry RNG and sensor-noise RNG


def _scene_path(out_dir, idx):
    return os.path.join(out_dir, f"scene_{idx:05d}.npz")


def generate_dataset(num_scenes, out_dir=DEFAULT_OUT, seed0=0,
                     config=SYSTEM_CONFIG, optics_config=OPTICS_CONFIG,
                     split=(0.7, 0.1, 0.2), force=False, verbose=True):
    """
    Generate num_scenes scenes, save each as a compressed .npz, and write manifest.json.

    Args:
        num_scenes : number of scenes
        out_dir    : output directory (gitignored data/ by default)
        seed0      : base seed (scene i uses seed0+i for geometry, +base for noise)
        split      : (train, val, test) fractions
        force      : regenerate even if the file already exists
    Returns:
        manifest dict
    """
    os.makedirs(out_dir, exist_ok=True)
    sim = Simulator(config, optics_config)
    entries = []
    n_new = 0
    for i in range(num_scenes):
        scene_seed = seed0 + i
        path = _scene_path(out_dir, i)
        if os.path.exists(path) and not force:
            scene = random_scene(np.random.RandomState(scene_seed), config, name=f"rand{i}")
        else:
            geo_rng = np.random.RandomState(scene_seed)
            scene = random_scene(geo_rng, config, name=f"rand{i}")
            noise_rng = np.random.RandomState(scene_seed + _SCENE_SEED_BASE)
            res = sim.run(scene, rng=noise_rng, with_ground_truth=True, return_clean=False)
            gt = res.ground_truth
            np.savez_compressed(
                path,
                histogram=res.histogram.astype(np.int32),
                true_distance=gt.true_distance.astype(np.float32),
                object_id=gt.object_id.astype(np.int16),
                is_hr=gt.is_hr,
                is_glare_affected=gt.is_glare_affected,
                is_mixed_pixel=gt.is_mixed_pixel,
                layer_distances=gt.layer_distances.astype(np.float32),
            )
            n_new += 1
            if verbose and (n_new % 16 == 0 or i == num_scenes - 1):
                print(f"  generated {i + 1}/{num_scenes}")
        entries.append({"id": i, "file": os.path.basename(path), "seed": scene_seed,
                        "scene": scene.name, "n_objects": len(scene.objects),
                        "background_z": round(float(scene.background.z_m), 2)})

    # train/val/test split (deterministic by index order)
    n_tr = int(num_scenes * split[0])
    n_va = int(num_scenes * split[1])
    for e in entries:
        e["split"] = "train" if e["id"] < n_tr else ("val" if e["id"] < n_tr + n_va else "test")

    manifest = {"num_scenes": num_scenes, "seed0": seed0, "split_fractions": list(split),
                "config_fov_deg": config['fov_x_deg'], "background_default": config['background_z_m'],
                "entries": entries}
    with open(os.path.join(out_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    if verbose:
        print(f"[dataset] {num_scenes} scenes ({n_new} new) -> {out_dir}")
        print(f"  split: train={n_tr} val={n_va} test={num_scenes - n_tr - n_va}")
    return manifest


def load_scene(out_dir, idx):
    """Load one cached scene as a dict of arrays."""
    with np.load(_scene_path(out_dir, idx)) as d:
        return {k: d[k] for k in d.files}


def load_manifest(out_dir=DEFAULT_OUT):
    with open(os.path.join(out_dir, "manifest.json")) as f:
        return json.load(f)


def iter_split(out_dir, split):
    """Yield (idx, scene_dict) for all scenes in the given split ('train'/'val'/'test')."""
    manifest = load_manifest(out_dir)
    for e in manifest["entries"]:
        if e["split"] == split:
            yield e["id"], load_scene(out_dir, e["id"])


def describe(out_dir, idx, save_fig=True):
    """Print the contents of one cached scene (.npz is not double-clickable) and
    optionally save a viewable figure (intensity / depth / a sample histogram)."""
    d = load_scene(out_dir, idx)
    print(f"[dataset.describe] {_scene_path(out_dir, idx)}")
    print("  arrays:")
    for k in d:
        a = d[k]
        info = f"shape={a.shape} dtype={a.dtype}"
        if a.dtype != bool and a.size:
            info += f" min={a.min():.3g} max={a.max():.3g}"
        else:
            info += f" true={int(a.sum())}/{a.size}"
        print(f"    {k:18s} {info}")
    H, W = d["true_distance"].shape
    hist = d["histogram"]
    # the brightest pixel's histogram (where the strongest return is)
    py, px = np.unravel_index(hist.sum(axis=-1).argmax(), (H, W))
    top = hist[py, px]
    print(f"  brightest pixel ({py},{px}): peak count={top.max()} at bin={int(top.argmax())}; "
          f"top-3 bins={np.argsort(top)[-3:][::-1].tolist()}")
    if not save_fig:
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from config import get_debug_dir
    fig, ax = plt.subplots(1, 3, figsize=(16, 5))
    im0 = ax[0].imshow(np.log1p(hist.sum(axis=-1)), cmap="inferno")
    ax[0].set_title(f"scene {idx}: sensor intensity (log)"); ax[0].plot(px, py, 'c+', ms=12)
    fig.colorbar(im0, ax=ax[0], fraction=0.046, pad=0.04)
    im1 = ax[1].imshow(np.where(np.isfinite(d["true_distance"]), d["true_distance"], np.nan), cmap="viridis")
    ax[1].set_title("GT true_distance (m)"); fig.colorbar(im1, ax=ax[1], fraction=0.046, pad=0.04)
    ax[2].bar(np.arange(hist.shape[-1]), top, width=1.0, color="steelblue")
    ax[2].set_title(f"histogram @ brightest pixel ({py},{px})")
    ax[2].set_xlabel("time bin (0.375 m/bin)"); ax[2].set_ylabel("photon count")
    out = os.path.join(get_debug_dir("dataset"), f"dataset_scene_{idx:05d}.png")
    plt.tight_layout(); plt.savefig(out, dpi=120, bbox_inches="tight"); plt.close(fig)
    print(f"  saved figure -> {out}")


def _preview(out_dir, n=9):
    """Save a montage of the first n scenes' GT depth + sensor intensity."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from config import get_debug_dir

    cols = 3
    rows = int(np.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(4 * cols, 3.6 * rows))
    for k, ax in enumerate(np.ravel(axes)):
        if k >= n:
            ax.axis("off"); continue
        d = load_scene(out_dir, k)
        depth = np.where(np.isfinite(d["true_distance"]), d["true_distance"], np.nan)
        im = ax.imshow(depth, cmap="viridis")
        n_obj = int(d["object_id"].max())
        ax.set_title(f"scene {k}: {n_obj} obj, glare px={int(d['is_glare_affected'].sum())}", fontsize=8)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    out = os.path.join(get_debug_dir("dataset"), "dataset_preview.png")
    plt.tight_layout(); plt.savefig(out, dpi=110, bbox_inches="tight"); plt.close(fig)
    print(f"  saved preview -> {out}")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    ap = argparse.ArgumentParser(description="Generate cached scene dataset")
    ap.add_argument("--num_scenes", type=int, default=64)
    ap.add_argument("--output", type=str, default=DEFAULT_OUT)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--inspect", type=int, default=None, metavar="IDX",
                    help="describe one existing scene (do not generate)")
    args = ap.parse_args()

    if args.inspect is not None:
        describe(args.output, args.inspect)
    else:
        generate_dataset(args.num_scenes, out_dir=args.output, seed0=args.seed, force=args.force)
        if args.preview:
            _preview(args.output, n=min(9, args.num_scenes))
