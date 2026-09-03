"""Build master_thesis.pptx - the thesis section of the job-interview deck.

Target audience: a digital circuit design interview. The narrative is
"I designed a real-time hardware architecture and built the golden reference
model that validates it", not an optics talk.

House rules taken from the user's existing interview deck:
  * on-slide text is telegraphic and large - 28 pt for full-width bullets,
    24 pt in a side column. Never full sentences, never a paragraph.
  * if the content does not fit, split the slide instead of shrinking type.
  * every slide carries exactly one figure, all reused from the thesis.
  * the detail lives in the speaker notes (Traditional Chinese), not on the slide.

Structure (10 slides): cover / forward model x2 / algorithm x4 / results x3.

The deck inherits the theme of the user's existing interview deck so the
slides can later be pasted into it without restyling.

Note: there is no LibreOffice on this machine. To check the layout, export the
deck to PNG through PowerPoint COM (Presentations.Open then SaveCopyAs with
format 18) and read the pages back.

Usage:
    python -m tools.build_thesis_pptx
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

# --- paths ---------------------------------------------------------------
REPO = Path(__file__).resolve().parents[1]
DECK_DIR = Path(r"C:\Users\ian09\Desktop\academic\研究所申請\實習相關資料")
TEMPLATE = DECK_DIR / "Interview_Presentation_Ian.pptx"
OUT = DECK_DIR / "master_thesis.pptx"

ASSETS = REPO / "results" / "pptx_assets"
FIGURES = REPO / "figures"

FIG = {
    "platform": ASSETS / "fig3-1_platform.png",
    "forward_model": ASSETS / "fig5-1_pipeline.png",
    "sim_vs_real": FIGURES / "fig5-10_sim_vs_real.png",
    "glare_hist": ASSETS / "fig4-1_glare_hist.png",
    "ours_pipeline": ASSETS / "fig4-3_ours_pipeline.png",
    "stage3": ASSETS / "fig4-7_stage3.png",
    "region": ASSETS / "fig4-8_condC.png",
    "glare_removal": FIGURES / "ch6_pic" / "fig6-14_glare_removal.png",
    "recall_bars": FIGURES / "nstc" / "fig3_multiscene_recall.png",
    "cost_tradeoff": FIGURES / "ch6_pic" / "fig6-10_cost_tradeoff.png",
}

SUBTITLE = "M.S. Thesis - LiDAR Glare Suppression Architecture"

# --- layout constants (13.333 x 7.5 in slide) ----------------------------
TITLE_BOX = (0.92, 0.28, 11.50, 1.05)
GRAY = RGBColor(0x40, 0x40, 0x40)
LIGHT_GRAY = RGBColor(0x7F, 0x7F, 0x7F)

WIDE_PT = 28  # full-width bullets: keep each under ~55 characters (one line)
COL_PT = 24  # side column: ~33 characters per line, two lines at most

# wide figure: three one-line bullets on top, banner figure underneath
WIDE_TEXT = (0.92, 1.50, 11.50, 1.75)
WIDE_FIG_TOP, WIDE_FIG_BOTTOM = 3.30, 6.85
CAPTION_BOX = (0.92, 6.92, 11.50, 0.45)

# tall figure: bullet column on the left, figure on the right
COL_TEXT = (0.92, 1.50, 5.75, 5.50)
COL_FIG = (6.95, 1.45, 5.95, 5.55)


# --- helpers -------------------------------------------------------------
def _blank(prs, layout_idx: int = 1):
    """Add a slide from the template layout and strip its body placeholders."""
    slide = prs.slides.add_slide(prs.slide_layouts[layout_idx])
    for shape in list(slide.shapes):
        if shape.is_placeholder and shape.placeholder_format.idx != 0:
            shape._element.getparent().remove(shape._element)
    return slide


def _set_title(slide, headline: str, sub: str | None = SUBTITLE):
    """Two-run title: bold headline plus a smaller thesis-name line."""
    ph = slide.shapes.title
    left, top, width, height = TITLE_BOX
    ph.left, ph.top = Inches(left), Inches(top)
    ph.width, ph.height = Inches(width), Inches(height)

    tf = ph.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = headline
    run.font.size = Pt(30)
    run.font.bold = True
    if sub:
        sub_run = tf.add_paragraph().add_run()
        sub_run.text = sub
        sub_run.font.size = Pt(13)
        sub_run.font.bold = False
        sub_run.font.color.rgb = LIGHT_GRAY
    return ph


def _bullets(slide, box, lines, size, space_after=8):
    left, top, width, height = box
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        run = para.add_run()
        run.text = "\u25aa  " + line
        run.font.size = Pt(size)
        run.font.color.rgb = GRAY
        para.space_after = Pt(space_after)
        para.line_spacing = 1.05
        # hanging indent: a wrapped second line aligns under the text, not the marker
        pPr = para._p.get_or_add_pPr()
        pPr.set("marL", str(Inches(0.30)))
        pPr.set("indent", str(-Inches(0.30)))
    return tb


def _caption(slide, text, box=CAPTION_BOX, size=15):
    left, top, width, height = box
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.italic = True
    run.font.color.rgb = LIGHT_GRAY
    return tb


def _fit(path: Path, area, valign="middle") -> tuple[float, float, float, float]:
    """Fit an image inside (left, top, width, height), keeping aspect."""
    left, top, width, height = area
    with Image.open(path) as im:
        aspect = im.size[0] / im.size[1]
    w = min(width, height * aspect)
    h = w / aspect
    dy = 0.0 if valign == "top" else (height - h) / 2.0
    return left + (width - w) / 2.0, top + dy, w, h


def _picture(slide, key, area, valign="middle"):
    path = FIG[key]
    left, top, w, h = _fit(path, area, valign)
    return slide.shapes.add_picture(str(path), Inches(left), Inches(top), Inches(w), Inches(h))


def _notes(slide, text: str):
    slide.notes_slide.notes_text_frame.text = text.strip()


def wide_slide(prs, headline, lines, fig_key, caption, notes):
    """Three short bullets on top, wide figure underneath."""
    assert len(lines) <= 3, "wide layout holds three bullets; split the slide"
    slide = _blank(prs)
    _set_title(slide, headline)
    _bullets(slide, WIDE_TEXT, lines, WIDE_PT)
    _picture(slide, fig_key, (0.92, WIDE_FIG_TOP, 11.50, WIDE_FIG_BOTTOM - WIDE_FIG_TOP))
    if caption:
        _caption(slide, caption)
    _notes(slide, notes)
    return slide


def column_slide(prs, headline, lines, fig_key, notes):
    """Bullet column on the left, tall figure on the right."""
    assert len(lines) <= 6, "column layout holds six bullets; split the slide"
    slide = _blank(prs)
    _set_title(slide, headline)
    _bullets(slide, COL_TEXT, lines, COL_PT, space_after=6)
    _picture(slide, fig_key, COL_FIG, valign="top")
    _notes(slide, notes)
    return slide


# --- slides --------------------------------------------------------------
def slide_cover(prs):
    slide = _blank(prs, layout_idx=2)
    ph = slide.shapes.title
    ph.left, ph.top = Inches(0.92), Inches(0.55)
    ph.width, ph.height = Inches(11.50), Inches(1.70)
    tf = ph.text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = "Adaptive Glare Detection and Multi-Echo Filtering"
    run.font.size = Pt(32)
    run.font.bold = True
    sub = tf.add_paragraph().add_run()
    sub.text = "A real-time hardware architecture for 1D line-scan LiDAR"
    sub.font.size = Pt(18)
    sub.font.color.rgb = LIGHT_GRAY

    _picture(slide, "platform", (1.30, 2.45, 10.70, 4.05))
    _caption(
        slide,
        "940 nm line-scan LiDAR  |  32x32 SPAD  |  TDC and histogram on a Kintex-7 KC705"
        "  |  M.S. Thesis, Institute of Electronics, NYCU",
        box=(0.92, 6.72, 11.50, 0.62),
        size=14,
    )
    _notes(
        slide,
        """
