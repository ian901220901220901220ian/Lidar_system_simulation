# -*- coding: utf-8 -*-
"""
report.py - Consolidate the benchmark into one figure + one Markdown report.

Reads results/benchmark.csv (canonical S1-S6, simulator) and, if present,
results/dataset_benchmark.csv (cached dataset split aggregate), then writes:

    results/figures/report_summary.png   one 2x3 grouped-bar figure (the story)
    results/REPORT.md                     tables + narrative + the figure

Run:
    python -m evaluation.report
"""
from __future__ import annotations
import csv
import datetime as _dt
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from config import RESULTS_DIR, get_figures_dir
from evaluation.plots import (ALGO_ORDER, ALGO_LABELS, ALGO_COLORS,
                              SCENE_ORDER, SCENE_LABELS, load_benchmark,
                              _lookup, _present, generate_all)

BENCH_CSV = os.path.join(RESULTS_DIR, "benchmark.csv")
DATASET_CSV = os.path.join(RESULTS_DIR, "dataset_benchmark.csv")
REPORT_MD = os.path.join(RESULTS_DIR, "REPORT.md")

# Two metric families that tell the OURS story.
#   SCENE_PANELS : vary across S1-S6 -> grouped bars by algorithm (top row).
#   COST_PANELS  : scene-independent (latency / FLOPs are fixed op counts) ->
#                  one bar per algorithm (bottom row). These are OURS's core
#                  selling point (CLAUDE.md 1/8): latency near the naive baseline.
SCENE_PANELS = [
    ("depth_rmse",     "Depth RMSE (m)",      "lower"),
    ("miou",           "mIoU",                "higher"),
    ("blooming_width", "Blooming Width (px)", "lower"),   # bloom-suppression story
]
COST_PANELS = [
    ("latency_us", "Latency (us / frame)", "lower"),
    ("flops",      "FLOPs / frame",        "lower"),
]

# Columns of the per-scene Markdown table (background_recall stays as the
# OURS-exclusive number even though it is not plotted: it is nan on no-glare S1).
TABLE_COLS = [
    ("depth_rmse",        "Depth RMSE (m)"),
    ("miou",              "mIoU"),
    ("blooming_width",    "Blooming Width (px)"),
    ("background_recall", "Background Recall"),
    ("latency_us",        "Latency (us)"),
    ("flops",             "FLOPs"),
]


# --------------------------------------------------------------------------- #
# One consolidated figure
# --------------------------------------------------------------------------- #
def plot_report_summary(rows, out_path):
    """Hybrid 2x3 grid: top row per-scene grouped bars, bottom row cost bars.

    Top    : SCENE_PANELS, grouped bars by algorithm across S1-S6.
    Bottom : COST_PANELS (latency / FLOPs), one bar per algorithm (scene-independent,
             so a per-scene grouping would just be flat repeated bars).
    """
    scenes = _present(rows, "scene", SCENE_ORDER)
    algos = _present(rows, "algorithm", ALGO_ORDER)

    fig, axes = plt.subplots(2, 3, figsize=(15, 8))
    x = np.arange(len(scenes))
    width = 0.8 / max(len(algos), 1)

    # --- Top row: per-scene metrics ---
    for ax, (metric, title, direction) in zip(axes[0], SCENE_PANELS):
        for i, algo in enumerate(algos):
            vals = [_lookup(rows, s, algo, metric) for s in scenes]
            offset = (i - (len(algos) - 1) / 2) * width
            ax.bar(x + offset, vals, width, label=ALGO_LABELS[algo],
                   color=ALGO_COLORS[algo], edgecolor="black", linewidth=0.4)
        arrow = "down better" if direction == "lower" else "up better"
        ax.set_title(f"{title}  ({arrow})", fontsize=10)
        ax.set_xticks(x)
        ax.set_xticklabels([SCENE_LABELS.get(s, s) for s in scenes],
                           rotation=20, fontsize=8, ha="right")
        ax.grid(axis="y", alpha=0.3)
    axes[0][0].legend(fontsize=9, framealpha=0.9)

    # --- Bottom row: scene-independent cost metrics (one bar per algorithm) ---
    xa = np.arange(len(algos))
    ref_scene = scenes[0] if scenes else None
    for ax, (metric, title, direction) in zip(axes[1], COST_PANELS):
        vals = [_lookup(rows, ref_scene, a, metric) for a in algos]
        bars = ax.bar(xa, vals, color=[ALGO_COLORS[a] for a in algos],
                      edgecolor="black", linewidth=0.4)
        ax.bar_label(bars, fmt="%.3g", fontsize=8)  # values readable (latency bars near-equal)
        arrow = "down better" if direction == "lower" else "up better"
        ax.set_title(f"{title}  ({arrow})", fontsize=10)
        ax.set_xticks(xa)
        ax.set_xticklabels([ALGO_LABELS[a] for a in algos], rotation=20,
                           fontsize=8, ha="right")
        ax.grid(axis="y", alpha=0.3)
    for ax in axes[1][len(COST_PANELS):]:  # hide unused trailing cell(s)
        ax.axis("off")

    fig.suptitle("LiDAR Glare-Detection Benchmark - B1 / B2 / OURS (S1-S6)", fontsize=14)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return out_path


