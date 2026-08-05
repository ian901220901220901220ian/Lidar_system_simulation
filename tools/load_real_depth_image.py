"""Decode a real-hardware depth map that only exists as a rendered MATLAB image.

The 2026-08 calibration capture was archived as jet-colormapped PNGs (no CSV / .mat
survived), so the numeric depth grid has to be recovered by inverting the colormap.

This is lossless in practice: the MATLAB figure was rendered with nearest-neighbour
interpolation, so every image pixel carries an *exact* colormap LUT entry and the
underlying data are integer TDC bins. Each rendered pixel therefore maps back to a
unique bin index; the only real work is (a) locating the cell lattice and (b) matching
colors to the LUT.

Render conventions recovered from the archived PNGs (see `probe_render_geometry`):
  * colormap  : MATLAB jet, 256 entries
  * clim      : [0, 25] bins  (verified: every distinct color in all three captures
                lands on an integer bin under this scaling, and the background comes
                out at 12 bins, matching the measured 4.547 m wall / 0.375 m bin)
  * axes      : xlim = ylim = [1, 32], i.e. the image spans *pixel centres*, so the
                outer half-cells are clipped and the cell pitch is width/(N-1).

Usage:
    python -m tools.load_real_depth_image --preview
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

# --- Render conventions of the archived captures -----------------------------------
GRID_N = 32           # SPAD array is 32 x 32
CLIM_BINS = (0, 25)   # MATLAB imagesc colour limits, in TDC bins
BIN_WIDTH_M = 0.375   # 2.5 ns period -> 2.5e-9 * 3e8 / 2
BROKEN_BIN = 25       # dead column is railed to the top of the colour scale


def matlab_jet(m: int = 256) -> np.ndarray:
    """Reproduce MATLAB's jet(m) LUT as uint8 RGB (matplotlib's jet differs slightly)."""
    n = int(np.ceil(m / 4))
    u = np.concatenate([np.arange(1, n + 1) / n, np.ones(n - 1), np.arange(n, 0, -1) / n])
    g = int(np.ceil(n / 2)) - (1 if m % 4 == 1 else 0) + np.arange(1, len(u) + 1)
    r, b = g + n, g - n
    gg, rr, bb = g[g <= m], r[r <= m], b[b >= 1]
    lut = np.zeros((m, 3))
    lut[gg - 1, 1] = u[: len(gg)]
    lut[rr - 1, 0] = u[: len(rr)]
    lut[bb - 1, 2] = u[len(u) - len(bb):]
    return np.round(lut * 255).astype(int)


def bin_reference_colors(clim=CLIM_BINS) -> tuple[np.ndarray, np.ndarray]:
    """RGB that MATLAB would render for each integer bin value under `clim`."""
    lut = matlab_jet(256)
    values = np.arange(clim[0], clim[1] + 1)
    idx = np.round((values - clim[0]) / (clim[1] - clim[0]) * 255).astype(int)
    return values, lut[idx]


def load_depth_image(path, grid_n: int = GRID_N, clim=CLIM_BINS, tol: float = 12.0):
    """Decode a rendered depth map back into an integer-bin grid.

    Every pixel of the cell is matched to the nearest LUT entry and the cell takes the
    majority vote, after discarding pixels that match no entry closely (the axis frame
    and the tick marks intrude a few pixels into the clipped outer cells).

    Returns a dict with `bins` (grid_n, grid_n) int, `depth_m` float, `valid` bool
    (False on the dead columns), and `decode_err` = mean RGB distance of the pixels
    that voted (a sanity check; should stay within a couple of levels).
    """
    rgb = np.asarray(Image.open(Path(path)).convert("RGB")).astype(float)
    h, w = rgb.shape[:2]
    values, ref = bin_reference_colors(clim)

    # Decode the whole frame once, then aggregate per cell.
    flat = rgb.reshape(-1, 3)
    d = np.sqrt(((flat[:, None, :] - ref[None, :, :]) ** 2).sum(axis=2))
    nearest = d.argmin(axis=1).reshape(h, w)
    resid = d.min(axis=1).reshape(h, w)
    usable = resid <= tol

    # Axes span pixel centres 1..grid_n, so the pitch covers grid_n - 1 intervals
    # and the outer cells are clipped to half width.
    px, py = (w - 1) / (grid_n - 1), (h - 1) / (grid_n - 1)
    bins = np.zeros((grid_n, grid_n), dtype=int)
    err = np.full((grid_n, grid_n), np.nan)
    for i in range(grid_n):
        y0, y1 = int(round(i * py - py / 2)), int(round(i * py + py / 2))
        for j in range(grid_n):
            x0, x1 = int(round(j * px - px / 2)), int(round(j * px + px / 2))
            sl = (slice(max(0, y0), min(h, y1)), slice(max(0, x0), min(w, x1)))
            m = usable[sl]
            if not m.any():
                bins[i, j] = BROKEN_BIN
                continue
            k = int(np.bincount(nearest[sl][m], minlength=len(values)).argmax())
            bins[i, j] = values[k]
            err[i, j] = float(resid[sl][m & (nearest[sl] == k)].mean())

    valid = bins != BROKEN_BIN
    return {
        "bins": bins,
        "depth_m": bins * BIN_WIDTH_M,
        "valid": valid,
        "decode_err": err,
        "path": str(path),
    }


def probe_render_geometry(path) -> dict:
    """Fit the cell lattice from colour discontinuities (used to verify the conventions)."""
    a = np.asarray(Image.open(Path(path)).convert("RGB")).astype(int)
    changed = (np.abs(np.diff(a, axis=1)).sum(axis=2) > 0).sum(axis=0)
    edges = np.where(changed > 5)[0] + 0.5
    best = None
    for pitch in np.arange(24.0, 28.0, 0.005):
        for off in np.arange(-30, 30, 0.25):
            r = (edges - off) / pitch
            e = float(np.abs(r - np.round(r)).mean())
            if best is None or e < best[0]:
                best = (e, float(pitch), float(off))
    return {"residual": best[0], "pitch_px": best[1], "offset_px": best[2]}


def _preview(capture_dir: Path, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = ["black_with_bk", "white_with_bk", "HR_with_bk"]
    fig, axes = plt.subplots(1, len(names), figsize=(4.2 * len(names), 4.6))
    for ax, name in zip(axes, names):
        res = load_depth_image(capture_dir / f"{name}.png")
        b = np.where(res["valid"], res["bins"], np.nan)
        im = ax.imshow(b, cmap="jet", vmin=CLIM_BINS[0], vmax=CLIM_BINS[1],
                       interpolation="nearest")
        ax.set_title(f"{name}\nmax decode err = {res['decode_err'].max():.1f}")
        plt.colorbar(im, ax=ax, fraction=0.046, label="bins")
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=130)
    print(f"wrote {out}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir", default="hardware_calibration", type=Path)
    p.add_argument("--preview", action="store_true")
    p.add_argument("--probe", action="store_true", help="fit and print the cell lattice")
    args = p.parse_args()

    if args.probe:
        for f in sorted(args.dir.glob("*_with_bk.png")):
            print(f.name, probe_render_geometry(f))

    for f in sorted(args.dir.glob("*_with_bk.png")):
        res = load_depth_image(f)
        b, v = res["bins"], res["valid"]
        vals, cnts = np.unique(b[v], return_counts=True)
        print(f"\n=== {f.name}")
        print(f"  decode err  max={res['decode_err'].max():.1f} mean={res['decode_err'].mean():.2f}")
        print(f"  dead cols   {sorted(np.where(~v.any(axis=0))[0].tolist())}")
        print("  histogram   " + "  ".join(f"{x}b:{c}" for x, c in zip(vals, cnts)))

    if args.preview:
        _preview(args.dir, Path("results/debug/real_calibration/decoded_depth.png"))


if __name__ == "__main__":
    main()