題目一句話:在 SPAD 線掃描光達上,於 histogram 層即時偵測並修正高反射目標造成的眩光鬼影。
平台:940nm 雷射 + 振鏡掃描,32x32 SPAD,TDC 與直方圖累積都在 Kintex-7 KC705 上。
這頁只要交代「這是一個硬體題目」:演算法最終要落在 FPGA,所以整份報告的判準是延遲、面積與可實作性。
三段:先講我自建的物理模型(驗證環境),再講演算法為什麼這樣設計,最後是量化結果。
""",
    )
    return slide


def slide_forward_model(prs):
    return wide_slide(
        prs,
        "Digital Twin: the Forward Model",
        [
            "Ground truth is unmeasurable -> build a golden model",
            "SPAD stage: trigger probability, not photon counts",
            "Pile-up and blooming emerge, nothing injected",
        ],
        "forward_model",
        "Dead time, Geiger saturation, inhomogeneous Poisson.  Ground truth bypasses the noise chain.",
        """
重點:這是驗證環境,不是模擬玩具。硬體上量不到 ground truth,所以我自己建一個 bit-true 的物理模型當黃金參考。
五段鏈:場景 -> 光線追蹤(每像素 2x2 子光線,處理混合像素)-> 三通道 BRDF(diffuse / specular / retro)
-> SPAD 物理 -> 直方圖。
最關鍵的是 SPAD 那一段:不是「加高斯雜訊」,而是算每個 bin 的觸發機率,含死區與蓋革飽和。
因為是這樣算的,pile-up 造成的測距 walk 和眩光的 blooming 都是自己長出來的,不是我手動畫上去的。
可以主動講誠信:原本有一層 veiling 是手動注入的,我推導不出來,就把它整層砍掉並重跑所有數據。
面試官若問「為什麼不直接用實機資料」-> 實機沒有 ground truth,也無法掃描上百種場景與參數。
""",
    )


def slide_calibration(prs):
    return column_slide(
        prs,
        "Calibrated Against the Bench",
        [
            "Bench: 3 materials, one parameter set",
            "Falsified: glare is not gated by material",
            "One fixed lens PSF explains all three",
            "Halo px 1.5/6.5/9.0 vs real 1.5/6.5/8.0",
            "Retro target held out of the fit",
            "Fidelity IoU 0.312 -> 0.700",
        ],
        "sim_vs_real",
        """