# --------------------------------------------------------------------------- #
# Markdown tables
# --------------------------------------------------------------------------- #
def _fmt(v):
    if isinstance(v, float):
        return "n/a" if (v != v) else (f"{v:.3g}")
    return str(v)


def _md_table_benchmark(rows):
    scenes = _present(rows, "scene", SCENE_ORDER)
    algos = _present(rows, "algorithm", ALGO_ORDER)
    cols = [m for m, _ in TABLE_COLS]
    head = "| Scene | Algo | " + " | ".join(t for _, t in TABLE_COLS) + " |"
    sep = "|" + "---|" * (2 + len(cols))
    lines = [head, sep]
    for s in scenes:
        for a in algos:
            vals = " | ".join(_fmt(_lookup(rows, s, a, m)) for m in cols)
            lines.append(f"| {SCENE_LABELS.get(s, s)} | {ALGO_LABELS[a]} | {vals} |")
    return "\n".join(lines)


def _md_table_dataset(path):
    if not os.path.exists(path):
        return "_(no dataset_benchmark.csv; run `python -m evaluation.runner --dataset test`)_"
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    cols = ["n_scenes"] + [m for m, _ in TABLE_COLS]
    head = "| Algo | " + " | ".join(cols) + " |"
    sep = "|" + "---|" * (1 + len(cols))
    lines = [head, sep]
    for r in rows:
        vals = " | ".join(_fmt(float(r[c]) if c != "n_scenes" else r[c])
                          for c in cols)
        lines.append(f"| {ALGO_LABELS.get(r['algorithm'], r['algorithm'])} | {vals} |")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
