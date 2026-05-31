# -*- coding: utf-8 -*-
"""test_ground_truth.py — GroundTruth 結構驗證 (§6.4)。"""
import numpy as np
import pytest

from config import SYSTEM_CONFIG
from simulator.scene import Scene, Background, make_box
from simulator.geometry import raycast_scene, make_intrinsics
from simulator.ground_truth import build_ground_truth


@pytest.fixture(scope="module")
def gt():
    # HR 方塊略偏離光軸 (~2.5px),避免完美格點對齊 (對齊時邊緣落在像素邊界 → 0 混合像素)。
    # 尺寸依 FOV 縮放使約 24px 寬、四周留背景。
    cfg = SYSTEM_CONFIG
    intr = make_intrinsics(cfg)
    offset_x = 2.5 / intr.fx * 5.0          # 5m 處約 2.5 px 的橫向偏移 (避免格點對齊)
    size = 28 * 5.0 / intr.fx               # 5m 處約 28px 寬
    sc = Scene("gt_test", Background(z_m=cfg['background_z_m'], rho_diffuse=0.5, roughness=0.5))
    sc.add(make_box(1, [offset_x, 0.0, 5.0], [size, size, 0.5], 0.6, 0.35, 0.08, "HR"))
    rc = raycast_scene(sc, cfg)
    return build_ground_truth(sc, rc, cfg)


def test_objects_present(gt):
    assert set(np.unique(gt.object_id)) == {0, 1}


def test_hr_flag(gt):
    # HR 方塊 ρ=0.95 > 0.7;背景 ρ=0.5 非 HR
    assert gt.is_hr[gt.object_id == 1].all()
    assert not gt.is_hr[gt.object_id == 0].any()


def test_mixed_pixels_exist_and_are_minority(gt):
    n_mixed = int(gt.is_mixed_pixel.sum())
    assert n_mixed > 0
    # 混合像素應只在邊緣,遠少於總 pixel
    assert n_mixed < 0.05 * gt.is_mixed_pixel.size


def test_mixed_pixels_have_two_layers(gt):
    assert (gt.n_layers[gt.is_mixed_pixel] == 2).all()
    # 前景層 < 背景層距離
    mp = gt.is_mixed_pixel
    assert (gt.layer_distances[mp, 0] < gt.layer_distances[mp, 1]).all()


def test_glare_halo_wider_than_hr(gt):
    # is_glare_affected = HR + 水平 halo,應比純 HR 區域大
    assert gt.is_glare_affected.sum() > gt.is_hr.sum()


def test_glare_halo_is_horizontal(gt):
    # line-scan:halo 主要在水平方向擴張 (dilation ±5px),垂直幾乎不擴張
    hr_rows = np.where(gt.is_hr.any(axis=1))[0]
    glare_rows = np.where(gt.is_glare_affected.any(axis=1))[0]
    hr_cols = np.where(gt.is_hr.any(axis=0))[0]
    glare_cols = np.where(gt.is_glare_affected.any(axis=0))[0]
    vertical_expand = (hr_rows.min() - glare_rows.min()) + (glare_rows.max() - hr_rows.max())
    horizontal_expand = (hr_cols.min() - glare_cols.min()) + (glare_cols.max() - hr_cols.max())
    # 水平擴張遠大於垂直 (line-scan blooming 僅水平)
    assert horizontal_expand > vertical_expand
    assert horizontal_expand >= 8   # 兩側各約 ⌈3·1.5⌉=5px


def test_true_distance_is_foreground(gt):
    # 方塊像素的真值距離 ≈ 前景 4.75m,而非背景 15m
    box_true = gt.true_distance[gt.object_id == 1]
    assert box_true.max() < 6.0
