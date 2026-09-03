"""Loader + quick preview for a real-hardware capture CSV.

The FocusTrace MATLAB GUI ("Save Count & Distance" button) writes one CSV per
frame in long/tidy form: a few '#' metadata lines, then one row per pixel with
columns `row,col,dist_code,dist_m,cm_count,total_count`. This module reads that
back into 32x32 arrays (depth + count), optionally calibrates the depth offset
from a known target distance, and draws a 4-panel preview so the measurement can
be eyeballed the moment it is saved.

`dist_code` is the raw TDC bin code (lossless). Physical depth is
    depth_m = dist_code * bin_m - offset
where `bin_m` (0.15 m for the 1 ns TDC) is read from the CSV metadata and
`offset` is a per-bench constant. Because the validation target sits at a known
distance (e.g. 2.889 m), the offset is best solved from the object pixels
themselves (`calibrate_offset`), which is more accurate than any hard-coded value.

Run:
    python -m tools.load_real_capture path/to/frame.csv
    python -m tools.load_real_capture frame.csv --known 2.889 --roi 12 21 12 21
Out:
    <csv_dir>/<csv_stem>_preview.png  (unless --out given)
"""
import argparse
import os
import re

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def load_capture(csv_path):
    """Parse a FocusTrace capture CSV into metadata + per-pixel grids.

    Returns a dict with:
        meta        : dict of the '#' metadata lines (strings)
        bin_m       : float, metres per TDC code (from metadata, default 0.15)
        dist_code   : (H, W) float, raw TDC bin code (NaN where a pixel is absent)
        dist_m_raw  : (H, W) float, dist_code * bin_m (no offset applied)
        cm_count    : (H, W) float, CM count
        total_count : (H, W) float, total count (all zeros for the shaohung format)
        rows, cols  : the 1-indexed pixel coordinates as read (for reference)
    """
    meta = {}
    header = None
    data = []
    with open(csv_path, "r", encoding="utf-8") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                body = s[1:].strip()
                if "," in body:
                    key, val = body.split(",", 1)
                    meta[key.strip()] = val.strip()
                continue
            if header is None:
                header = [c.strip() for c in s.split(",")]
                continue
            data.append([float(x) for x in s.split(",")])

    if header is None or not data:
        raise ValueError(f"No tabular data found in {csv_path}")

    arr = np.asarray(data, dtype=float)
    idx = {name: i for i, name in enumerate(header)}
    for req in ("row", "col", "dist_code", "cm_count"):
        if req not in idx:
            raise ValueError(f"Missing column '{req}' in {csv_path} (found {header})")

    # Grid shape from metadata (e.g. "32x32"), else infer from max row/col.
    if "grid" in meta and "x" in meta["grid"].lower():
        H, W = (int(v) for v in meta["grid"].lower().split("x"))
    else:
        H = int(arr[:, idx["row"]].max())
        W = int(arr[:, idx["col"]].max())

    # bin_m from metadata; the value may be trailed by a parenthetical note.
    bin_m = 0.15
    if "bin_m" in meta:
        m = re.match(r"[-+0-9.eE]+", meta["bin_m"])
        if m:
            bin_m = float(m.group())

    rows = arr[:, idx["row"]].astype(int)
    cols = arr[:, idx["col"]].astype(int)

    def to_grid(col_name):
        g = np.full((H, W), np.nan)
        if col_name in idx:
            g[rows - 1, cols - 1] = arr[:, idx[col_name]]
        return g

    dist_code = to_grid("dist_code")
    return {
        "meta": meta,
        "bin_m": bin_m,
        "dist_code": dist_code,
        "dist_m_raw": dist_code * bin_m,
        "cm_count": to_grid("cm_count"),
        "total_count": to_grid("total_count"),
        "rows": rows,
        "cols": cols,
    }


def calibrate_offset(dist_code, known_dist_m, bin_m, roi=None):
    """Solve the depth offset so the ROI median reads `known_dist_m`.

    offset = median(dist_code[roi]) * bin_m - known_dist_m

    roi = (r0, r1, c0, c1) 1-indexed inclusive object window; if None, the whole
    frame is used (only sensible when the object fills the scene).
    """
    if roi is None:
        sel = dist_code
    else:
        r0, r1, c0, c1 = roi
        sel = dist_code[r0 - 1:r1, c0 - 1:c1]
    med = np.nanmedian(sel)
    return med * bin_m - known_dist_m