這頁是「憑什麼相信這個模型」。做法:同一個目標換三種材質(消光黑 / 白 / 反光貼條)在光學桌上量,
用同一組參數要求模型三種都對得上。目標在 2.889 m,背景白屏在 4.547 m。
兩個原本的假設被實機推翻:① 眩光不是只有高反射材質才有(消光黑也暈開 1.5 px)
② 不是強度分層,而是單一固定的透鏡 PSF。校正後 sigma_x 從 1.5 px 改成 6.97 px。
反光材質是「留出驗證」:擬合只用黑與白,反光那組是拿來考模型的,預測 9.0 px vs 實測 8.0 px。
指標定義也要講:不能拿幾何真值當基準,因為實機本來就受眩光影響、halo 區裡真值全是背景;
所以我定義保真度 = 孿生宣稱的像素與實機宣稱的像素之 IoU,並限縮在 bloom band。0.312 -> 0.700,超過兩倍。
深度誤差 1.23 / 1.46 / 2.06 -> 0.67 / 0.73 / 1.05 個 TDC bin。
""",
    )


def slide_problem(prs):
    return wide_slide(
        prs,
        "The Strongest Echo Cannot Work",
        [
            "Ghost peak is larger than the true background peak",
            "Background recall is exactly 0%, by construction",
            "Not a threshold issue - one output slot per pixel",
        ],
        "glare_hist",
        "Fix it inside the histogram, under FPGA rules: no division, no sorting, fixed latency.",
        """
問題定義頁。眩光像素的直方圖長這樣:橘色的鬼影峰比綠色的真背景峰還高。
平台現行做法是取最強回波(CoM 抽最強峰),所以它一定回報鬼影 —— 背景在輸出階段就不存在了。
關鍵論點:background recall 恆為 0 不是靈敏度不夠,是「單一目標輸出框架」的結構性限制。
這也解釋了為什麼後面 OS-CFAR 花了排序成本還是贏不了 —— 它改善的是偵測靈敏度,不是輸出框架。
所以必須在 histogram 還沒被塌縮成一個深度之前就把第二峰救回來。
最後那行是後面每個設計決策的來源:不用除法、不用排序、延遲固定。
""",
    )


def slide_pipeline(prs):
    return wide_slide(
        prs,
        "Four-Stage In-Histogram Pipeline",
        [
            "Stage 0: noise floor by power-of-two shifts",
            "Stage 1: top-2 echoes in two registers, no sorter",
            "Stage 2: 1/R^2 threshold as a 3-entry LUT, no divider",
        ],
        "ours_pipeline",
        "Fixed 91-cycle front end.  All 32 channels of a scan row resolve their first peak in one pass.",
        """
