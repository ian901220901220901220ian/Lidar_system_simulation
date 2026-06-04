# -*- coding: utf-8 -*-
"""
metrics.py - All evaluation metric computations (CLAUDE.md 8).

Every metric is a pure function of an algorithm output (FrameResult) plus a
ground-truth view. The GT view only needs the fields that the dataset .npz also
stores, so the same metrics run on both paths:

  - dataset path : np.load(scene.npz) -> dict (training/dataset.py)
  - simulator path: SimulationResult.ground_truth (a GroundTruth dataclass)

Required GT fields (subset shared by both sources):
    true_distance      (H,W)   float, nearest surface (foreground), meters
    object_id          (H,W)   int,   0 = background
    is_hr              (H,W)   bool
    is_glare_affected  (H,W)   bool
    is_mixed_pixel     (H,W)   bool
    layer_distances    (H,W,2) float, [foreground, background] meters

Distance unit is meters throughout. Invalid predicted pixels are np.nan in
FrameResult.depth_map (set by FrameResult.__post_init__).

FAIRNESS (coverage):
    An algorithm that marks pixels invalid (e.g. OURS abstaining at high ambient)
    is otherwise NOT penalized, because depth errors only count over valid pixels.
    Comparing two algorithms with different valid fractions over their OWN valid
    sets is apples-to-oranges. So:
      - valid_fraction reports coverage (how much was abstained).
      - every depth-comparison metric accepts a common_mask; the runner passes the
        intersection of all compared algorithms' valid masks, so each algorithm is
        scored on the SAME pixels. compute_all(..., common_mask=...) threads it in.

Metric table (CLAUDE.md 8):
    depth_rmse            all (common-valid) pixels
    depth_rmse_mixed      blooming-contaminated region   (OURS home turf)
    depth_rmse_edge       geometric HR edges (over-recovery diagnostic)
    background_recall     glare pixels with a real background layer recovered
    miou                  depth-derived object segmentation vs object_id
    ghost_point_count     |err| > GHOST_THR_M pixels
    blooming_width        HR-edge outward ghost extent (px / affected row)
    edge_mae              HR edge +-EDGE_BAND_PX depth MAE
    valid_fraction        coverage (fraction of pixels marked valid)
    latency_us, flops     taken straight from FrameResult
"""

from __future__ import annotations
from types import SimpleNamespace
import numpy as np
from scipy.ndimage import binary_dilation, binary_erosion

# --- default tolerances (meters / pixels). 1 bin = 0.375 m at bin_width 2.5ns ---
GHOST_THR_M = 0.5        # |pred - true| above this = ghost point (CLAUDE.md 8)
MATCH_TOL_M = 0.75       # "matches this distance" tolerance (~2 bins, OURS delta_T)
EDGE_BAND_PX = 3         # HR edge +- band for Edge MAE (CLAUDE.md 8)

# GT fields a metric view must expose.
_GT_FIELDS = ("true_distance", "object_id", "is_hr", "is_glare_affected",
              "is_mixed_pixel", "layer_distances")


def as_gt_view(source) -> SimpleNamespace:
    """
    Normalize a GT source into a namespace exposing _GT_FIELDS.

    Accepts a dict (dataset .npz, via dict(np.load(...))) or any object that
    already has the attributes (GroundTruth dataclass). Missing optional fields
    are tolerated by the metrics that don't need them.
    """
    if isinstance(source, dict):
        return SimpleNamespace(**{k: source[k] for k in _GT_FIELDS if k in source})
    return source  # GroundTruth dataclass already has these attributes


# --------------------------------------------------------------------------- #
# Shared masks
# --------------------------------------------------------------------------- #
def _scored_mask(result, gt, common_mask=None) -> np.ndarray:
    """
    Pixels usable for a depth comparison: predicted valid & both depths finite,
    optionally intersected with a cross-algorithm common_mask (fairness).
    """
    m = result.valid_mask & np.isfinite(result.depth_map) & np.isfinite(gt.true_distance)
    if common_mask is not None:
        m = m & common_mask
    return m


# --------------------------------------------------------------------------- #
# Coverage
# --------------------------------------------------------------------------- #
def valid_fraction(result) -> float:
    """Fraction of pixels the algorithm marked valid (coverage). Always own-mask."""
    return float(result.valid_mask.mean())