def generate_report():
    rows = load_benchmark(BENCH_CSV)
    fig_path = plot_report_summary(rows, os.path.join(get_figures_dir(), "report_summary.png"))
    fig_rel = os.path.relpath(fig_path, RESULTS_DIR).replace("\\", "/")

    md = f"""# LiDAR 眩光偵測 Benchmark Report

> 自動產生於 {_dt.date.today().isoformat()}（`python -m evaluation.report`）。
> 資料來源：`results/benchmark.csv`（S1–S6，simulator）、`results/dataset_benchmark.csv`（dataset split）。
> 目前演算法：**B1 Strongest**（naive baseline）、**B2 OS-CFAR**（classic adaptive detection）、**OURS**（adaptive glare + multi-echo）。B3/B4 尚未實作。

## 整合圖

![benchmark summary]({fig_rel})

## 1. Benchmark（S1–S6 標準場景）

{_md_table_benchmark(rows)}

**指標說明**
- `Depth RMSE`*：全像素深度誤差（m），越低越好。**\* 在所有演算法的「共同 valid 像素」上計算**（公平：同一組像素互比，棄權像素不會被偷偷排除）。
- `mIoU`：深度推得的物件分割 vs GT `object_id`（每標籤 IoU 取平均），越高越好。
- `Blooming Width`：HR 邊緣外側被往前拉的鬼影橫向延伸（px），越低越好；無眩光場景（S1）恆為 0。OURS 的 bloom 抑制故事。
- `Background Recall`：**OURS 獨家** — 撈回 B1 眩光錯誤的比例（B1 對自己的錯無能為力，恆為 0；無眩光 S1 為 n/a）。圖中以 Blooming Width 呈現同一抑制效果（S1 才不會整排空白）。
- `Latency` / `FLOPs`：**OURS 核心賣點**（CLAUDE.md §1/§8）。每場景定值（運算量不隨場景變），故以「每演算法一根柱」呈現。OURS latency 貼近 naive baseline（B1≈OURS），對比待 B3/B4（ms 級後處理）加入後凸顯。
- `Valid Fraction`（CSV 內）：coverage，演算法判定為有效的像素比例；OURS 在極端 ambient 會棄權，此欄揭露之。

## 2. Dataset（快取 split，從 `data/` 載入，不重跑 simulator）

{_md_table_dataset(DATASET_CSV)}

## 3. 主要發現

- **Depth RMSE（全圖）**：OURS 在含眩光的 S2/S3/S5/S6 全面低於 B1（如 S2 3.37→1.63、S5 8.73→4.10）；S1 平手（無眩光）。
- **B2 OS-CFAR ≈ B1**：B2 的 Depth RMSE / mIoU / Blooming Width 與 B1 幾乎重疊 → **自適應門檻換不到精度**，因為 OS-CFAR 是 single-target 框架,只鎖最強峰（=眩光鬼影）、無背景撈回（recall=0）。
- **Latency / FLOPs**：B1≈OURS（~13ms 序列估計、FLOPs 約 2×），但 **B2 因 per-CUT 排序器付出 ~16× latency、~64× FLOPs 卻零精度增益** → 凸顯 OURS「baseline 級延遲 + 最佳精度」的賣點。真正與後處理（ms 級）的對比待 B3/B4。
- **Blooming Width**：OURS 鬼影橫向延伸明顯較窄（多場景 →0），對應其 bloom 抑制能力；B1/B2 仍寬。
- **Background Recall（CSV）**：OURS 在含眩光場景撈回背景（最高 1.0），B1/B2 全 0 → 獨家能力成立。
- **已知張力**：`depth_rmse_edge`（CSV 診斷欄）OURS 在幾何邊緣偏高 = 「邊緣過度撈回」(STATUS §5)，待 Stage-4 ROC 調參；不入圖。

## 4. 範圍與後續

- 演算法 B1 / B2 / OURS；補 B3/B4 後本表自動擴充。
- S5/S6 目前為代表案例；完整 `d_min(R)` / `ΔR_min` resolution sweep 為下一步。
- Latency：B1 ≈ OURS ≪ B2（OS-CFAR 排序器）；待 B3/B4（ms 級後處理）進一步對比凸顯。
"""
    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"wrote {fig_path}")
    print(f"wrote {REPORT_MD}")
    return REPORT_MD


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Consolidate the benchmark into one figure + Markdown report.")
    parser.add_argument(
        "--with-plots", action="store_true",
        help="first regenerate the full plots.py figure set (metric / summary / "
             "depth-map) from benchmark.csv, then build the report. One command "
             "to refresh EVERY benchmark figure (note: tools/ diagnostic figures "
             "are separate and not touched).")
    args = parser.parse_args()

    if args.with_plots:
        # absolute paths (not cwd-relative) so it works regardless of where it's run
        generate_all(csv_path=BENCH_CSV, out_dir=get_figures_dir(), depth_maps=True)
    generate_report()                  # report_summary.png + REPORT.md