這頁講「每一個階段背後的硬體理由」,不要只念流程。
Stage 0:雜訊底取直方圖頭尾兩段的較小值(避免被回波污染),平均只用 2 的冪次位移。
Stage 1:滑動視窗和(CoM)找峰,只保留最大與次大兩組暫存器 —— 這是刻意的,因為排序在 FPGA 上很貴。
        對照組 OS-CFAR 必須排序才能取序統計量,它的延遲 13us、FLOPs 83.9M 就是這樣來的。
Stage 2:飽和門檻要隨距離變(雷射方程 1/R^2),但除法不能做,所以做成三段 LUT + 右移,
        分界點 4.125 / 11.625 m 對應 bin 11 / 31。
若被追問:這裡的 2.8 MFLOP 主要是滑動和的加法與比較,不是乘法。
""",
    )


def slide_stage3(prs):
    return column_slide(
        prs,
        "Stage 3: Two Layers, Not One Threshold",
        [
            "Single threshold: detection vs extent",
            "Too high: the dim halo rim is lost",
            "Too low: clean pixels get pulled in",
            "Layer 1 - strict per-channel trigger",
            "Layer 2 - expand to the object edge",
            "Cond A not re-tested inside region",
        ],
        "stage3",
        """
這是最能講設計思路的一頁,面試時花最多時間在這裡。
先講單層版本的矛盾:偵測門檻和作用範圍如果共用同一個門檻,兩者會互相打架 ——
blooming 的 halo 外緣比較暗,門檻拉高就撈不回外緣,門檻放低又會誤抓乾淨像素。
解法是把「偵測」和「範圍」解耦:
  Layer 1 只負責觸發,維持嚴格(A 主峰飽和、B 次峰有效、C 鄰通道在同一表面);
  Layer 2 負責範圍,從觸發通道往左右展開,直到通道間深度不連續(= 物體邊界)為止。
等價於取連通分量。區域內刻意不重測 cond_A,因為暗的外緣正是它過不了的,而撈回它就是目的。
一句話總結:Strict conditions trigger once; continuity defines the extent.
消融實驗誠實補充:兩層設計在眩光場景把 RMSE 從 3.41 降到 2.36、recall 0.780 -> 0.883;
但 cond_A/B/C 個別移除在 S1-S6 上逐位元不變,代表這六個場景沒有考驗到那三個條件 —— 論文裡照實寫。
""",
    )


def slide_latency(prs):
    return wide_slide(
        prs,
        "Fixed Latency by Construction",
        [
            "A whole row of first peaks is already resolved",
            "Expansion is a bounded 40-cycle row sweep",
            "91 + 40 = 131 cycles @ 100 MHz = 1.31 us",
        ],
        "region",
        "Latency does not depend on frame size.  Cost of the spatial term: one comparator per channel.",
        """
這頁回答面試官一定會問的「你那個往外展開,不就是不定長迴圈嗎?延遲怎麼可能固定?」
答案:因為一整列 32 通道的第一峰是同時建好的,展開只是在已知的一列上左右掃,
最壞情況就是掃完整列 = 40 cycles,有界。所以總延遲 91 + 40 = 131 cycles,@100MHz = 1.31us,
而且與影像大小無關(換成更多列也還是 1.31us,只是吞吐量不同)。
上半圖:觸發通道往左右展開,遇到 |delta b1| > delta_T 就停 —— 那就是物體邊界。
下半圖:cond_C 的作用 —— 孤立的假峰左右鄰居都對不上,不會觸發,避免把雜訊當眩光。
cond_C 的硬體成本就是一個比較器。
""",
    )


def slide_glare_removal(prs):
    return column_slide(
        prs,
        "What It Removes",
        [
            "Glare ghosts removed: 75-92%",
            "Depth RMSE 7.15 -> 1.77 m (S2)",
            "Background recall 0.00 -> 0.95",
            "Target range walk = pile-up, scored apart",
            "Residual sits on the outer halo rim",
        ],
        "glare_removal",
        """