# --------------------------------------------------------------------------- #
# Depth accuracy
# --------------------------------------------------------------------------- #
def depth_rmse(result, gt, region_mask=None, common_mask=None) -> float:
    """
    RMSE of predicted vs true distance (m) over scored pixels.

    region_mask : optional bool (H,W) restricting the evaluation set.
    common_mask : optional cross-algorithm common valid mask (fairness).
    Returns nan if no pixel qualifies.
    """
    m = _scored_mask(result, gt, common_mask)
    if region_mask is not None:
        m = m & region_mask
    if not m.any():
        return float("nan")
    err = result.depth_map[m] - gt.true_distance[m]
    return float(np.sqrt(np.mean(err ** 2)))


def blooming_region(gt) -> np.ndarray:
    """
    The blooming-contaminated region (OURS home turf).

    = is_glare_affected & ~is_hr: pixels whose REAL surface is the background but
    whose histogram is polluted by a nearer HR object's glare ghost. Per the
    scene's true geometry the correct depth there is the background, already
    stored in true_distance ("GT matches the scene; the near object only
    contaminates it"). HR-object pixels (is_hr) are excluded - their real surface
    IS the foreground object, so there is no background to recover.
    """
    return gt.is_glare_affected & ~gt.is_hr


def depth_rmse_mixed(result, gt, common_mask=None) -> float:
    """
    Depth RMSE on the blooming-contaminated region (OURS home turf).

    Scored against true_distance (= the real background surface there). An
    algorithm that recovers the background (OURS) beats one that locks onto the
    glare ghost (B1). Geometric HR-edge over-recovery is reported separately by
    depth_rmse_edge.
    """
    return depth_rmse(result, gt, region_mask=blooming_region(gt), common_mask=common_mask)


def depth_rmse_edge(result, gt, common_mask=None) -> float:
    """
    Depth RMSE on geometric mixed pixels (is_mixed_pixel, true HR edges).

    Diagnostic, NOT a headline metric: true_distance here is the foreground HR
    object, so OURS scoring high means it OVER-recovers (dumps real edges to
    background) - the known issue pending Stage-4 ROC tuning (STATUS 5).
    """
    return depth_rmse(result, gt, region_mask=gt.is_mixed_pixel, common_mask=common_mask)


# --------------------------------------------------------------------------- #
# Background recall (OURS-exclusive capability, but defined for every algorithm)
# --------------------------------------------------------------------------- #
def background_recall(result, gt, baseline_depth=None, tol_m=MATCH_TOL_M,
                      common_mask=None) -> float:
    """
    Recovery of glare-induced depth errors on the blooming halo (OURS-exclusive).

    Region = blooming_region (is_glare_affected & ~is_hr): true surface = the
    background, but the histogram carries a nearer HR-object glare ghost.

    With a naive baseline_depth (B1 strongest-echo), the candidate set is RESTRICTED
    to pixels where that baseline is wrong (it locked onto the ghost). recall =
    fraction of those the algorithm reports correctly (within tol_m of background).
    A method with no recovery mechanism scores 0 against itself (B1 can't fix its
    own glare errors); OURS recovers them -> this is its exclusive selling point.

    Without a baseline it degrades to the raw fraction reporting background on the
    halo. Returns nan if no candidate pixel.
    """
    region = (blooming_region(gt) & result.valid_mask
              & np.isfinite(result.depth_map) & np.isfinite(gt.true_distance))
    if common_mask is not None:
        region &= common_mask
    if baseline_depth is not None:
        region &= np.isfinite(baseline_depth) & (np.abs(baseline_depth - gt.true_distance) > tol_m)
    n = int(region.sum())
    if n == 0:
        return float("nan")
    hit = np.abs(result.depth_map[region] - gt.true_distance[region]) <= tol_m
    return float(hit.mean())


