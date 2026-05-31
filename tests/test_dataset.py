# -*- coding: utf-8 -*-
"""test_dataset.py - dataset generation/caching + random scene validation."""
import numpy as np

from config import SYSTEM_CONFIG
from simulator.scenes import random_scene, OBJECT_LIBRARY
from training.dataset import generate_dataset, load_scene, load_manifest


def test_random_scene_within_fov_and_nonempty():
    sc = random_scene(np.random.RandomState(3), SYSTEM_CONFIG)
    assert len(sc.objects) >= 1
    # every object's lateral center is within the FOV half-width at its distance
    half = np.tan(np.deg2rad(SYSTEM_CONFIG['fov_x_deg'] / 2))
    for o in sc.objects:
        x, _y, z = o.position
        assert abs(x) <= z * half + 1e-6


def test_generate_and_load_roundtrip(tmp_path):
    out = str(tmp_path)
    m = generate_dataset(3, out_dir=out, seed0=0, verbose=False)
    assert m["num_scenes"] == 3 and len(m["entries"]) == 3
    d = load_scene(out, 0)
    H, W, T = SYSTEM_CONFIG['H'], SYSTEM_CONFIG['W'], SYSTEM_CONFIG['T']
    assert d["histogram"].shape == (H, W, T)
    assert d["true_distance"].shape == (H, W)
    assert d["layer_distances"].shape == (H, W, 2)
    assert d["histogram"].max() <= SYSTEM_CONFIG['laser_pulses']


def test_split_assigned(tmp_path):
    out = str(tmp_path)
    generate_dataset(10, out_dir=out, seed0=0, verbose=False, split=(0.7, 0.1, 0.2))
    m = load_manifest(out)
    splits = [e["split"] for e in m["entries"]]
    assert splits.count("train") == 7 and splits.count("val") == 1 and splits.count("test") == 2


def test_caching_skips_existing(tmp_path):
    out = str(tmp_path)
    generate_dataset(2, out_dir=out, seed0=0, verbose=False)
    import os
    p = os.path.join(out, "scene_00000.npz")
    mtime = os.path.getmtime(p)
    generate_dataset(2, out_dir=out, seed0=0, verbose=False)   # second run, no --force
    assert os.path.getmtime(p) == mtime   # file untouched (cached)
