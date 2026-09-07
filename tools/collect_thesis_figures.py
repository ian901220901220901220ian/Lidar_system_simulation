"""Collect every figure that appears in the thesis into one deliverable folder.

The thesis (`~/Desktop/吳彥忞碩士論文.docx`) renumbers the chapters, so its
figure numbers do NOT match the repo's internal ones: thesis chapter 2 merges
our ch2 and ch3, chapter 3 is our ch4, chapter 4 is our ch5, chapter 5 is our
ch6. The mapping below was read off the document itself (captions paired with
the embedded images in document order), not guessed.

What lands in the folder, per the user's rule:
  * the rendered figure (PDF for print, PNG for quick viewing), named by its
    THESIS number so it can be found from the manuscript;
  * the editable source - the .drawio for draw.io figures, the .py generator
    for matplotlib figures. A figure never ships both.

Nothing is moved: this only ever copies out of the repo, so the working tree
and every generator path stay exactly as they were.

Usage:
    python -m tools.collect_thesis_figures [--dest PATH]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DRAWIO_EXE = Path(r"C:\Program Files\draw.io\draw.io.exe")
DEFAULT_DEST = Path.home() / "Desktop" / "碩士論文_圖檔"

# The bench photograph is only in the manuscript; tools/extract it from there.
THESIS_DOCX = Path.home() / "Desktop" / "吳彥忞碩士論文.docx"

CH_DIRS = {
    2: "第2章_量測原理與硬體平台",
    3: "第3章_眩光偵測演算法",
    4: "第4章_數位孿生平台",
    5: "第5章_實驗結果",
}

# (thesis number, short title, kind, source)
#   kind "drawio": source = (drawio file, 1-based page index)
#   kind "plot":   source = (figure stem under figures/, generator .py)
#   kind "photo":  source = (image inside the docx,)
FIGURES = [
    # --- thesis ch2 = repo ch2 + ch3 ---
    ("2-1", "直接飛行時間法示意圖", "drawio", ("ch2_figures.drawio", 1)),
    ("2-2", "最大計數法與質心法示意圖", "drawio", ("ch2_figures.drawio", 2)),
    ("2-3", "一維掃描式光達示意圖", "drawio", ("ch2_figures.drawio", 3)),
    ("2-4", "光子堆積效應示意圖", "drawio", ("ch2_figures.drawio", 4)),
    ("2-5", "物體邊緣多重回波成像示意圖", "drawio", ("ch2_figures.drawio", 5)),
    ("2-6", "平台系統方塊圖", "drawio", ("ch3_figures.drawio", 1)),
    ("2-7", "FPGA功能方塊圖", "drawio", ("ch3_figures.drawio", 2)),
    # --- thesis ch3 = repo ch4 ---
    ("3-1", "眩光影響像素的直方圖", "drawio", ("ch4_figures.drawio", 1)),
    ("3-2", "眩光問題場景側視圖", "drawio", ("ch4_figures.drawio", 2)),
    ("3-3", "演算法整體管線架構", "drawio", ("ch4_figures.drawio", 3)),
    ("3-4", "雜訊門檻防誤觸機制", "drawio", ("ch4_figures.drawio", 4)),
    ("3-5", "前二大回波搜尋示意圖", "drawio", ("ch4_figures.drawio", 5)),
    ("3-6", "距離自適應飽和閾值查找表", "drawio", ("ch4_figures.drawio", 6)),
    ("3-7", "眩光偵測與區域還原決策流程", "drawio", ("ch4_figures.drawio", 7)),
    ("3-8", "空間連續性判定與區域展開", "drawio", ("ch4_figures.drawio", 8)),
    # --- thesis ch4 = repo ch5 ---
    ("4-1", "五段正向模型管線架構", "drawio", ("ch5_figures.drawio", 1)),
    ("4-2", "子光線取樣與混合像素成因", "drawio", ("ch5_figures.drawio", 3)),
    ("4-3", "三通道反射模型角度依存特性", "plot",
     ("fig5-4_brdf_angular", "plots/fig5_4_brdf_angular.py")),
    ("4-4", "高反射目標與背景牆回波強度分解", "plot",
     ("fig5-5_intensity_decomposition", "plots/fig5_5_intensity_decomposition.py")),
    ("4-5", "SPAD接收端物理處理鏈", "drawio", ("ch5_figures.drawio", 4)),
    ("4-6", "非可癱瘓死區觸發機率示意圖", "drawio", ("ch5_figures.drawio", 5)),
    ("4-7", "空間光暈橫向點擴散函數", "drawio", ("ch5_figures.drawio", 6)),
    ("4-8", "場景真值分層資訊", "plot",
     ("fig5-9_ground_truth_layers", "plots/fig5_9_ground_truth_layers.py")),
    ("4-9", "硬體驗證場景", "photo", ("bench_setup",)),
    ("4-10", "模擬與實機三材質光暈寬度對照", "plot",
     ("fig5-10b_halo_calibration", "plots/fig5_10_sim_vs_real.py")),
    ("4-11", "normal與HR成像對照", "plot",
     ("fig5-11_bloom_check", "plots/fig5_11_bloom_check.py")),
    ("4-12", "環境光掃描下直方圖退化", "plot",
     ("fig5-12_ambient_degradation", "plots/fig5_12_ambient_degradation.py")),
    ("4-13", "六類測試場景俯視配置", "drawio", ("ch5_figures.drawio", 7)),
    ("4-14", "六類測試場景真值深度圖", "plot",
     ("fig5-14_scene_gt_montage", "plots/fig5_14_scene_gt_montage.py")),
    ("4-15", "反光目標成像對照", "debug_plot",
     ("twin_vs_real_HR", "tools/twin_vs_real_hr_panel.py")),
    ("4-16", "校正前後孿生與實機分割一致性", "debug_plot",
     ("twin_fidelity_miou", "tools/twin_fidelity_miou.py")),
    # --- thesis ch5 = repo ch6 ---
    ("5-1", "PSF雙向內漏", "plot",
     ("ch6_pic/fig6-01_psf_inward_leak", "plots/fig6_01_psf_inward_leak.py")),
    ("5-2", "背景回波撈回的物理上限曲線", "plot",
     ("ch6_pic/fig6-02_survival_limit", "plots/fig6_02_survival_limit.py")),
    ("5-3", "S2深度圖矩陣", "plot",
     ("ch6_pic/fig6-03_s2_depth_matrix", "plots/fig6_03_s2_depth_matrix.py")),
    ("5-4", "S2代表像素直方圖", "plot",
     ("ch6_pic/fig6-04_glare_pixel_histogram", "plots/fig6_04_glare_pixel_histogram.py")),
    ("5-5", "S1_S3_S6深度圖矩陣", "plot",
     ("ch6_pic/fig6-05_s1_s3_s6_matrix", "plots/fig6_05_s1_s3_s6_matrix.py")),
    ("5-6", "分布層逐類指標長條圖", "plot",
     ("ch6_pic/fig6-06_by_type_bars", "plots/fig6_06_by_type_bars.py")),
    ("5-7", "T7-T9橫向stripe案例", "plot",
     ("ch6_pic/fig6-07_stripe_cases", "plots/fig6_07_stripe_cases.py")),
    ("5-8", "環境光退化曲線", "plot",
     ("ch6_pic/fig6-08_ambient_degradation", "plots/fig6_08_ambient_degradation.py")),
    ("5-9", "d_min曲線與2sigma預測線", "plot",
     ("ch6_pic/fig6-09_dmin_curve", "plots/fig6_09_dmin_curve.py")),
    ("5-10", "三軸成本圖", "plot",
     ("ch6_pic/fig6-10_cost_tradeoff", "plots/fig6_10_cost_tradeoff.py")),
    ("5-11", "五軸radar總圖", "plot",
     ("ch6_pic/fig6-11_radar", "plots/fig6_11_radar.py")),
    ("5-12", "物體邊緣侵蝕", "plot",
     ("ch6_pic/fig6-12_edge_erosion", "plots/fig6_12_edge_erosion.py")),
    ("5-13", "B4新舊模型退化對照", "plot",
     ("ch6_pic/fig6-13_b4_retrain", "plots/fig6_13_b4_retrain.py")),
]

# Modules the generators import from inside the repo. Copied alongside so the
# scripts are readable end to end; running them still needs the full repo.
SHARED = {
    4: ["plots/ch5_style.py", "tools/real_bench.py", "tools/bloom_metrics.py",
        "tools/load_real_depth_image.py", "tools/show_real_bloom.py"],
    5: ["plots/ch6_common.py"],
}

DEBUG_SRC = REPO / "results" / "debug" / "real_calibration"


def export_drawio(drawio: Path, page: int, out_stem: Path) -> list[str]:
    """Export one page to PDF and PNG. Returns the formats that succeeded."""
    done = []
    for fmt, extra in (("pdf", ["--crop"]), ("png", ["--crop", "-s", "3"])):
        out = out_stem.with_suffix("." + fmt)
        cmd = [str(DRAWIO_EXE), "-x", "-f", fmt, "-p", str(page),
               *extra, "-o", str(out), str(drawio)]
        subprocess.run(cmd, check=False, capture_output=True, timeout=180)
        if out.exists() and out.stat().st_size > 0:
            done.append(fmt)
    return done


def extract_photo(dest: Path) -> Path | None:
    """Pull the bench photograph out of the manuscript (it has no repo source)."""
    if not THESIS_DOCX.exists():
        return None
    import re
    import zipfile

    with zipfile.ZipFile(THESIS_DOCX) as z:
        xml = z.read("word/document.xml").decode("utf-8")
        rels = z.read("word/_rels/document.xml.rels").decode("utf-8")
        rid2tgt = dict(re.findall(r'Id="([^"]+)"[^>]*Target="([^"]+)"', rels))
        # the only JPEG in the document is the bench photo
        for rid in re.findall(r'r:embed="([^"]+)"', xml):
            tgt = rid2tgt.get(rid, "")
            if tgt.lower().endswith((".jpeg", ".jpg")):
                data = z.read("word/" + tgt.replace("../", ""))
                dest.write_bytes(data)
                return dest
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(DEFAULT_DEST))
    args = ap.parse_args()
    dest = Path(args.dest)

    figures_dir = REPO / "figures"
    rows, missing = [], []

    for num, title, kind, src in FIGURES:
        chapter = int(num.split("-")[0])
        ch_dir = dest / CH_DIRS[chapter]
        ch_dir.mkdir(parents=True, exist_ok=True)
        stem = f"圖{num}_{title}"
        got: list[str] = []
        source_note = ""

        if kind == "drawio":
            drawio_name, page = src
            src_dir = ch_dir / "可編輯原始檔_drawio"
            src_dir.mkdir(exist_ok=True)
            shutil.copy2(figures_dir / drawio_name, src_dir / drawio_name)
            got = export_drawio(figures_dir / drawio_name, page, ch_dir / stem)
            source_note = f"可編輯原始檔_drawio/{drawio_name}(第 {page} 分頁)"

        elif kind in ("plot", "debug_plot"):
            fig_stem, generator = src
            base = (DEBUG_SRC / fig_stem) if kind == "debug_plot" else (figures_dir / fig_stem)
            for ext in ("pdf", "png"):
                cand = base.with_suffix("." + ext)
                if cand.exists():
                    shutil.copy2(cand, ch_dir / f"{stem}.{ext}")
                    got.append(ext)
            src_dir = ch_dir / "可編輯原始檔_python"
            src_dir.mkdir(exist_ok=True)
            gen = REPO / generator
            shutil.copy2(gen, src_dir / gen.name)
            source_note = f"可編輯原始檔_python/{gen.name}"

        elif kind == "photo":
            out = ch_dir / f"{stem}.jpg"
            if extract_photo(out):
                got = ["jpg"]
            source_note = "實驗場地照片(無程式來源)"

        if not got:
            missing.append(f"圖{num} {title}")
        rows.append((num, title, ", ".join(got) or "缺", source_note))

    # shared helper modules the generators import
    for chapter, mods in SHARED.items():
        src_dir = dest / CH_DIRS[chapter] / "可編輯原始檔_python"
        if not src_dir.exists():
            continue
        helper = src_dir / "_共用模組"
        helper.mkdir(exist_ok=True)
        for m in mods:
            p = REPO / m
            if p.exists():
                shutil.copy2(p, helper / p.name)

    write_index(dest, rows)
    print(f"wrote {len(rows)} figures to {dest}")
    if missing:
        print("MISSING:", "; ".join(missing))
    return 1 if missing else 0


def write_index(dest: Path, rows) -> None:
    lines = [
        "# 碩士論文圖檔清單",
        "",
        "> 1D 線掃描光達平台之自適應眩光偵測與多重回波濾波硬體架構:高保真數位孿生驗證",
        "",
        "每張圖都附 **PDF(向量,印刷用)** 與 **PNG(快速預覽)**,",
        "並附可編輯原始檔:draw.io 繪製的圖給 `.drawio`,Matplotlib 產生的圖給產生它的 `.py`。",
        "圖號與論文內文一致。",
        "",
        "## 檔案說明",
        "",
        "- `.drawio` 可用 [draw.io 桌面版](https://www.drawio.com/) 或 https://app.diagrams.net 開啟編輯。",
        "  同一章的圖放在同一個 `.drawio` 檔內,以分頁區分(分頁名 = 本專案內部圖號)。",
        "- `.py` 為產生該圖的腳本;`_共用模組/` 是它們 import 的共用樣式與資料載入模組。",
        "  腳本需在完整專案環境下執行(NumPy / SciPy / Matplotlib,部分需模擬器與 results CSV)。",
        "",
        "## 對照表",
        "",
        "| 論文圖號 | 圖說 | 提供格式 | 可編輯原始檔 |",
        "|---|---|---|---|",
    ]
    for num, title, fmts, note in rows:
        lines.append(f"| 圖 {num} | {title} | {fmts} | {note} |")
    lines += [
        "",
        "## 備註",
        "",
        "- **圖 4-9** 是實驗場地照片,沒有程式來源,直接附原始照片。",
        "- **圖 4-10** 與同一支腳本產生的 `fig5-10_sim_vs_real` 為同一支程式的兩個輸出,",
        "  論文採用的是光暈寬度長條圖(`fig5-10b`)。",
        "- 各章資料夾內的 `.drawio` 檔含該章全部分頁,可能包含論文未採用的草稿分頁。",
        "",
    ]
    (dest / "圖片清單.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