def depth_from(cap, offset=0.0):
    """Physical depth grid: dist_code * bin_m - offset."""
    return cap["dist_code"] * cap["bin_m"] - offset


def preview(cap, out_path, offset=0.0, roi=None, title=None):
    """Draw count map | depth map | count hist | depth hist and save to PNG."""
    count = cap["cm_count"]
    depth = depth_from(cap, offset)

    fig, ax = plt.subplots(2, 2, figsize=(10, 9))
    fig.suptitle(title or os.path.basename(out_path), fontsize=13)

    im0 = ax[0, 0].imshow(count, origin="lower", cmap="viridis")
    ax[0, 0].set_title("CM count")
    ax[0, 0].set_xlabel("col"); ax[0, 0].set_ylabel("row")
    fig.colorbar(im0, ax=ax[0, 0], fraction=0.046)

    im1 = ax[0, 1].imshow(depth, origin="lower", cmap="jet")
    ax[0, 1].set_title(f"depth [m]  (offset={offset:.4f})")
    ax[0, 1].set_xlabel("col"); ax[0, 1].set_ylabel("row")
    fig.colorbar(im1, ax=ax[0, 1], fraction=0.046)

    # Optional ROI rectangle overlay on both maps.
    if roi is not None:
        r0, r1, c0, c1 = roi
        for a in (ax[0, 0], ax[0, 1]):
            a.add_patch(plt.Rectangle((c0 - 1.5, r0 - 1.5), c1 - c0 + 1,
                                      r1 - r0 + 1, fill=False, ec="red", lw=1.5))

    c_flat = count[np.isfinite(count)]
    ax[1, 0].hist(c_flat, bins=40, color="#4c72b0")
    ax[1, 0].set_title(f"count dist  (mean={np.nanmean(count):.1f}, "
                       f"std={np.nanstd(count):.1f})")
    ax[1, 0].set_xlabel("CM count"); ax[1, 0].set_ylabel("pixels")

    d_flat = depth[np.isfinite(depth)]
    ax[1, 1].hist(d_flat, bins=40, color="#c44e52")
    ax[1, 1].set_title(f"depth dist  (mean={np.nanmean(depth):.3f} m, "
                       f"std={np.nanstd(depth):.3f} m)")
    ax[1, 1].set_xlabel("depth [m]"); ax[1, 1].set_ylabel("pixels")

    fig.tight_layout(rect=(0, 0, 1, 0.97))
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    fig.savefig(out_path, dpi=130)
    plt.close(fig)
    return out_path


def _print_summary(cap, offset):
    meta = cap["meta"]
    depth = depth_from(cap, offset)
    count = cap["cm_count"]
    print("=== capture summary ===")
    for k in ("timestamp", "format", "n_accum", "grid"):
        if k in meta:
            print(f"  {k:9s}: {meta[k]}")
    print(f"  bin_m    : {cap['bin_m']}")
    print(f"  offset   : {offset:.4f} m")
    print(f"  count    : mean={np.nanmean(count):.1f}  "
          f"std={np.nanstd(count):.1f}  max={np.nanmax(count):.0f}")
    print(f"  depth    : mean={np.nanmean(depth):.3f} m  "
          f"std={np.nanstd(depth):.3f} m")


def main():
    ap = argparse.ArgumentParser(description="Load + preview a FocusTrace capture CSV")
    ap.add_argument("csv", help="path to frame_*.csv")
    ap.add_argument("--known", type=float, default=None,
                    help="known object distance [m] -> solve depth offset from ROI")
    ap.add_argument("--roi", type=int, nargs=4, metavar=("R0", "R1", "C0", "C1"),
                    default=None, help="1-indexed inclusive object window for offset")
    ap.add_argument("--offset", type=float, default=0.0,
                    help="depth offset [m] (ignored if --known given)")
    ap.add_argument("--out", default=None, help="output PNG path")
    args = ap.parse_args()

    cap = load_capture(args.csv)

    offset = args.offset
    if args.known is not None:
        offset = calibrate_offset(cap["dist_code"], args.known, cap["bin_m"],
                                  roi=args.roi)
        print(f"[calib] known={args.known} m, ROI={args.roi} -> offset={offset:.4f} m")

    _print_summary(cap, offset)

    out = args.out
    if out is None:
        stem = os.path.splitext(os.path.abspath(args.csv))[0]
        out = stem + "_preview.png"
    preview(cap, out, offset=offset, roi=args.roi, title=os.path.basename(args.csv))
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
