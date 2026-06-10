"""Build the SPAD-LiDAR progress-report PPTX (v2) on top of the lab template.

v2 changes (advisor feedback):
  * No "Read it:" lead-ins -- figure explanations are direct statements.
  * Figure-heavy slides are split: one narration page + one large-figure page
    (so in-figure text is never shrunk too small).
  * A "Why a digital twin?" slide (naive Poisson degradation is invertible ->
    a DL denoiser hits ~100% and proves nothing; real specular+SPAD physics is
    non-invertible -> the benchmark is meaningful).
  * Formulas (rendered math, not code) on optics / SPAD / OURS / why-twin slides.
  * 11 dataset scene types shown as a real per-type GT montage.
  * Corrected 3-axis positioning figure (pipeline-latency: OURS 0.91 us).
  * Reworked simulator-validation slide.
  * References slide (RW1-5).

Design rules: title 36 pt, body 24 pt.  Template chrome (NYCU bars + logo) comes
from template.pptx; content slides use the "Title Only" layout.

Pre-reqs (run once if missing):
    python -m tools.report_stage1_figures      # stage1 figures (incl. positioning)
    python -m tools.make_scene_montage         # scene_types_montage.png
    python -m tools.make_equations             # eq/*.png
Run:  python -m tools.build_report_pptx
Out:  results/report/SPAD_LiDAR_Report_v2.pptx
"""
from __future__ import annotations
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = os.path.join(ROOT, "template.pptx")
OUT = os.path.join(ROOT, "results", "report", "SPAD_LiDAR_Report_v2.pptx")
ST1 = os.path.join(ROOT, "results", "report", "stage1")
FIG = os.path.join(ROOT, "results", "figures")
RPT = os.path.join(ROOT, "results", "report")
EQ = os.path.join(ROOT, "results", "report", "eq")
DATA = os.path.join(ROOT, "data")

def st1(n): return os.path.join(ST1, n)
def fig(n): return os.path.join(FIG, n)
def eq(n): return os.path.join(EQ, f"eq_{n}.png")

NAVY = RGBColor(0x1F, 0x38, 0x64)
INK = RGBColor(0x22, 0x22, 0x22)
RED = RGBColor(0xC0, 0x50, 0x4D)
GREY = RGBColor(0x55, 0x55, 0x55)
FONT = "Calibri"
EAFONT = "Microsoft JhengHei"

CL, CT, CR, CB = 0.55, 1.40, 12.78, 7.10
CW = CR - CL
CH = CB - CT

TITLE_LAYOUT = 0
ONLY_LAYOUT = 5


# ------------------------------------------------------------------ text utils
def _runs(paragraph, text, size, color, bold_default=False):
    for i, part in enumerate(text.split("**")):
        if part == "":
            continue
        r = paragraph.add_run()
        r.text = part
        r.font.size = Pt(size)
        r.font.name = FONT
        r.font.color.rgb = color
        r.font.bold = bold_default or (i % 2 == 1)
        ea = r._r.rPr.makeelement(
            "{http://schemas.openxmlformats.org/drawingml/2006/main}ea", {})
        ea.set("typeface", EAFONT)
        r._r.rPr.append(ea)


def add_text(slide, l, t, w, h, items, size=24, anchor=MSO_ANCHOR.TOP,
             align=PP_ALIGN.LEFT, color=INK, line_spacing=1.0):
    tb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    first = True
    for lvl, txt in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_after = Pt(5)
        if lvl == 0:
            _runs(p, "▪  " + txt, size, color)
        elif lvl == 1:
            p.space_after = Pt(3)
            _runs(p, "      –  " + txt, size - 2, GREY)
        else:
            _runs(p, txt, size, color)
    return tb


def _imgsize(path):
    with Image.open(path) as im:
        return im.size


def place_image(slide, path, box_l, box_t, box_w, box_h,
                halign="center", valign="middle"):
    iw, ih = _imgsize(path)
    ar = iw / ih
    w = box_w
    h = w / ar
    if h > box_h:
        h = box_h
        w = h * ar
    if halign == "center":
        l = box_l + (box_w - w) / 2
    elif halign == "left":
        l = box_l
    else:
        l = box_l + (box_w - w)
    if valign == "middle":
        tt = box_t + (box_h - h) / 2
    elif valign == "top":
        tt = box_t
    else:
        tt = box_t + (box_h - h)
    slide.shapes.add_picture(path, Inches(l), Inches(tt), Inches(w), Inches(h))
    return l, tt, w, h


