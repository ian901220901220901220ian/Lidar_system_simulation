# -*- coding: utf-8 -*-
"""test_ground_truth.py - GroundTruth structure validation (6.4)."""
import numpy as np
import pytest

from config import SYSTEM_CONFIG
from simulator.scene import Scene, Background, make_box
from simulator.geometry import raycast_scene, make_intrinsics
from simulator.ground_truth import build_ground_truth


@pytest.fixture(scope="module")
def gt():
    # HR box slightly off-axis (~2.5px) to avoid perfect grid alignment (aligned edges
    # land on pixel boundaries -> 0 mixed pixels). Sized to ~28px wide with background around it.
    cfg = SYSTEM_CONFIG
    intr = make_intrinsics(cfg)
    offset_x = 2.5 / intr.fx * 5.0          # ~2.5 px lateral offset at 5m (avoid grid alignment)
    size = 28 * 5.0 / intr.fx               # ~28px wide at 5m
    sc = Scene("gt_test", Background(z_m=cfg['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    sc.add(make_box(1, [offset_x, 0.0, 5.0], [size, size, 0.5], 0.6, 0.35, 0.08, "HR"))
    rc = raycast_scene(sc, cfg)
    return build_ground_truth(sc, rc, cfg)


def test_objects_present(gt):
    assert set(np.unique(gt.object_id)) == {0, 1}


def test_hr_flag(gt):
    # HR box rho=0.95 > 0.7; background rho=0.5 is not HR
    assert gt.is_hr[gt.object_id == 1].all()
    assert not gt.is_hr[gt.object_id == 0].any()


def test_mixed_pixels_exist_and_are_minority(gt):
    n_mixed = int(gt.is_mixed_pixel.sum())
    assert n_mixed > 0
    # mixed pixels should only be at edges, far fewer than total pixels
    assert n_mixed < 0.05 * gt.is_mixed_pixel.size


def test_mixed_pixels_have_two_layers(gt):
    assert (gt.n_layers[gt.is_mixed_pixel] == 2).all()
    # foreground layer < background layer distance
    mp = gt.is_mixed_pixel
    assert (gt.layer_distances[mp, 0] < gt.layer_distances[mp, 1]).all()


def test_glare_halo_wider_than_hr(gt):
    # is_glare_affected = HR + horizontal halo, should be larger than the pure HR region
    assert gt.is_glare_affected.sum() > gt.is_hr.sum()


def test_glare_halo_is_horizontal(gt):
    # line-scan: halo expands mainly horizontally (dilation +-5px), almost none vertically
    hr_rows = np.where(gt.is_hr.any(axis=1))[0]
    glare_rows = np.where(gt.is_glare_affected.any(axis=1))[0]
    hr_cols = np.where(gt.is_hr.any(axis=0))[0]
    glare_cols = np.where(gt.is_glare_affected.any(axis=0))[0]
    vertical_expand = (hr_rows.min() - glare_rows.min()) + (glare_rows.max() - hr_rows.max())
    horizontal_expand = (hr_cols.min() - glare_cols.min()) + (glare_cols.max() - hr_cols.max())
    # horizontal expansion >> vertical (line-scan blooming is horizontal only)
    assert horizontal_expand > vertical_expand
    assert horizontal_expand >= 8   # ~ceil(3*1.5)=5px each side


def test_true_distance_is_foreground(gt):
    # box pixels' true distance ~ foreground 4.75m, not the background
    box_true = gt.true_distance[gt.object_id == 1]
    assert box_true.max() < 6.0