# --------------------------------------------------------------------------- #
# Object segmentation mIoU (depth-derived labels vs GT object_id)
# --------------------------------------------------------------------------- #
def miou(result, gt, tol_m=MATCH_TOL_M, common_mask=None) -> float:
    """
    Mean IoU of the algorithm's depth segmentation vs GT, over DEPTH LAYERS.

    Algorithms output ONLY a depth map (no semantic labels), so "segmentation" must be
    derived from depth. The label space is therefore DEPTH LAYERS, not object_id: GT
    objects whose depths are within tol_m of each other are MERGED into one layer, because
    two objects at the SAME depth (e.g. S5's two same-range stripes) are fundamentally
    indistinguishable from a depth map. (Using object_id directly capped a PERFECT predictor
    below 100% on such scenes - a metric artifact, not algorithm error.) With depth layers a
    perfect predictor reaches ~1.0 (only mixed-pixel edges differ), so the score reflects the
    algorithm's real depth-segmentation / lateral-gap-resolving ability.

    Each pixel's predicted layer = the GT layer whose depth is nearest its predicted depth,
    within tol_m (else the background = farthest layer). tol_m = MATCH_TOL_M (0.75 m, ~2 bins)
    absorbs the systematic first-photon pile-up range walk (~0.6 m) and matches
    background_recall. IoU per layer, averaged (standard mIoU).
    """
    object_id = gt.object_id
    labels = np.unique(object_id)
    rep_depth = {}
    for lab in labels:
        d = gt.true_distance[object_id == lab]
        d = d[np.isfinite(d)]
        rep_depth[int(lab)] = float(np.median(d)) if d.size else np.inf

    # Cluster objects into DEPTH LAYERS: walking objects sorted by depth, start a new layer
    # whenever the depth gap exceeds tol_m. Same-depth objects collapse into one layer.
    layer_of = {}                                                  # object_id -> layer index
    layer_depths = []
    for obj, dep in sorted(rep_depth.items(), key=lambda kv: kv[1]):
        if layer_depths and abs(dep - layer_depths[-1]) <= tol_m:
            layer_of[obj] = len(layer_depths) - 1
        else:
            layer_depths.append(dep)
            layer_of[obj] = len(layer_depths) - 1
    layer_depths = np.array(layer_depths)
    bg_layer = int(np.argmax(layer_depths))                        # farthest layer = background/unmatched

    # GT layer map
    gt_layer = np.zeros_like(object_id, dtype=np.int64)
    for obj, L in layer_of.items():
        gt_layer[object_id == obj] = L

    H, W = object_id.shape
    pred_layer = np.full((H, W), bg_layer, dtype=np.int64)         # default = background layer
    m = result.valid_mask & np.isfinite(result.depth_map)
    if common_mask is not None:
        m = m & common_mask
    if m.any():
        pd = result.depth_map[m]                                   # (n,)
        dist = np.abs(pd[:, None] - layer_depths[None, :])         # (n, n_layer)
        nearest = dist.argmin(axis=1)
        nearest_d = dist[np.arange(pd.size), nearest]
        pred_layer[m] = np.where(nearest_d <= tol_m, nearest, bg_layer)

    ious = []
    for L in range(len(layer_depths)):
        gt_m = gt_layer == L
        pr_m = pred_layer == L
        union = np.logical_or(gt_m, pr_m).sum()
        if union == 0:
            continue
        inter = np.logical_and(gt_m, pr_m).sum()
        ious.append(inter / union)
    return float(np.mean(ious)) if ious else float("nan")


# --------------------------------------------------------------------------- #
# Ghost points
# --------------------------------------------------------------------------- #
def ghost_point_count(result, gt, thr_m=GHOST_THR_M, common_mask=None) -> int:
    """Number of scored pixels whose depth error exceeds thr_m (default 50 cm)."""
    m = _scored_mask(result, gt, common_mask)
    if not m.any():
        return 0
    err = np.abs(result.depth_map[m] - gt.true_distance[m])
    return int((err > thr_m).sum())


# --------------------------------------------------------------------------- #
# Blooming width (HR-edge outward false-object lateral extent)
# --------------------------------------------------------------------------- #
def blooming_width(result, gt, thr_m=GHOST_THR_M, common_mask=None) -> float:
    """
    Mean per-row count (px) of bloomed ghost pixels just outside HR objects.

    A bloom ghost is a glare-affected, NON-HR-surface pixel whose prediction is
    much nearer than the true (background) distance - i.e. an HR object's energy
    leaked outward and pulled the depth forward. Mean number of such pixels per
    HR-containing row (line-scan blooming spreads horizontally). 0 if no HR row.
    """
    is_hr = gt.is_hr
    hr_rows = np.where(is_hr.any(axis=1))[0]
    if hr_rows.size == 0:
        return 0.0
    valid = _scored_mask(result, gt, common_mask)
    ghost = (valid & gt.is_glare_affected & (~is_hr)
             & (result.depth_map < gt.true_distance - thr_m))   # pulled forward
    return float(ghost[hr_rows].sum(axis=1).mean())


