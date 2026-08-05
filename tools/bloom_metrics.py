"""Measure how far an object's depth footprint spreads beyond its true geometry.

One ruler, applied identically to the real capture and to the simulated frames, so the
before/after calibration comparison is like-for-like.

A pixel counts as "claimed by the object" when its reported depth sits closer than the
midpoint between the true object and background distances. The halo is then how far that
claimed region extends past the object's true footprint -- horizontally per side, and
downward (the object runs off the top of the frame, so only the bottom edge is usable).
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np


@dataclass
class Footprint:
    """True object geometry in grid coordinates (fractional cells, 0-indexed)."""
    col0: float
    col1: float
    row0: float
    row1: float

    @property
    def width(self) -> float:
        return self.col1 - self.col0

    @property
    def height(self) -> float:
        return self.row1 - self.row0


def background_level(bins: np.ndarray, valid: np.ndarray, rows: slice = slice(26, None)) -> float:
    """The frame's own background reading, from rows the object never reaches.

    Referencing each frame to its own background makes the halo measurement immune to
    absolute range bias -- which matters, because the simulator's centre-of-mass readout
    lands ~1 bin nearer than the bench hardware's on the same wall.
    """
    band = bins[rows][valid[rows]]
    if band.size == 0:
        raise ValueError("no valid background pixels in the reference rows")
    return float(np.bincount(band).argmax())


def object_mask(bins: np.ndarray, valid: np.ndarray, obj_bin: float, bg_bin: float) -> np.ndarray:
    """Pixels pulled at least halfway from the background toward the object.

    The margin is the physical half-separation between the true object and background
    ranges; the reference point is the frame's own background level.
    """
    margin = abs(bg_bin - obj_bin) / 2.0
    return (bins <= background_level(bins, valid) - margin) & valid


def bloom_extents(bins, valid, fp: Footprint, obj_bin: float, bg_bin: float) -> dict:
    """Halo size, in pixels, of the object's depth footprint.

    `halo_x_px` is per side (the horizontal spread is symmetric in principle, but the
    reported value averages the two sides so a clipped edge degrades gracefully).
    `halo_y_px` is the downward spread only.
    `clipped` marks that the halo ran into the frame edge or a dead column, which makes
    the value a lower bound.
    """
    m = object_mask(bins, valid, obj_bin, bg_bin)
    n_rows, n_cols = m.shape
    dead_cols = np.where(~valid.any(axis=0))[0]

    # --- horizontal: measure only on rows that the object truly occupies ---
    rows = np.arange(int(np.ceil(fp.row0)), min(int(np.floor(fp.row1)) + 1, n_rows))
    lefts, rights = [], []
    for r in rows:
        cols = np.where(m[r])[0]
        if cols.size == 0:
            continue
        # Restrict to the run containing the object, so unrelated blobs do not widen it.
        centre = int(round((fp.col0 + fp.col1) / 2))
        run = cols[(np.abs(cols - centre) <= n_cols)]
        lo, hi = run.min(), run.max()
        # A dead column inside the halo breaks the run; step over it.
        for d in dead_cols:
            if lo <= d <= hi:
                continue
        lefts.append(lo)
        rights.append(hi)
    left = float(np.median(lefts)) if lefts else np.nan
    right = float(np.median(rights)) if rights else np.nan
    width = right - left + 1.0
    halo_x = (width - fp.width) / 2.0

    # --- vertical: bottom edge, measured inside the object's true columns ---
    c0, c1 = int(np.ceil(fp.col0)), int(np.floor(fp.col1))
    band = m[:, c0:c1 + 1]
    occupied = np.where(band.any(axis=1))[0]
    bottom = float(occupied.max()) if occupied.size else np.nan
    halo_y = bottom - fp.row1

    clipped = bool(left <= 0 or right >= n_cols - 1 or
                   np.any((dead_cols >= left) & (dead_cols <= right)) or
                   bottom >= n_rows - 1)

    return {
        "left_col": left, "right_col": right, "width_px": width,
        "bottom_row": bottom,
        "halo_x_px": halo_x, "halo_y_px": halo_y,
        "n_claimed": int(m.sum()),
        "clipped": clipped,
    }


def footprint_from_physical(obj_w_m, obj_h_m, dist_m, ifov_rad, centre_col, top_row=0.0) -> Footprint:
    """Where an object of known size lands on the grid, given the per-pixel IFOV."""
    w_px = obj_w_m / dist_m / ifov_rad
    h_px = obj_h_m / dist_m / ifov_rad
    return Footprint(centre_col - w_px / 2, centre_col + w_px / 2, top_row, top_row + h_px)


def summarise(name: str, res: dict) -> str:
    flag = "  (CLIPPED - lower bound)" if res["clipped"] else ""
    return (f"{name:>8}  width={res['width_px']:5.1f}px  halo_x={res['halo_x_px']:5.2f}px/side"
            f"  halo_y={res['halo_y_px']:5.2f}px{flag}")


__all__ = ["Footprint", "object_mask", "bloom_extents", "footprint_from_physical",
           "summarise", "asdict"]