四個場景,每列由左至右:真值 / 平台現況(取最強回波)/ 本方法 / 差異圖。
差異圖:綠色是被移除的鬼影、橘色是還沒救回來的、藍色是物體本體的 pile-up walk。
數字:鬼影移除 75-92%(S2 91%、S3 75%、S5 84%、S6 92%),S2 的 RMSE 從 7.15 掉到 1.77 m。
誠實的量測口徑(主動講會加分):物體本體上約 0.6-0.7 m 的讀近誤差,
在平台現況和本方法上是同一批像素 —— 那是前端 pile-up,不是眩光。
如果混在一起算,成果會從「移除 91% 眩光鬼影」被稀釋成「56%」,所以我把兩者分開計。
剩下沒救回來的像素集中在 halo 最外緣:那裡背景回波已經被 PSF 蓋掉,直方圖裡真的沒有第二峰可撈。
""",
    )


def slide_recall(prs):
    return wide_slide(
        prs,
        "Background Recovery Across Scenes",
        [
            "Baseline: exactly 0% in every glare scene",
            "OS-CFAR 0.4-2.6% - sorting is not the fix",
            "Proposed: 71-95% per scene, 73% over 120 scenes",
        ],
        "recall_bars",
        "Post-processing ceilings sit about 10 points higher, at 10^4 x the latency.",
        """
這頁證明結論不是只在一個場景成立。五個演算法、九個場景,外加 120 張隨機場景的分布級測試集。
灰色(平台現況)在每個眩光場景都是精確的 0.0% —— 這就是前面說的結構性限制,圖上看得最清楚。
OS-CFAR 只有 0.4-2.6%,而且我掃過它的 alpha 從 1.1 到 4.0,全域不敏感 ——
可以直接下結論:這個 baseline 不可能靠調參變強,限制它的是輸出框架。
本方法 71-95%,分布級平均 73%。後處理法(點雲幾何 / U-Net)天花板 83%,但慢四個數量級。
公平性:五個演算法都用同一條事先宣告的調參規則(情境等權、最小平均 RMSE),不是挑對自己有利的參數。
""",
    )


def slide_tradeoff(prs):
    return column_slide(
        prs,
        "Accuracy, Latency, Hardware Cost",
        [
            "1.31 us, 2.8 MFLOP per frame",
            "Baseline it replaces: 0.88 us",
            "Post-processing: 30-69 ms, 10^4 x",
            "OS-CFAR: 83.9 MFLOP, no gain",
            "d_min = 2 sigma of PSF, predicted",
            "Next: RTL, bit-true against this twin",
        ],
        "cost_tradeoff",
        """
收尾頁,講清楚這個架構贏在哪、不贏在哪。
橫軸是每幀管線延遲(log),縱軸是 120 張場景的深度 RMSE,點面積是 FLOPs。
本方法在左上的即時區間內:1.31us / 2.8 MFLOP,延遲跟它要取代的 baseline 同級(0.88us)。
右邊兩個後處理法確實比較準,但它們是批次處理、要先把整幀存起來,69ms 和 30ms,差四個數量級。
OS-CFAR 在左下角:花了排序的代價,精度卻和 baseline 一樣。
分析深度的點:橫向解析度極限可以由 PSF 的 2 sigma 直接預測(5m 處 9.5 cm),再用實驗驗證 ——
是「量出系統的物理極限」,不是調參調出來的數字。
未來工作:把這條管線寫成 RTL,用這個孿生當 golden model 做 bit-true 比對;
以及硬體即時量測環境光來更新雜訊門檻(目前門檻正比於環境光,在 10000 kcps 會退化成 baseline)。
""",
    )


def build():
    prs = Presentation(str(TEMPLATE))
    # keep the template's theme and layouts, drop every inherited slide
    xml_slides = prs.slides._sldIdLst
    for sld in list(xml_slides):
        rid = sld.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        )
        prs.part.drop_rel(rid)
        xml_slides.remove(sld)

    slide_cover(prs)
    slide_forward_model(prs)
    slide_calibration(prs)
    slide_problem(prs)
    slide_pipeline(prs)
    slide_stage3(prs)
    slide_latency(prs)
    slide_glare_removal(prs)
    slide_recall(prs)
    slide_tradeoff(prs)

    prs.save(str(OUT))
    print(f"wrote {OUT}  ({len(prs.slides._sldIdLst)} slides)")


if __name__ == "__main__":
    build()
