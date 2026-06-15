# -*- coding: utf-8 -*-
"""
make_preview_dataset.py - Generate a small FLAT preview / inference dataset: N scenes per type
(T0..T11) all in ONE folder (no per-type subfolders), each saved as a .npz (histogram + GT, so
it doubles as an inference set) plus a 2-panel preview PNG (GT depth | B1 measured depth).

Run:
    python -m tools.make_preview_dataset                 # 10 per type -> data_preview/
    python -m tools.make_preview_dataset --per_type 5 --out data_preview
"""
import argparse
import os
import numpy as np

from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter
from simulator.histogram import Simulator
from training.scene_factory import SCENE_TYPES, build_scene
from training.dataset import _GT_SAVE_FIELDS

_DEFAULT_OUT = os.path.join(SYSTEM_CONFIG.get("_root", "."), "data_preview")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per_type", type=int, default=10)
    ap.add_argument("--out", default="data_preview")
    args = ap.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    os.makedirs(args.out, exist_ok=True)
    cfg = dict(SYSTEM_CONFIG)
    sim = Simulator(cfg, OPTICS_CONFIG)
    bg_z = float(cfg["background_z_m"])
    n_total = 0

    for ti, (tkey, (folder, purpose)) in enumerate(SCENE_TYPES.items()):
        for i in range(args.per_type):
            # deterministic, distinct seed per (type, index)
            seed = 7000 + ti * 1000 + i
            rng = np.random.RandomState(seed)
            scene, factors = build_scene(tkey, rng, cfg)
            noise_rng = np.random.RandomState(seed + 500_000)
            res = sim.run(scene, rng=noise_rng, with_ground_truth=True)
            gt = res.ground_truth

            stem = f"{folder}_{i:02d}"           # e.g. T11_normal_front_hr_back_03
            # --- save .npz (histogram + GT fields) = inference-ready, flat ---
            payload = {"histogram": res.histogram, "scene_type": tkey}
            for fld in _GT_SAVE_FIELDS:
                payload[fld] = np.asarray(getattr(gt, fld))
            np.savez_compressed(os.path.join(args.out, stem + ".npz"), **payload)

            # --- preview PNG: GT depth | B1 measured depth ---
            depth_meas = bin_to_meter(np.argmax(res.histogram, axis=-1))
            gt_depth = np.where(np.isfinite(gt.true_distance), gt.true_distance, bg_z)
            fig, ax = plt.subplots(1, 2, figsize=(8.4, 4.2))
            for a, data, title in zip(ax, [gt_depth, depth_meas],
                                      ["GT depth", "B1 measured (glare/bloom)"]):
                im = a.imshow(data, cmap="turbo", vmin=3, vmax=30)
                a.set_title(title, fontsize=10); a.axis("off")
                fig.colorbar(im, ax=a, fraction=0.046, pad=0.04)
            roll = factors.get("roll_deg")
            sub = f"  roll={roll:.0f}deg" if roll is not None else ""
            fig.suptitle(f"{tkey}  {folder}  #{i:02d}{sub}\n{purpose}", fontsize=9)
            fig.tight_layout()
            fig.savefig(os.path.join(args.out, stem + ".png"), dpi=95, bbox_inches="tight")
            plt.close(fig)
            n_total += 1
        print(f"  {tkey:4s} {folder:28s} x{args.per_type}")

    print(f"\n{n_total} scenes ({len(SCENE_TYPES)} types x {args.per_type}) -> {args.out}/  "
          f"(.npz + .png each, flat)")


if __name__ == "__main__":
    main()