# --------------------------------------------------------------------------- #
# Edge MAE (HR boundary +- band)
# --------------------------------------------------------------------------- #
def edge_mae(result, gt, band_px=EDGE_BAND_PX, common_mask=None) -> float:
    """
    Mean absolute depth error within +-band_px of HR object boundaries.

    Edge band = (dilate(is_hr) AND NOT erode(is_hr)) by band_px. nan if empty.
    """
    is_hr = gt.is_hr
    if not is_hr.any():
        return float("nan")
    st = np.ones((2 * band_px + 1, 2 * band_px + 1), dtype=bool)
    ring = binary_dilation(is_hr, st) & ~binary_erosion(is_hr, st)
    m = _scored_mask(result, gt, common_mask) & ring
    if not m.any():
        return float("nan")
    return float(np.mean(np.abs(result.depth_map[m] - gt.true_distance[m])))


# --------------------------------------------------------------------------- #
# One-shot aggregation
# --------------------------------------------------------------------------- #
def compute_all(result, gt_source, common_mask=None, baseline_depth=None) -> dict:
    """
    Compute every per-frame metric for one (FrameResult, GT) pair.

    gt_source may be a dataset dict or a GroundTruth dataclass; it is normalized
    via as_gt_view. common_mask (if given) restricts every depth-comparison
    metric to a shared pixel set across algorithms (fairness). baseline_depth (the
    naive B1 depth) makes background_recall measure recovery of B1's glare errors
    (so B1 itself scores 0). latency_us / flops are read straight from FrameResult.
    """
    gt = as_gt_view(gt_source)
    return {
        "depth_rmse":        depth_rmse(result, gt, common_mask=common_mask),
        "depth_rmse_mixed":  depth_rmse_mixed(result, gt, common_mask=common_mask),
        "depth_rmse_edge":   depth_rmse_edge(result, gt, common_mask=common_mask),
        "background_recall": background_recall(result, gt, baseline_depth=baseline_depth,
                                               common_mask=common_mask),
        "miou":              miou(result, gt, common_mask=common_mask),
        "ghost_point_count": ghost_point_count(result, gt, common_mask=common_mask),
        "blooming_width":    blooming_width(result, gt, common_mask=common_mask),
        "edge_mae":          edge_mae(result, gt, common_mask=common_mask),
        "valid_fraction":    valid_fraction(result),
        "latency_us":        float(result.latency_us),
        "flops":             int(result.flops),
        "wall_time_s":       float(result.wall_time_s),
    }


def common_valid_mask(results, gt_source) -> np.ndarray:
    """
    Intersection of every algorithm's valid mask with finite GT (fairness mask).

    results : iterable of FrameResult run on the SAME scene.
    Used by the runner so all algorithms are scored on identical pixels.
    """
    gt = as_gt_view(gt_source)
    m = np.isfinite(gt.true_distance)
    for r in results:
        m = m & r.valid_mask & np.isfinite(r.depth_map)
    return m


# Metrics that average meaningfully across scenes (for dataset aggregation).
AVERAGEABLE = ("depth_rmse", "depth_rmse_mixed", "depth_rmse_edge",
               "background_recall", "miou", "ghost_point_count", "blooming_width",
               "edge_mae", "valid_fraction", "latency_us", "flops", "wall_time_s")


def aggregate(metric_dicts: list) -> dict:
    """
    Mean each metric across a list of per-frame metric dicts, ignoring nan.

    nan-only metrics (e.g. background_recall when a scene has no candidate
    pixels) aggregate to nan. Used by the dataset runner to summarize a split.
    """
    out = {}
    for key in AVERAGEABLE:
        vals = np.array([d[key] for d in metric_dicts if key in d], dtype=float)
        vals = vals[np.isfinite(vals)]
        out[key] = float(vals.mean()) if vals.size else float("nan")
    return out


if __name__ == "__main__":
    # ---- Debug checkpoint: run metrics on one cached dataset scene with B1 + OURS ----
    import sys
    sys.path.insert(0, "..")
    from training.dataset import load_scene, DEFAULT_OUT
    from algorithms.b1_strongest import B1StrongestEcho
    from algorithms.ours import OursAdaptiveGlare
    from config import SYSTEM_CONFIG

    scene = load_scene(DEFAULT_OUT, 0)
    hist = scene["histogram"]
    results = [B1StrongestEcho().run(hist, SYSTEM_CONFIG),
               OursAdaptiveGlare().run(hist, SYSTEM_CONFIG)]
    common = common_valid_mask(results, scene)
    print(f"[metrics.py checkpoint] scene_00000, common-valid={100*common.mean():.0f}%")
    for res in results:
        mt = compute_all(res, scene, common_mask=common)
        print(f"\n  {res.algo_name}")
        for k, v in mt.items():
            print(f"    {k:18s} {v:.4g}" if isinstance(v, float) else f"    {k:18s} {v}")