def set_title(slide, text):
    if slide.shapes.title is not None:
        tf = slide.shapes.title.text_frame
        tf.clear()
        _runs(tf.paragraphs[0], text, 36, NAVY, bold_default=True)
    return slide


def slide_title_only(prs):
    return prs.slides.add_slide(prs.slide_layouts[ONLY_LAYOUT])


# ----------------------------------------------------------------- slide kinds
def render_text(prs, title, bullets, size=24, eqs=None, eq_h=1.05):
    """Text slide; optional equation PNGs stacked & centered at the bottom."""
    s = slide_title_only(prs)
    set_title(s, title)
    n = len(eqs) if eqs else 0
    band = 0 if not n else (eq_h * n + 0.25)
    add_text(s, CL, CT, CW, CH - band, bullets, size=size)
    if n:
        y = CB - band + 0.15
        for ep in eqs:
            _, tt, _, h = place_image(s, ep, CL, y, CW, eq_h,
                                      halign="center", valign="top")
            y = tt + h + 0.18
    return s


def render_figure_full(prs, title, figpath, takeaway=None, caption=None):
    """A page dominated by one large figure (the paired narration is a
    separate slide)."""
    s = slide_title_only(prs)
    set_title(s, title)
    top = CT
    if caption:
        add_text(s, CL, top, CW, 0.34, [(-1, caption)], size=15,
                 align=PP_ALIGN.CENTER, color=GREY)
        top += 0.36
    band = 0.46 if takeaway else 0.0
    place_image(s, figpath, CL, top, CW, CB - top - band,
                halign="center", valign="middle")
    if takeaway:
        add_text(s, CL, CB - band + 0.04, CW, band, [(-1, takeaway)], size=20,
                 align=PP_ALIGN.CENTER, color=NAVY)
    return s


def render_fig_side(prs, title, figpath, bullets, size=24, fig_frac=0.46):
    s = slide_title_only(prs)
    set_title(s, title)
    fw = CW * fig_frac
    place_image(s, figpath, CL, CT, fw, CH, halign="left", valign="middle")
    tx = CL + fw + 0.35
    add_text(s, tx, CT, CR - tx, CH, bullets, size=size,
             anchor=MSO_ANCHOR.MIDDLE)
    return s


def render_fig_top(prs, title, figpath, bullets, fig_h_max=2.4, size=24):
    s = slide_title_only(prs)
    set_title(s, title)
    _, tt, _, h = place_image(s, figpath, CL, CT, CW, fig_h_max,
                              halign="center", valign="top")
    y = tt + h + 0.12
    add_text(s, CL, y, CW, CB - y, bullets, size=size)
    return s


def render_two_fig_top(prs, title, figs, bullets, fig_h_max=2.7, size=24,
                       captions=None):
    s = slide_title_only(prs)
    set_title(s, title)
    gap = 0.3
    cell_w = (CW - gap) / 2
    bottom = CT
    for i, fp in enumerate(figs):
        bx = CL + i * (cell_w + gap)
        _, tt, _, h = place_image(s, fp, bx, CT, cell_w, fig_h_max,
                                  halign="center", valign="top")
        bottom = max(bottom, tt + h)
        if captions:
            add_text(s, bx, tt + h + 0.02, cell_w, 0.3, [(-1, captions[i])],
                     size=13, align=PP_ALIGN.CENTER, color=GREY)
    y = bottom + (0.38 if captions else 0.12)
    add_text(s, CL, y, CW, CB - y, bullets, size=size)
    return s


def add_table(slide, l, t, w, h, headers, rows, header_size=15, body_size=14,
              bold_cells=None):
    nr, nc = len(rows) + 1, len(headers)
    gtab = slide.shapes.add_table(nr, nc, Inches(l), Inches(t),
                                  Inches(w), Inches(h)).table
    for j, htxt in enumerate(headers):
        c = gtab.cell(0, j)
        c.text = ""
        p = c.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        _runs(p, htxt, header_size, RGBColor(0xFF, 0xFF, 0xFF), bold_default=True)
        c.fill.solid(); c.fill.fore_color.rgb = NAVY
    bold_cells = bold_cells or set()
    for i, row in enumerate(rows, start=1):
        for j, val in enumerate(row):
            c = gtab.cell(i, j)
            c.text = ""
            p = c.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if j > 0 else PP_ALIGN.LEFT
            hot = (i - 1, j) in bold_cells
            _runs(p, str(val), body_size, RED if hot else INK, bold_default=hot)
            c.fill.solid()
            c.fill.fore_color.rgb = (RGBColor(0xEE, 0xF1, 0xF7) if i % 2 == 0
                                     else RGBColor(0xFF, 0xFF, 0xFF))
    return gtab


