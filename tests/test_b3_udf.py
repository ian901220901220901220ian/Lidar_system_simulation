# -*- coding: utf-8 -*-
"""test_b3_udf.py - B3 UDF multi-echo point-cloud post-processing validation (CLAUDE.md 5.4)."""
import numpy as np
import pytest

from config import SYSTEM_CONFIG, OPTICS_CONFIG
from algorithms.base import AlgorithmCategory
from algorithms.b1_strongest import B1StrongestEcho
from algorithms.b3_udf import B3Udf
from simulator.scenes import s1_flat_background, s2_single_hr
from simulator.histogram import Simulator


def _rmse(fr, gt, mask=None):
    e = fr.depth_map - gt.true_distance
    m = fr.valid_mask & np.isfinite(gt.true_distance) & np.isfinite(e)
    if mask is not None:
        m = m & mask
    return float(np.sqrt((e[m] ** 2).mean())) if m.any() else float("nan")


def test_category_is_post():
    assert B3Udf().category == AlgorithmCategory.POST_PROCESSING


@pytest.fixture(scope="module")
def sim():
    return Simulator(SYSTEM_CONFIG, OPTICS_CONFIG)


@pytest.fixture(scope="module")
def s2(sim):
    return sim.run(s2_single_hr(SYSTEM_CONFIG), with_ground_truth=True)


def test_beats_b1_on_glare_scene(s2):
    # the whole point of B3: cleaning B1's glare ghosts -> lower depth RMSE than B1.
    b1 = B1StrongestEcho().run(s2.histogram, SYSTEM_CONFIG)
    b3 = B3Udf().run(s2.histogram, SYSTEM_CONFIG)
    assert _rmse(b3, s2.ground_truth) < _rmse(b1, s2.ground_truth)


def test_recovers_background_in_halo(s2):
    # on the HR blooming halo (background pixels with a near ghost), B3 must recover the
    # background: it has a multi-echo background return there. glare_flag marks recoveries.
    gt = s2.ground_truth
    b3 = B3Udf().run(s2.histogram, SYSTEM_CONFIG)
    halo = gt.is_glare_affected & (gt.object_id == 0) & (~gt.is_mixed_pixel)
    assert b3.glare_flag.sum() > 0, "B3 should recover some ghost pixels"
    # recovered halo depth should be close to the background (not the near ghost)
    err = np.abs(b3.depth_map - gt.true_distance)[halo & b3.valid_mask]
    assert np.nanmedian(err) < 1.0


def test_preserves_opaque_object(s2):
    # a solid opaque object OCCLUDES the background -> no background echo -> must be KEPT
    # (not erased to the plane). Its depth stays near, not at the 28 m wall.
    gt = s2.ground_truth
    b3 = B3Udf().run(s2.histogram, SYSTEM_CONFIG)
    objbody = (gt.object_id == 1) & (~gt.is_mixed_pixel)
    # almost no object-body pixel should be flagged as recovered-to-background
    assert b3.glare_flag[objbody].mean() < 0.05
    assert _rmse(b3, gt, objbody) < 1.0      # object depth preserved (near, accurate)


def test_does_not_disturb_flat_background(sim):
    # S1 (flat wall, no glare): B3 must not overwrite accurate background with a worse plane
    # estimate -> stays as good as B1.
    res = sim.run(s1_flat_background(SYSTEM_CONFIG), with_ground_truth=True)
    b1 = B1StrongestEcho().run(res.histogram, SYSTEM_CONFIG)
    b3 = B3Udf().run(res.histogram, SYSTEM_CONFIG)
    assert _rmse(b3, res.ground_truth) < _rmse(b1, res.ground_truth) + 0.02
    assert b3.glare_flag.sum() == 0          # nothing to recover on a clean wall


def test_latency_exceeds_b1(s2):
    # B3 is ms-level post-processing (multi-echo extraction + MSAC) -> latency >> B1.
    b1 = B1StrongestEcho().run(s2.histogram, SYSTEM_CONFIG)
    b3 = B3Udf().run(s2.histogram, SYSTEM_CONFIG)
    assert b3.latency_us > b1.latency_us
    assert b3.flops > b1.flops