# ============================================================= build the deck
def build():
    prs = Presentation(TPL)
    xml_slides = prs.slides._sldIdLst
    for sld in list(xml_slides):
        rId = sld.get(qn("r:id"))
        if rId:
            prs.part.drop_rel(rId)
        xml_slides.remove(sld)

    # ---- 1. Title ------------------------------------------------------
    s = prs.slides.add_slide(prs.slide_layouts[TITLE_LAYOUT])
    if s.shapes.title is not None:
        tf = s.shapes.title.text_frame; tf.clear()
        _runs(tf.paragraphs[0],
              "Adaptive Glare Detection & Multi-Echo Filtering",
              34, NAVY, bold_default=True)
        _runs(tf.add_paragraph(), "for a 1D Line-Scan SPAD LiDAR",
              30, NAVY, bold_default=True)
    body = None
    for ph in s.placeholders:
        if ph.has_text_frame and ph != s.shapes.title:
            body = ph; break
    if body is not None:
        tf = body.text_frame; tf.clear()
        _runs(tf.paragraphs[0], "A High-Fidelity Digital-Twin Validation",
              22, GREY)
        _runs(tf.add_paragraph(), "Progress Report · SPAD Meeting", 18, GREY)

    # ---- 2. Outline ----------------------------------------------------
    render_text(prs, "Outline", [
        (0, "**1. Motivation & the gap** — why on-sensor glare suppression"),
        (0, "**2. The digital twin** — why, and the physics-grade forward model"),
        (0, "**3. The five algorithms** — two floors, OURS, two ceilings"),
        (0, "**4. Dataset & training** — 11 structured scene types, B4 U-Net"),
        (0, "**5. Simulation results & discussion** — the weight of this report"),
        (0, "**6. Status & next steps**"),
        (-1, ""),
        (-1, "Simulator + 5 algorithms + dataset + benchmark are **complete**; FPGA is the next phase."),
    ])

    # ---- 3-4. Problem (narration + figure) -----------------------------
    render_text(prs, "Problem: HR targets flood the SPAD", [
        (0, "SPAD direct-ToF LiDAR builds a **per-pixel timing histogram**; HR targets (signs, cones, retro-reflectors) saturate it."),
        (0, "Three coupled artifacts — **pile-up · blooming · veiling** → ghost points + a **buried background**."),
        (0, "Safety-critical, and cheapest to fix **on-sensor (µs)** — before the point cloud leaves the chip."),
        (0, "Next page: the same scene in ground truth vs what a real SPAD measures."),
    ])
    render_figure_full(prs, "Problem: HR targets flood the SPAD",
        st1("stage1_twin_gt_vs_measured.png"),
        takeaway="Left: GT depth.  Center: measured — a bright ghost ring around the HR box.  Right: the error — the wall behind it is lost.")

    # ---- 5. Related work table ----------------------------------------
    s = slide_title_only(prs); set_title(s, "Related work & the dilemma")
    add_table(s, CL, CT, CW, 3.1,
        ["Ref", "Approach", "Level", "HR-glare?", "Real-time on-sensor?"],
        [
        ["RW1 Tontini'24", "Pile-up compensation", "Timing", "partial (single-tgt)", "timing-level"],
        ["RW2 Sun'22", "DNN super-resolution", "Post / off-sensor", "no", "no"],
        ["RW3 Seo'20", "Same SPAD/TDC HW", "Hardware", "different problem", "yes (other task)"],
        ["RW4 Man'21", "Multi-echo downstream", "Point cloud", "downstream use", "no"],
        ["RW5 Pan'25", "Point-cloud post-proc", "Post", "different goal", "no"],
        ])
    add_text(s, CL, CT + 3.25, CW, CB - (CT + 3.25), [
        (0, "Two horns: **fast-but-blind** (strongest / CFAR) vs **accurate-but-slow** (post-processing)."),
        (0, "The right-hand columns are chosen so the **empty cell** is obvious: no row is both HR-glare-aware and real-time on-sensor."),
        (0, "We **reuse** RW1's pile-up physics to build the twin — but RW1 is not itself a glare method."),
    ], size=22)

    # ---- 6. The gap (fixed positioning figure) ------------------------
    render_fig_side(prs, "The gap & where OURS sits",
        st1("stage1_positioning_axes.png"),
        [
        (0, "**GAP:** no **hardware-level, single-pass, in-histogram** correction of HR glare with **background recall**."),
        (0, "Axes: accuracy under glare (↑) vs latency (log, ↓); bubble = background recall."),
        (1, "Pre-proc (B1/B2/OURS): streaming µs. Post-proc (B3/B4): off-sensor ms."),
        (0, "OURS sits in the empty quadrant — **ceiling-class accuracy at floor-class latency**, with recall."),
        ], fig_frac=0.46)

    # ---- 7. Approach & contributions ----------------------------------
    render_text(prs, "Our approach & contributions", [
        (0, "**OURS:** adaptive glare detection + multi-echo filtering, single-pass **inside the histogram**."),
        (0, "Recovers the **background 2nd echo** that strongest-echo throws away."),
        (0, "**Hardware-reducible:** add / compare / shift only — no float division, no sorting."),
        (-1, ""),
        (-1, "**Contributions:**"),
        (0, "(1) the digital-twin methodology  (2) OURS, the in-histogram glare pipeline  (3) a fair 5-algorithm, 3-axis benchmark"),
    ])

    # ---- 8. Progress snapshot -----------------------------------------
    render_text(prs, "Progress snapshot (this report)", [
        (0, "✅ **Digital twin** — full forward model + literature validation"),
        (0, "✅ **5 algorithms** (B1, B2, OURS, B3, B4), unified interface, **60 unit tests pass**"),
        (0, "✅ **Structured dataset** (11 types) — 7000 scenes, 5000 / 1000 / 1000 split"),
        (0, "✅ **B4 U-Net trained** (residual + masked-L1 loss); benchmark regenerated"),
        (0, "✅ **Final benchmark + S5 d_min(R) sweep** complete, publication-styled figures"),
        (0, "⏳ Pending: full S6 ΔR sweep · **FPGA implementation**"),
    ])

    # ---- 9. WHY a digital twin? (NEW, formulas) -----------------------
    render_text(prs, "Why build a digital twin?", [
        (0, "Our goal is **glare correction** — so the corruption must be **realistic**, not assumed."),
        (0, "**Naive shortcut:** add Poisson/Gaussian noise onto GT depth, then learn to denoise. This degradation is **invertible / near-linear** — a DL model overfits and reports ~100% on its own synthetic test. **It proves nothing.**"),
        (0, "**Our twin** applies **specular BRDF + SPAD physics** (pile-up, dead-time, Geiger). The corruption is **non-invertible and structured** (ghost rings, buried background)."),
        (0, "Only then is the 5-algorithm comparison **meaningful** — the result is earned, not baked in."),
    ], eqs=[eq("naive"), eq("real")], eq_h=0.95)

    # ---- 10. Forward model overview -----------------------------------
    render_fig_top(prs, "The digital twin: forward model",
        st1("stage1_forward_chain.png"),
        [
        (0, "**Scene → Geometry → Optics → SPAD physics → Histogram → GT** — every stage analytical, seeded, reproducible."),
        (0, "Each block transforms the signal; the last emits the histogram a real SPAD would produce. Rich GT/pixel (depth, normal, id, is-HR, layers, is-glare)."),
        (0, "All 5 algorithms see the **same degraded histogram** → no private advantage."),
        ], fig_h_max=2.3)

    # ---- 11. Scene & geometry -----------------------------------------
    render_fig_side(prs, "Scene & geometry",
        fig("scenes_topdown_schematic.png"),
        [
        (0, "1D line-scan, **128×128**, narrow FOV (10°), background wall at **28 m**."),
        (0, "Analytical raycasting: planes / boxes / disks (ellipse) / cylinders."),
        (0, "**4 sub-rays / pixel (2×2)** → honest mixed-pixel edges, not faked."),
        (1, "Figure: top-down map of the S1–S6 test scenes."),
        (0, "Analytical (not mesh Monte-Carlo) → fast **and** exact."),
        ], fig_frac=0.44)

    # ---- 12-13. Optics (narration+formula / figure) -------------------
    render_text(prs, "Optics: reflection & scattering", [
        (0, "Received power = **diffuse** (Lambertian, cosθ) + **specular** (Cook-Torrance microfacet, D·G·F), scaled by **1/R²** geometry."),
        (0, "The specular lobe **spikes near the surface normal** — this is the retro-reflective flood."),
        (0, "So an HR sign blooms while a same-distance matte object does **not**. Not “single ρ × power.”"),
    ], eqs=[eq("optics")], eq_h=1.25)
    render_figure_full(prs, "Optics: reflection & scattering",
        st1("stage1_optics_brdf.png"),
        takeaway="Diffuse is broad (cosθ); the specular lobe is sharp and strong near the normal — the physical cause of HR blooming.")

    # ---- 14-15. SPAD physics (narration+formula / figure) -------------
    render_text(prs, "SPAD physics: trigger probability & pile-up", [
        (0, "Photon arrivals = **inhomogeneous Poisson** (not a photon sum); Geiger mode: ≤ 1 trigger / pulse."),
        (0, "The exp(·) term is **pile-up**: a bin only fires if no earlier bin did."),
        (0, "**Non-paralyzable dead-time (20 ns):** early bins win → counts inflated early, depleted late → **range walk**."),
    ], eqs=[eq("spad")], eq_h=1.15)
    render_figure_full(prs, "SPAD physics: trigger probability & pile-up",
        st1("stage1_pileup_histogram.png"),
        takeaway="The bright HR peak (right) is biased a fraction of a bin earlier than its true range — the clean far wall (left) is not. Real physics, not a bug.")

    # ---- 16-17. Blooming & veiling (narration / figure) ---------------
    render_text(prs, "Blooming & veiling layers", [
        (0, "**Blooming:** a bright source spreads laterally → a same-depth halo (~6 px)."),
        (0, "**Veiling** (Xie 2025): a thin faint **outer ring** of range-anomalous ghosts scattered 5–18 m."),
        (0, "Both are injected in the **forward model** (all algorithms see them); gated by **HR material**, not an intensity threshold."),
        (0, "Veiling is the deliberate hard case separating geometric post-proc (B3) from in-histogram top-2 (OURS)."),
    ])
    render_figure_full(prs, "Blooming & veiling layers",
        st1("stage1_blooming_veiling.png"),
        takeaway="HR surface → same-depth blooming halo → a faint outer veil ring of range-anomalous ghosts.")

    # ---- 18-19. Simulator validation (REWORKED) -----------------------
    render_text(prs, "Is the twin trustworthy?", [
        (0, "**The fair worry:** a simulator you build yourself could be **circular** — quietly rigged to make your own method win."),
        (0, "**Our defense:** we never tune the twin to a target metric. We check that it **reproduces real, published SPAD effects that we did NOT put in by hand.** If the physics were wrong, these would not appear."),
        (0, "**① Range walk:** a real SPAD reads a bright target **slightly too near** — pile-up + dead-time pull the peak to earlier bins. We never coded a “walk”; it **emerges** from the physics, and its size matches Tontini's few-cm measurement."),
        (0, "**② Blooming width** and **③ degradation vs ambient light** also follow the published trends → the twin reflects **real physics**, not our wishes."),
    ])
    render_figure_full(prs, "Is the twin trustworthy?  —  ① range walk",
        st1("stage1_validation_walk.png"),
        takeaway="We claim no single number: the walk stays bounded within one TDC bin; the wobble is sub-bin rounding from the coarse 37.5 cm bin, and the 28 m calibration point lands at −1 cm — in line with the literature.")

    # ---- 20. Algorithm suite ------------------------------------------
    render_text(prs, "Algorithm suite & unified interface", [
        (0, "5 algorithms, **one output contract:** depth_map[H,W] (+ valid / glare flags, intensity)."),
        (0, "**Pre-processing** (eat the histogram): B1, B2, OURS — streaming, µs."),
        (0, "**Post-processing** (eat the multi-echo point cloud): B3, B4 — batch, ms."),
        (-1, ""),
        (0, "Each baseline closes a “why not just…” escape route:"),
        (1, "B1 = do-nothing floor; B2 = adaptive thresholding alone; B3 = geometric ceiling; B4 = learning ceiling."),
    ])

    # ---- 21. Floors B1/B2 ---------------------------------------------
    render_text(prs, "Floors: B1 Strongest & B2 OS-CFAR", [
        (0, "**B1 Strongest:** the industrial floor — echo = center-of-mass of the peak; no glare defense → a full ghost field."),
        (0, "**B2 OS-CFAR:** adaptive threshold + order statistics."),
        (0, "Key result: B2 **detects** the background in the halo, but its single-target output **discards** it → **recall = 0 by design**."),
        (0, "Cost: sorting → **~14× latency, ~64× FLOPs** vs B1, for **zero** gain. Lesson: the lever is echo **selection**, not detection."),
    ], eqs=[eq("com")], eq_h=1.3)

    # ---- 22-23. OURS (narration+formulas / pipeline figure) -----------
    render_text(prs, "OURS: Stage 0–3 in-histogram pipeline", [
        (0, "**Stage 0** robust noise floor → **Stage 1** top-2 echo (peak₁, peak₂) by center-of-mass."),
        (0, "**Stage 2** distance-adaptive saturation I_sat via **bit-shift** (1/R² LUT, no division)."),
        (0, "**Stage 3** glare = cond_A (peak₁ saturated) ∧ cond_B (peak₂ real) ∧ cond_C (neighbor agrees) → **recover peak₂**."),
    ], eqs=[eq("isat"), eq("glare")], eq_h=1.0)
    render_figure_full(prs, "OURS: Stage 0–3 in-histogram pipeline",
        st1("stage1_ours_pipeline.png"),
        takeaway="A single pass: noise floor → top-2 echo → I_sat → glare decision. cond_C reuses the in-flight row — spatial check at no extra latency.")

    # ---- 24. OURS hardware --------------------------------------------
    render_text(prs, "OURS is hardware-reducible (FPGA mapping)", [
        (0, "**No float division:** averages = power-of-two **bit-shifts**; the I_sat LUT is shifts."),
        (0, "**No sorting:** top-2 by running compare over a fixed window."),
        (0, "**Fixed-latency pipeline:** ~0.9 µs / pixel at a 100 MHz target."),
        (0, "Mirrors the TDC_platform Verilog (CoM = weight-sum / window-count divider)."),
        (-1, ""),
        (-1, "This is the “hardware architecture” in the title — contrast B2’s sorter and B3/B4’s MSAC / convolutions."),
    ])

    # ---- 25. Ceilings B3/B4 -------------------------------------------
    render_text(prs, "Ceilings: B3 UDF & B4 U-Net", [
        (0, "**B3 UDF (geometric):** multi-echo point cloud → MSAC background plane → occlusion rule. **Highest recall & lateral resolution**, ms-level."),
        (0, "**B4 mini U-Net (DL):** multi-echo channels → **residual** depth correction (264K params, grid CNN). **Best depth-RMSE & fewest ghosts**, ms-level."),
        (0, "Both consume the **2nd peak B1 discarded** — they are the post-processing ceiling."),
        (-1, ""),
        (-1, "**Two ceilings, not one:** B3 wins recall/resolution; B4 wins RMSE/ghost. OURS’ claim: approach them at **floor latency**."),
    ])

    # ---- 26-27. Dataset 11 types (narration / montage) ----------------
    render_text(prs, "Structured dataset: 11 scene types", [
        (0, "11 enforced types **T0–T10**: flat, single HR/normal, overlap pairs, lateral stripe pairs, multi-object, open road."),
        (0, "Each type enforces its invariant (overlap = aligned columns + partial overlap; lateral = thin stripes + sub-pixel gaps)."),
        (0, "Shapes: box / disk (circle, ellipse) / cylinder — **structured, not random soup**."),
        (0, "Next page: one ground-truth example per type."),
    ])
    render_figure_full(prs, "Structured dataset: 11 scene types",
        os.path.join(RPT, "scene_types_montage.png"),
        takeaway="Every category is explainable and auditable at a glance — from flat backgrounds to overlapping HR pairs and sub-pixel lateral stripes.")

    # ---- 28. Dataset pipeline -----------------------------------------
    render_text(prs, "Dataset generation pipeline", [
        (0, "Forward model per scene → store **histogram (superset) + rich GT** (.npz)."),
        (0, "Multi-echo point cloud **derived on the fly** (not stored) → pre- and post-processing share one source."),
        (0, "Per-scene ambient varied (2000–5000 kcps) for generalization; the benchmark stays fixed."),
        (0, "**Per-type split: train / val / test = 5000 / 1000 / 1000** (test unseen) → every category in every split."),
    ])

    # ---- 29. B4 input & residual --------------------------------------
    render_text(prs, "B4 input & the residual design", [
        (0, "Input: **top-3 echoes × (depth, intensity) = 6-channel grid**; channel 0 = B1 strongest."),
        (0, "**Grid CNN (mini U-Net), not PointNet:** the data is a 128×128 line-scan grid → exploit the spatial neighborhood."),
        (0, "**Residual:** predict the correction to B1 → depth = B1 + residual; clean / background → ≈ 0 (tanh)."),
        (-1, ""),
        (-1, "Why residual: plain absolute regression blurs the background and explodes the ghost count — the net should learn **sparse glare corrections**, not a full repaint."),
    ])

    # ---- 30. B4 training ----------------------------------------------
    render_text(prs, "B4 training setup", [
        (0, "Model: 3-level mini U-Net, **~264K params**; **residual** output (depth = B1 + correction)."),
        (0, "Loss: **plain masked L1** on the residual. The residual design already handles the imbalance — clean / background pixels target ≈ 0, only glare pixels carry a correction."),
        (0, "Adam, lr 1e-3, batch 16, ~60 epochs; trained on Colab (GPU), inferred locally."),
        (0, "We also tried **up-weighting glare pixels** to push recall — but it **over-corrected normal regions** (grabbed clean pixels). So we **deployed the conservative initial version**: it touches only the glare region, with **zero damage to clean pixels**."),
    ])

    # ---- 31. Eval setup -----------------------------------------------
    render_text(prs, "Evaluation setup & fairness", [
        (0, "Scenes: **S1** flat · **S2** single-HR · **S3** multi-object · **S4** ambient sweep · **S5** lateral d_min · **S6** range ΔR."),
        (0, "Metrics: depth RMSE (all / mixed-pixel), **background recall**, depth-layer mIoU, **latency (µs)**, FLOPs, blooming width."),
        (-1, ""),
        (-1, "**Fairness, three ways:**"),
        (1, "degradation injected in the forward model (all see it)"),
        (1, "scored on the **common-valid** pixels (no quiet exclusions)"),
        (1, "latency by **sequential-op count**, not Python wall-clock"),
    ])

    # ---- 32-33. Qualitative (narration / figures) ---------------------
    render_text(prs, "Qualitative results: S2 & S3", [
        (0, "Each panel grid: GT vs B1 / B2 / OURS / B3 / B4; **red = OURS glare flag**."),
        (0, "**B1 & B2** keep the ghost halo around the HR object."),
        (0, "**OURS** narrows blooming and flips halo pixels back to the true background; **B3 / B4** clean it geometrically."),
        (0, "Next page: the depth maps for S2 (single HR) and S3 (multi-object)."),
    ])
    render_two_fig_top(prs, "Qualitative results: S2 & S3",
        [fig("depthmap_s2_single_hr.png"), fig("depthmap_s3_multi_object.png")],
        [(-1, "Top row = GT / B1 / B2; bottom row = OURS / B3 / B4. Red pixels are where OURS recovers the background.")],
        fig_h_max=4.4, size=20, captions=["S2 — single HR box", "S3 — multi-object"])

    # ---- 34-35. Background recall (narration / figure) ----------------
    render_text(prs, "OURS’ unique capability: background recall", [
        (0, "In the glare halo, B1/B2 report a near ghost; **OURS flips to peak₂ = the true 28 m wall.**"),
        (0, "**Depth RMSE (S2):** B1≈B2 (3.6 m) ≫ OURS (1.4 m) → B3/B4 (~0.15 m)."),
        (0, "**Blooming width:** 12 px (B1/B2) → ~2–3 px (OURS/B3/B4) — the halo collapses."),
        (0, "Background recall is **OURS-only** among floor-latency methods (B1/B2 = 0 by design)."),
    ])
    render_figure_full(prs, "OURS’ unique capability: background recall",
        fig("summary_s2_single_hr.png"),
        takeaway="Per-metric bars for S2: OURS collapses both the depth error and the blooming width toward the post-processing ceiling.")

    # ---- 36-37. S5 lateral resolution (narration / figure) ------------
    render_text(prs, "S5 lateral resolution — d_min(R)", [
        (0, "Two thin HR stripes at depth R, shrinking the gap until they merge; d_min = smallest resolvable gap."),
        (0, "**B1/B2 ≈ 20–30 cm**; **OURS = 1–6 cm over 3–20 m** — about **5× finer**, tracking B4 and approaching B3 (1–2 cm)."),
        (0, "R ≥ 21 m is the known test-validity edge (a 5 cm stripe is ~1.5 px, too dim to bloom)."),
        (0, "This is the professor-requested resolution limit, swept every 1 m."),
    ])
    render_figure_full(prs, "S5 lateral resolution — d_min(R)",
        fig("s5_dmin_curve.png"),
        takeaway="Lower is better. OURS (red) sits far below B1/B2, hugging the B3/B4 ceiling across 3–20 m.")

    # ---- 38-39. S4 ambient (narration / figure) -----------------------
    render_text(prs, "S4 ambient-light robustness", [
        (0, "Sweep ambient light from low to extreme (kcps); measure depth RMSE per algorithm."),
        (0, "All methods hold until a knee, then **degrade together** — the signal SNR floor dominates (RMSE ~11.7 m for all)."),
        (0, "Honest limitation: OURS’ advantage is **glare, not background light**."),
        (0, "Next page: the degradation curve."),
    ])
    render_figure_full(prs, "S4 ambient-light robustness",
        fig("s4_ambient_sweep.png"),
        takeaway="Past the SNR knee, no algorithm can recover — glare suppression and ambient robustness are different problems.")

    # ---- 40. Latency-accuracy trade-off -------------------------------
    render_two_fig_top(prs, "Latency–accuracy trade-off",
        [fig("tradeoff_latency_accuracy_s2_single_hr.png"), fig("metric_latency_us.png")],
        [
        (0, "**Pipeline-latency model:** streaming pre-proc = fixed µs; batch post-proc = per-frame ms (log axis)."),
        (0, "**OURS 0.91 µs ≈ B1 0.88 µs**; B2 13 µs (per-CUT sort); **B3 69 ms, B4 30 ms** — µs vs ms spans ~5 orders."),
        (0, "OURS owns the **fast region** at near-ceiling accuracy."),
        ], fig_h_max=2.7, captions=["Pareto: latency vs accuracy (S2)", "Latency per algorithm (log)"])

    # ---- 41. Quantitative table ---------------------------------------
    s = slide_title_only(prs); set_title(s, "Quantitative summary — depth RMSE (m)")
    add_table(s, CL, CT, CW, 2.9,
        ["Scene", "B1", "B2", "OURS", "B3", "B4"],
        [
        ["S1 Flat",      "0.13", "0.07", "0.13", "0.13", "0.02"],
        ["S2 Single-HR", "3.62", "3.62", "1.39", "0.20", "0.15"],
        ["S3 Multi-Obj", "2.82", "2.73", "1.56", "1.20", "0.45"],
        ["S5 Lateral",   "9.63", "9.51", "4.50", "0.43", "0.53"],
        ["S6 Range",     "3.63", "3.50", "1.99", "0.32", "0.12"],
        ],
        bold_cells={(1, 5), (2, 5), (4, 5), (3, 4)})
    add_text(s, CL, CT + 3.05, CW, CB - (CT + 3.05), [
        (0, "**Under glare: B4 wins depth-RMSE** on S2/S3/S6 (fewest ghosts, zero clean-pixel damage); **B3 wins recall & lateral resolution** (S5)."),
        (0, "**OURS** cuts B1’s error 2–5× at **B1-class latency** — near-ceiling accuracy without leaving the chip."),
        (1, "S4 omitted (all = 11.7 m, ambient-limited). Red = per-scene best."),
    ], size=21)

    # ---- 42. Discussion -----------------------------------------------
    render_text(prs, "Discussion: findings, limitations, risks", [
        (0, "**Finding:** echo **selection** (not detection) is the lever — a single in-histogram pass recovers most of the post-processing gain."),
        (0, "**Limitations:** the OURS-vs-ceiling gap remains; top-2 can’t clear the 3-echo veil (B3’s territory); lateral d_min set by angular resolution."),
        (0, "**S6 mIoU = 0.33 is a metric artifact**, not a resolution failure: two near layers (Δ=1 m) + a uniform ~0.8 m pile-up walk straddle the match tolerance. Pile-up walk is **real physics** (bright HR ~0.8 m, matte wall ~2 cm)."),
        (0, "**Risk & mitigation:** many hand-tuned knobs → tuned on probes, **not** on the eval scenes; degradation anchored to the literature."),
    ], size=22)

    # ---- 43. Status & next steps --------------------------------------
    render_text(prs, "Status & next steps", [
        (0, "**Done:** digital twin · 5 algorithms · structured dataset · B4 trained · final benchmark + S5 sweep."),
        (0, "**Next:** full S6 ΔR resolution sweep → **FPGA implementation** of the OURS pipeline."),
        (-1, ""),
        (-1, "**The gap, restated:** no prior work does hardware-level, in-histogram HR-glare correction with background recall — **OURS does, at floor latency.**"),
    ])

    # ---- 44. References -----------------------------------------------
    render_text(prs, "References", [
        (-1, "**[RW1]** Tontini et al. (2024) — SPAD direct-ToF pile-up compensation (timing-level, single-target)."),
        (-1, "**[RW2]** Sun et al. (2022), Sensors — DNN super-resolution for LiDAR (off-sensor post-processing)."),
        (-1, "**[RW3]** Seo et al. (2020), Symp. VLSI — SPAD/TDC sensor hardware (different task)."),
        (-1, "**[RW4]** Man et al. (2021), ICCV — multi-echo LiDAR for downstream point-cloud use."),
        (-1, "**[RW5]** Pan et al. (2025) — point-cloud post-processing (different goal)."),
        (-1, ""),
        (-1, "**[B3 source]** Xie et al. (2025), Applied Sciences — UDF glare suppression + veiling model."),
        (-1, ""),
        (1, "Full titles / DOIs to be finalized in the paper bibliography."),
    ], size=22)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    prs.save(OUT)
    n = len(prs.slides._sldIdLst)
    print(f"saved {OUT}  ({n} slides)")


if __name__ == "__main__":
    build()
