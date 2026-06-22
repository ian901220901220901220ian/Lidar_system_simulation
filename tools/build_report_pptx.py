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
import numpy as np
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

# Project-report (2026-06-22) output + a private folder for the figures this deck
# generates fresh, so it never clobbers the canonical results/figures assets.
OUT_PROJ = os.path.join(ROOT, "results", "report", "20260622_project_report.pptx")
PROJ = os.path.join(ROOT, "results", "report", "proj")
def proj(n): return os.path.join(PROJ, n)


# ----------------------------------------------------- report-only figure makers
def _gen_optics_angle_fig(path):
    """Headline optics-update figure: echo strength of the three reflection channels
    (diffuse / specular / retro) vs incidence angle, straight from the deployed model.
    Left = normalized SHAPE (calibration-independent): specular needle dies by ~10deg,
    retro survives to the ~40deg cutoff, diffuse follows cos. Right = absolute returned
    photons (log): retro dominates the HR return and sustains it off-axis."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from simulator.optics import _cook_torrance_reflectance, _retro_term_curve
    from config import OPTICS_CONFIG

    theta = np.linspace(0.0, 60.0, 241)
    cos = np.cos(np.deg2rad(theta))
    F0, rho_diff = 0.04, 0.35
    full = lambda v: np.full_like(cos, v)
    d08, s08 = _cook_torrance_reflectance(cos, full(F0), full(rho_diff), full(0.08))
    _, s05 = _cook_torrance_reflectance(cos, full(F0), full(rho_diff), full(0.05))
    retro = _retro_term_curve(cos, OPTICS_CONFIG, rho_retro=8.0)

    fig_, (axL, axR) = plt.subplots(1, 2, figsize=(13.5, 5.2))
    # --- left: normalized to each channel's own theta=0 peak (angle behavior) ---
    axL.plot(theta, d08 / d08[0], color="#1f77b4", lw=2.4, label="diffuse (cos theta)")
    axL.plot(theta, s05 / s05[0], color="#d62728", lw=2.0, ls="--", label="specular m=0.05")
    axL.plot(theta, s08 / s08[0], color="#d62728", lw=2.4, label="specular m=0.08")
    axL.plot(theta, retro / retro[0], color="#111111", lw=3.0, label="retro (cos beta, cut 40deg)")
    axL.axvline(10, color="gray", ls=":", lw=1.5)
    axL.annotate("at 10deg:\nspecular ~0, retro ~0.99\n(sign still glares)", xy=(10, 0.985),
                 xytext=(18, 0.80), fontsize=10, color="#333333",
                 arrowprops=dict(arrowstyle="->", color="gray"))
    axL.set(xlabel="incidence angle theta (deg)", ylabel="return strength (normalized to peak)",
            title="Angle behavior of the three channels")
    axL.set_xlim(0, 60); axL.set_ylim(0, 1.05)
    axL.grid(True, ls="--", alpha=0.4); axL.legend(fontsize=9.5, loc="upper right")
    # --- right: absolute returned-photon terms (log) ---
    axR.semilogy(theta, d08 + 1e-12, color="#1f77b4", lw=2.4, label="diffuse")
    axR.semilogy(theta, s08 + 1e-12, color="#d62728", lw=2.4, label="specular m=0.08")
    axR.semilogy(theta, retro + 1e-12, color="#111111", lw=3.0, label="retro")
    axR.axvline(40, color="gray", ls=":", lw=1.5, label="retro cutoff 40deg")
    axR.set(xlabel="incidence angle theta (deg)", ylabel="reflectance term (log, arb. units)",
            title="Absolute return: retro dominates the HR glare")
    axR.set_xlim(0, 60); axR.grid(True, which="both", ls="--", alpha=0.4)
    axR.legend(fontsize=9.5, loc="lower left")
    fig_.suptitle("Echo strength vs incidence angle: specular needle vs wide-cone retro "
                  "(monostatic, HR sign F0=0.04)", fontsize=13, fontweight="bold")
    fig_.tight_layout(rect=[0, 0, 1, 0.96])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig_.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig_)


def _gen_clean_depth_fig(path):
    """Veiling-removal proof: our current forward model's measured depth on S2 has a
    tight same-depth HR halo and NO scattered veil ghost curtain (which the old manual
    3rd layer injected). Computed live from the deployed simulator."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from config import SYSTEM_CONFIG, OPTICS_CONFIG, bin_to_meter
    from simulator.histogram import Simulator
    from simulator import scenes as S

    sim = Simulator(dict(SYSTEM_CONFIG), OPTICS_CONFIG)
    scene = S.s2_single_hr(SYSTEM_CONFIG)
    rng = np.random.RandomState(SYSTEM_CONFIG["random_seed"])
    res = sim.run(scene, rng=rng, with_ground_truth=True)
    depth = bin_to_meter(np.argmax(res.histogram, axis=-1))

    fig_, ax = plt.subplots(figsize=(6.6, 5.6))
    im = ax.imshow(depth, cmap="turbo", vmin=3, vmax=30)
    ax.set_title("Our measured depth (S2, current model):\n"
                 "tight HR halo, NO veiling ghost curtain", fontsize=12)
    ax.axis("off")
    fig_.colorbar(im, ax=ax, fraction=0.046, pad=0.04, label="depth (m)")
    fig_.tight_layout()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig_.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig_)


def _gen_why_change_fig(path):
    """Big-picture motivation diagram (no jargon): a TILTED sign.
    Left = old 'sign is a mirror' model → reflection misses the sensor → no glare.
    Right = reality 'sign is a retro-reflector' → light returns to source → still glares."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    fig_, axes = plt.subplots(1, 2, figsize=(13.5, 5.4))
    titles = ["OLD model: sign acts like a MIRROR",
              "REALITY: sign is a RETRO-REFLECTOR"]
    for k, ax in enumerate(axes):
        ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")
        ax.set_title(titles[k], fontsize=15, fontweight="bold")
        # LiDAR (emitter+sensor together) on the left
        ax.add_patch(Rectangle((0.3, 4.2), 1.3, 1.5, color="#333333"))
        ax.text(0.95, 4.0, "LiDAR", ha="center", va="top", fontsize=12)
        # tilted sign on the right (a thick rotated bar)
        scx, scy, ang, L = 7.8, 5.0, 28.0, 2.2
        dx = L * np.sin(np.deg2rad(ang)); dy = L * np.cos(np.deg2rad(ang))
        ax.plot([scx - dx, scx + dx], [scy - dy, scy + dy],
                color="#1f77b4", lw=10, solid_capstyle="round")
        ax.text(scx + 0.7, scy + 1.6, "tilted\nsign", fontsize=12)
        # outgoing laser ray (LiDAR -> sign)
        ax.annotate("", xy=(scx - 0.4, scy), xytext=(1.8, 5.2),
                    arrowprops=dict(arrowstyle="-|>", color="red", lw=2.6))
        ax.text(3.8, 5.5, "laser", color="red", fontsize=12)
        if k == 0:
            ax.annotate("", xy=(9.3, 8.7), xytext=(scx - 0.3, scy),
                        arrowprops=dict(arrowstyle="-|>", color="#888888", lw=2.6))
            ax.text(8.7, 9.0, "bounces AWAY\n(misses sensor)", color="#666666",
                    fontsize=12, ha="center")
            ax.text(5.0, 1.3, "tilted  →  goes dark  →  NO glare", fontsize=15,
                    color="#a01010", ha="center",
                    bbox=dict(boxstyle="round,pad=0.4", fc="#fde8e8", ec="#a01010"))
        else:
            ax.annotate("", xy=(1.9, 4.5), xytext=(scx - 0.3, scy - 0.4),
                        arrowprops=dict(arrowstyle="-|>", color="#0a8a0a", lw=2.6))
            ax.text(4.6, 3.7, "returns to the\nsource", color="#0a8a0a",
                    fontsize=12, ha="center")
            ax.text(5.0, 1.3, "tilted  →  still bright  →  STILL glares", fontsize=15,
                    color="#0a7a0a", ha="center",
                    bbox=dict(boxstyle="round,pad=0.4", fc="#e6f7e6", ec="#0a7a0a"))
    fig_.suptitle("Our topic is GLARE — but the old model lets a sign glare only when it faces the laser",
                  fontsize=14.5, fontweight="bold")
    fig_.tight_layout(rect=[0, 0, 1, 0.93])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig_.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig_)


def _gen_reflection_types_fig(path):
    """Jargon-explainer diagram: the three ways light comes back, with everyday analogies.
    Diffuse (matte wall) / Specular (mirror) / Retro (road sign). Marks which returns to a
    coaxial LiDAR sitting at the source."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_, axes = plt.subplots(1, 3, figsize=(15.5, 5.2))
    src = (1.2, 8.3)                                   # LiDAR (emitter+sensor) corner
    hit = (5.0, 2.2)
    info = [
        ("DIFFUSE", "matte wall", "#1f77b4",
         "scatters everywhere\n(a little comes back)"),
        ("SPECULAR", "mirror", "#d62728",
         "one bounce — when tilted\nit MISSES the sensor"),
        ("RETRO", "road sign / cat's-eye", "#111111",
         "sent straight BACK\nto the source"),
    ]
    for ax, (name, analogy, col, desc) in zip(axes, info):
        ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")
        ax.set_title(f"{name}\n({analogy})", fontsize=15, fontweight="bold")
        # surface + normal
        ax.plot([1.5, 8.5], [2.2, 2.2], color="#555555", lw=4)
        ax.plot([hit[0], hit[0]], [2.2, 6.0], color="#999999", lw=1.3, ls="--")
        ax.text(hit[0] + 0.15, 5.8, "normal", color="#999999", fontsize=9)
        # LiDAR marker + incoming ray
        ax.scatter(*src, s=160, color="#333333", zorder=5)
        ax.text(src[0] - 0.1, src[1] + 0.4, "LiDAR", fontsize=11, ha="left")
        ax.annotate("", xy=hit, xytext=src,
                    arrowprops=dict(arrowstyle="-|>", color="red", lw=2.3))
        if name == "DIFFUSE":
            for tx, ty in [(1.2, 8.3), (3.0, 9.2), (5.0, 9.5), (7.0, 9.2), (8.8, 8.3)]:
                c = "#0a8a0a" if (tx, ty) == src else col
                ax.annotate("", xy=(tx, ty), xytext=hit,
                            arrowprops=dict(arrowstyle="-|>", color=c, lw=1.8))
            ret = "a little returns ✓"
        elif name == "SPECULAR":
            ax.annotate("", xy=(8.8, 8.3), xytext=hit,
                        arrowprops=dict(arrowstyle="-|>", color=col, lw=2.6))
            ret = "returns only if head-on ✗"
        else:
            ax.annotate("", xy=(src[0] + 0.35, src[1] - 0.3), xytext=hit,
                        arrowprops=dict(arrowstyle="-|>", color="#0a8a0a", lw=2.8))
            ret = "always returns ✓✓"
        ax.text(5.0, 0.6, desc, fontsize=11.5, ha="center", color=col)
        ax.text(5.0, 7.0, f"to LiDAR: {ret}", fontsize=11.5, ha="center",
                color="#0a6a0a" if "✓" in ret else "#a01010",
                bbox=dict(boxstyle="round,pad=0.3", fc="#f4f4f4", ec="#cccccc"))
    fig_.suptitle("Three ways light comes back — a coaxial LiDAR sits at the source, so RETRO floods it",
                  fontsize=14.5, fontweight="bold")
    fig_.tight_layout(rect=[0, 0, 1, 0.93])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig_.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig_)


def _gen_model_formulas_fig(path):
    """The three-channel reflection model rendered as typeset math (mathtext), in the
    full canonical form (D, G1, a, G_geo all expanded). Two columns: shared + diffuse +
    retro on the left, the longer specular block on the right; total return on top."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig_ = plt.figure(figsize=(15.0, 7.2)); fig_.patch.set_facecolor("white")
    GR, BL, RD, BK = "#555555", "#1f77b4", "#d62728", "#111111"

    def hdr(x, y, t, c): fig_.text(x, y, t, fontsize=14, fontweight="bold", color=c)
    def eqn(x, y, t, fs=19): fig_.text(x, y, t, fontsize=fs, color="#111111")

    # ---- total (top, centered) ----
    fig_.text(0.5, 0.955,
              r"$N_{\mathrm{received}} = N_{\mathrm{diff}} + N_{\mathrm{spec}} + N_{\mathrm{retro}}$",
              fontsize=22, ha="center", fontweight="bold")

    xL = 0.045
    # ---- shared quantities ----
    hdr(xL, 0.87, "Shared quantities", GR)
    eqn(xL, 0.805,
        r"$G_{\mathrm{geo}} = P_0\, w_{\mathrm{beam}}\,(R_{\mathrm{ref}}/R)^2\, k_{\mathrm{opt}}$"
        r"$\;\;(\propto 1/R^2)$", 18)
    eqn(xL, 0.745,
        r"$F = F_0 = \rho_{\mathrm{spec}};\;\;\cos\theta = \mathrm{clip}(|\hat{n}\cdot(-\hat{d})|,0,1)$", 16)
    # ---- diffuse ----
    fig_.patches.append(plt.Rectangle((xL - 0.012, 0.625), 0.008, 0.085,
                        transform=fig_.transFigure, color=BL, clip_on=False))
    hdr(xL, 0.66, "Diffuse  —  matte wall", BL)
    eqn(xL, 0.595,
        r"$N_{\mathrm{diff}} = (1-F)\,\frac{\rho_{\mathrm{diff}}}{\pi}\,\cos\theta\;\cdot\;G_{\mathrm{geo}}$")
    # ---- retro ----
    fig_.patches.append(plt.Rectangle((xL - 0.012, 0.375), 0.008, 0.10,
                        transform=fig_.transFigure, color=BK, clip_on=False))
    hdr(xL, 0.445, "Retro  —  road sign  (NEW channel)", BK)
    eqn(xL, 0.385,
        r"$f_{\mathrm{obs}}(\alpha)=e^{-(\alpha/\alpha_0)^2},\;\;"
        r"f_{\mathrm{ent}}(\beta)=\cos\beta\;\;(\beta\leq\beta_{\max})$", 16)
    eqn(xL, 0.315,
        r"$N_{\mathrm{retro}} = \rho_{\mathrm{retro}}\, f_{\mathrm{obs}}(\alpha)\, f_{\mathrm{ent}}(\beta)\;\cdot\;G_{\mathrm{geo}}$")

    xR = 0.55
    # ---- specular (longer block on the right) ----
    fig_.patches.append(plt.Rectangle((xR - 0.012, 0.83), 0.008, 0.085,
                        transform=fig_.transFigure, color=RD, clip_on=False))
    hdr(xR, 0.87, "Specular  —  mirror (Cook-Torrance)", RD)
    eqn(xR, 0.80, r"$D = \frac{e^{-\tan^{2}\theta/m^{2}}}{\pi\, m^{2}\cos^{4}\theta}$")
    eqn(xR, 0.715, r"$a = 1/(m\,\tan\theta)$", 17)
    eqn(xR, 0.625,
        r"$G_1 = \frac{3.535a+2.181a^{2}}{1+2.276a+2.577a^{2}}\;\;(a<1.6,\ \mathrm{else}\ 1)$", 16)
    eqn(xR, 0.545, r"$G = G_1^{2}$  (Smith masking, monostatic)", 16)
    eqn(xR, 0.455,
        r"$N_{\mathrm{spec}} = \frac{D\,F\,G}{4\cos\theta}\;\cdot\;G_{\mathrm{geo}}\;\cdot\;s_{\mathrm{spec}}$")

    # ---- symbol key (footer, plain text so underscores show literally) ----
    fig_.text(xL, 0.115,
              "P0 = peak_photons,   w_beam = beam weight,   k_opt = optics_constant,   "
              "s_spec = specular_scale", fontsize=12.5, color="#444444")
    fig_.text(xL, 0.055,
              "alpha0 ~ 0.3deg,   beta_max ~ 40deg,   alpha ~ baseline/R,   beta = theta   "
              "(m = Beckmann roughness)", fontsize=12.5, color="#444444")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig_.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig_)


def prepare_project_figures():
    """Generate the report-only figures into results/report/proj/."""
    os.makedirs(PROJ, exist_ok=True)
    _gen_why_change_fig(proj("optics_why_change.png"))
    _gen_reflection_types_fig(proj("reflection_types.png"))
    _gen_model_formulas_fig(proj("model_formulas.png"))
    _gen_optics_angle_fig(proj("optics_angle_three_channels.png"))
    _gen_clean_depth_fig(proj("veiling_removed_clean_depth.png"))
    print(f"  prepared project figures -> {PROJ}")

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


def set_notes(slide, text):
    """Put the detailed narration in the slide's speaker notes (講稿), keeping the
    visible slide sparse. `text` may contain newlines for separate paragraphs."""
    tf = slide.notes_slide.notes_text_frame
    tf.text = text
    return slide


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


# ============================================ 2026-06-22 project report (19 pages)
def build_project():
    """The advisor project report (2026-06-22), ~23 pages.

    Outline: title / outline / advisor-TODO / quick review (x3) / optics-module update
    (x8: why · three ways · formulas · angle proof · what changed · material reality ·
    validation · evidence) / veiling removal (x2) / dataset / results (x3) / conclusion /
    future work / references. Figure-led, sparse on-slide text; the DETAIL lives in
    CHINESE speaker notes (講稿). Tables >=16-18 pt. Follows advisor TODO #2
    (hardware-FRIENDLY) and #7 (one visual anchor per page), with the current numbers.
    """
    prepare_project_figures()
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
        _runs(tf.paragraphs[0],
              "Project Report — Optics-Module Update · Veiling Removal · Full Benchmark",
              21, GREY)
        _runs(tf.add_paragraph(), "Advisor Meeting · 2026-06-22", 18, GREY)

    # ---- 2. Outline ----------------------------------------------------
    s = render_text(prs, "Outline", [
        (0, "**Advisor TODO** — the 8 points & where each stands"),
        (0, "**Quick review** — gap · digital twin · the five algorithms"),
        (0, "**Optics-module update** ⭐ — a dedicated retro-reflection channel (today's focus)"),
        (0, "**Veiling removal** — why UDF (Xie 2025) shows it and our twin does not"),
        (0, "**Dataset** — 12 structured scene types"),
        (0, "**Results** — S1–S6 benchmark + 120-scene evaluation + 5-axis radar"),
        (0, "**Conclusion & future work** — FPGA + realistic deployment scenes"),
    ])
    set_notes(s, "本次報告流程:先回顧教授上次給的 8 點建議與完成度,再用三頁快速複習(缺口、"
        "數位孿生、五個演算法)。今天的重點是「光學模組更新」——把反光標誌的強回波改成獨立的回反射"
        "(retro)通道。接著說明移除 veiling、資料集、完整跑分結果,最後結論與未來工作。")

    # ---- 3. Advisor TODO status ---------------------------------------
    s = slide_title_only(prs); set_title(s, "Advisor feedback: 8 points & status")
    add_table(s, CL, CT, CW, 4.5,
        ["#", "Advisor point", "Status"],
        [
        ["1",  "Clarify / remove veiling", "DONE — removed (non-physical)"],
        ["1b", "Re-calibrate optics (1/π debt)", "DONE — const 0.047"],
        ["2",  "hardware-reducible → hardware-friendly", "DONE — this deck"],
        ["3",  "BRDF: roughness m sweep", "DONE — roughness figure"],
        ["4",  "S5 resolution with roll (not tilt)", "PARTIAL — 4-angle S5 done"],
        ["5",  "Multi-metric radar chart", "DONE — 5-axis radar"],
        ["6",  "Realistic deployment scene", "PENDING — needs HW spec"],
        ["7",  "More figures, less text", "DONE — this deck"],
        ["8",  "Drop S6 depth-res sweep", "DONE — cancelled"],
        ],
        header_size=18, body_size=16)
    add_text(s, CL, CT + 4.65, CW, CB - (CT + 4.65), [
        (0, "**6 of 8 fully done**; #4 partial; #6 awaits the target FPGA / LiDAR spec. Plus: dataset regenerated, B4 retrained, B3 optimized."),
    ], size=20)
    set_notes(s, "教授上次給了 8 點建議。8 點中 6 點完全做完:移除 veiling、光學重新校正、術語改成 "
        "hardware-friendly、BRDF 粗糙度圖、雷達總圖、報告改成多圖少字、取消 S6 深度解析度 sweep"
        "(因為深度解析度由 TDC 硬體決定,與演算法無關)。#4(用 roll 而非 tilt 量斜向解析度)做了一半"
        "——S5 已用 4 個旋轉角度評分,完整角度 sweep 待補。#6(擬真硬體場景)要等你給目標 FPGA/LiDAR 規格。"
        "另外額外完成:資料集重生、B4 重訓、B3 優化。")

    # ---- 4. Quick review: the gap -------------------------------------
    s = render_fig_side(prs, "Quick review — the gap & where OURS sits",
        st1("stage1_positioning_axes.png"),
        [
        (0, "**Problem:** HR targets (signs, cones) saturate the SPAD histogram → ghost halo + a **buried background**."),
        (0, "**GAP:** no **hardware-level, in-histogram** HR-glare correction with **background recall**."),
        (1, "Pre-proc (B1/B2/OURS): streaming µs. Post-proc (B3/B4): off-sensor ms."),
        (0, "OURS sits in the empty quadrant — **ceiling-class accuracy at floor-class latency**."),
        ], fig_frac=0.46)
    set_notes(s, "高反射物體(標誌、錐筒)會把 SPAD 直方圖打到飽和,產生鬼影光暈、把後方背景埋掉。"
        "現有方法分兩端:前處理(B1/B2/OURS)是串流式、微秒級;後處理(B3/B4)在晶片外、毫秒級。"
        "缺口在於:沒有人在「硬體層級、直方圖內」即時校正炫光並把背景撈回。OURS 正好落在這個空白象限"
        "——用接近地板的延遲達到接近天花板的精度,還能撈回背景。橫軸是延遲(log,越左越快),縱軸是炫光"
        "下的精度,泡泡大小是 background recall。")

    # ---- 5. Quick review: digital twin --------------------------------
    s = render_fig_top(prs, "Quick review — the digital-twin forward model",
        st1("stage1_forward_chain.png"),
        [
        (0, "**Scene → Geometry → Optics → SPAD physics → Histogram → GT** — every stage analytical, seeded, reproducible."),
        (0, "Real specular/retro BRDF + SPAD physics (pile-up, dead-time, Geiger) → corruption is **non-invertible**, so the benchmark is **earned, not baked in**."),
        (0, "All 5 algorithms see the **same degraded histogram** → no private advantage."),
        ], fig_h_max=2.3)
    set_notes(s, "為什麼要做數位孿生?因為我們的題目是炫光校正,污染必須是「真實的」而非假設的。"
        "如果只是在 GT 深度上加 Poisson 雜訊再去學去噪,那種退化是可逆的,DL 一學就 100%,證明不了東西。"
        "我們的孿生是 Scene→幾何→光學(specular+retro BRDF)→SPAD 物理(pile-up、dead-time、Geiger)"
        "→直方圖→GT,每一階都解析、可重現。產生的污染是不可逆且有結構的,所以五個演算法的比較才有意義。"
        "五個演算法都吃同一份退化直方圖,沒有人有私房優勢。")

    # ---- 6. Quick review: five algorithms -----------------------------
    s = slide_title_only(prs); set_title(s, "Quick review — the five algorithms")
    add_table(s, CL, CT, CW, 3.3,
        ["", "Type", "One line"],
        [
        ["B1 Strongest", "pre",  "do-nothing floor → full ghost field"],
        ["B2 OS-CFAR",   "pre",  "adaptive detection, single-target → recall 0"],
        ["OURS",         "pre",  "in-histogram top-2 recall (protagonist)"],
        ["B3 UDF",       "post", "MSAC plane + occlusion → accuracy ceiling"],
        ["B4 U-Net",     "post", "residual mini U-Net → cleanest segmentation"],
        ],
        header_size=18, body_size=18)
    add_text(s, CL, CT + 3.45, CW, CB - (CT + 3.45), [
        (0, "**Two floors** (B1/B2) bracket the naive end; **two ceilings** (B3/B4) bracket the post-processing end."),
        (0, "**OURS** is the in-histogram method that aims for ceiling accuracy at floor latency — **hardware-friendly** (add / compare / shift only, no division, no sorting)."),
    ], size=21)
    set_notes(s, "五個演算法各自堵住一條退路。B1 最強回波=什麼都不做的地板;B2 OS-CFAR=只有自適應偵測"
        "仍不夠(single-target 框架只鎖最強峰,把背景丟掉,recall=0);這兩個是「地板」。B3 UDF=幾何後處理"
        "天花板(多重回波點雲→MSAC 背景平面→遮擋判據);B4 mini U-Net=學習式後處理天花板(殘差修正);"
        "這兩個是「天花板」。OURS 是直方圖內的方法,目標是用地板級延遲拿到天花板級精度,而且 hardware-friendly"
        "——只用加法、比較、位移,不用除法、不用排序。")

    # ==================================================================
    # OPTICS-MODULE UPDATE (the focus, 5 pages) — figure-led, sparse text,
    # detail in speaker notes (講稿). Story arc: WHY -> the 3 options ->
    # the proof -> what we changed -> the field agrees + we tested it.
    # ==================================================================
    # ---- 7. WHY change the model (one big idea, one diagram) ----------
    s = render_fig_top(prs, "Optics update — why change the model?",
        proj("optics_why_change.png"),
        [
        (0, "Our whole topic is **glare**. The old model lets a sign glare **only when it faces the laser**."),
        (0, "Real reflective signs **glare even when tilted** → the old model **under-counts glare**."),
        ], fig_h_max=4.0, size=22)
    set_notes(s, "一句話:這次光學更新,是為了讓炫光發生在「真實的角度範圍」,而不是只有正對時。\n\n"
        "舊模型用「低粗糙度的鏡面」當反光標誌的替身,有三個物理破綻:\n"
        "(1)角度行為錯:鏡面只有在標誌正對雷射時才把光反射回來;標誌一斜約 10 度,反射就偏離感測器,"
        "標誌就「不炫光」了。但真實反光標誌斜到 ±30~40 度仍把光送回來。\n"
        "(2)強度來源錯:為了讓鏡面夠亮,舊參數要把法線反射率 F0 設到 0.55~0.70,反推折射率約 11,是金屬等級,"
        "塑膠/玻璃標誌不可能。真實標誌是介電質(F0≈0.04),它的亮來自幾何回反射(角隅稜鏡/玻璃微珠),不是高 Fresnel。\n"
        "(3)因果錯置:這是一個「研究炫光」的題目,如果炫光只在正對時發生,演算法只在極少數像素被測試,結論站不住。\n\n"
        "解法(後幾頁):新增一個獨立的回反射通道,並順手修正三個教科書級的 BRDF 一致性問題。")

    # ---- 8. The three ways light returns (explain the jargon) ---------
    s = render_fig_top(prs, "Optics update — three ways light comes back",
        proj("reflection_types.png"),
        [
        (0, "**Diffuse** = matte wall (scatters). **Specular** = mirror (misses sensor when tilted). **Retro** = road sign (returns to source)."),
        (0, "A **coaxial** LiDAR (emitter and sensor together) sits exactly where retro sends light back → it gets flooded."),
        ], fig_h_max=4.0, size=22)
    set_notes(s, "這頁只是把三個名詞講清楚,後面那張圖才看得懂。\n\n"
        "- Diffuse(漫反射,Lambertian):霧面粗糙表面把光散到四面八方,只有一小部分回來,隨 cosθ 緩降。\n"
        "- Specular(鏡面):光滑表面像鏡子,反射光以法線為軸鏡射入射光;對坐在源頭的收發器來說,只有表面"
        "正對你(θ≈0)才收得到。\n"
        "- Retro(回反射):角隅稜鏡/玻璃微珠把光沿原路「反平行」送回光源,而且對很大的入射角都成立。\n\n"
        "兩個 ASTM 角度:β=入射角(標誌歪多少);α=觀測角(接收器離發射器多遠)。retro 能容忍大 β,但對 α 很敏感。"
        "同軸系統 α≈0,正好坐在 retro 回波窄峰的正中心,這就是為什麼同軸 LiDAR 會被反光標誌閃爆。")

    # ---- 9. The three-channel model (full formulas as a typeset image) -
    s = render_figure_full(prs, "Optics update — the three-channel model",
        proj("model_formulas.png"),
        takeaway="All three channels multiply the SAME G_geo (∝ 1/R²); only the retro term is new.")
    set_notes(s, "三通道反射模型,公式用圖片排版。總回波 N_received = N_diff + N_spec + N_retro,三者共用同一個"
        "幾何/距離項 G_geo,這就是 1/R² 衰減的所在。\n\n"
        "【共用量】θ=入射角(monostatic 下 = 入射角 β),cosθ = clip(|n·(−ray_dir)|,0,1);α=觀測角 ≈ baseline/R"
        "(同軸下很小、近似固定);m = Beckmann RMS 斜率粗糙度;F0 = ρ_spec = Fresnel 法線反射率(介電質 ≈0.04),"
        "monostatic 下半向量 h=v → θ_d=0 → F=F0 為常數。\n"
        "G_geo = peak_photons · beam_weight · (R_ref/R)² · optics_constant(圖中縮寫:P0=peak_photons、"
        "w_beam=beam weight、k_opt=optics_constant、R_ref=參考距離)。\n\n"
        "【模組1 Diffuse】f_diff = (1−F)·(ρ_diff/π)·cosθ,標準 Lambertian;N_diff = f_diff · G_geo。\n\n"
        "【模組2 Specular(Cook-Torrance)】D 是 Beckmann 分布;a = 1/(m·tanθ);G1 是 Walter 2007 的 Beckmann 配套 "
        "Smith 有理近似(a<1.6 用該式,否則=1),G = G1²(monostatic l=v);BRDF_spec = D·F·G/(4cos²θ),"
        "乘投影 cosθ 得 f_spec = D·F·G/(4cosθ);N_spec = f_spec · G_geo · specular_scale(s_spec 是只降鏡面能量的旋鈕)。\n\n"
        "【模組3 Retro(新增)】f_obs(α)=exp(−(α/α0)²) 是觀測角窄峰,α0≈0.3°,同軸 → ≈1;f_ent(β)=cosβ,"
        "β=θ,撐到 β_max≈40° 才截止(否則=0)——這就是「斜了還會炫光」的數學來源;ρ_retro 是回反射增益"
        "(把 ASTM R_A 與窄錐集中增益一起吸收)。N_retro = ρ_retro·f_obs·f_ent · G_geo。\n\n"
        "重點:retro 看似不隨距離衰減,是靠 ρ_retro 內的窄錐集中增益,不是省掉 1/R²;三通道都乘同一個 G_geo。")

    # ---- 10. The proof: echo strength vs angle (headline figure) -----
    s = render_fig_top(prs, "Optics update — the proof: echo strength vs angle",
        proj("optics_angle_three_channels.png"),
        [
        (0, "Measured from our model: **specular (red) dies by ~10deg**; **retro (black) holds to ~40deg**; diffuse ~cos."),
        (0, "**At 10deg the old mirror is already dark, but a real sign still glares** — that gap is the whole point."),
        ], fig_h_max=3.9, size=21)
    set_notes(s, "這頁就是把前面那張卡通變成量化、而且是直接從部署中的光學程式算出來的。\n\n"
        "左圖把每個通道對自己 θ=0 的峰值正規化,所以看的是「形狀」(角度行為),跟校正常數無關。"
        "鏡面針(m=0.05、0.08)在 10 度以下就崩掉;retro 一路維持接近 1.0 到 40 度才截止;diffuse 是平緩的餘弦。\n"
        "右圖是絕對回波(log 軸):retro 主宰反光標誌的亮度,而且斜了還撐著;鏡面則掉了好幾個數量級。\n\n"
        "頭號斷言(也是單元測試):θ=10 度、粗糙度 m≤0.10 時,鏡面≈0 但 retro≈0.985。因為它是形狀不是大小,"
        "所以不可能靠調參數作弊調出來。")

    # ---- 11. What we changed (before -> after, big-font table) -------
    s = slide_title_only(prs); set_title(s, "Optics update — what we changed")
    add_text(s, CL, CT, CW, 0.9, [
        (0, "**Add a retro channel** (the real glare source) + fix **3 textbook BRDF consistencies**."),
    ], size=22)
    add_table(s, CL, CT + 1.0, CW, 3.3,
        ["Item", "Before", "After"],
        [
        ["Retro sign", "low-roughness mirror, F0=0.6", "dedicated retro channel, F0≈0.04"],
        ["Fresnel",    "angle-dependent (Schlick)",    "constant F0 (coaxial)"],
        ["Smith G",    "GGX form (mismatched)",        "Beckmann-matched (Walter'07)"],
        ["Diffuse",    "missing the 1/π factor",       "proper Lambertian ρ/π"],
        ],
        header_size=18, body_size=18)
    add_text(s, CL, CT + 4.45, CW, CB - (CT + 4.45), [
        (0, "Only the **retro channel** changes a result (whether a tilted sign glares); the other three are correctness tidy-ups."),
    ], size=20)
    set_notes(s, "實際改了哪些、以及為什麼每一項都是對的。\n\n"
        "Retro 通道(唯一會改變結果的):N_retro = ρ_retro·f_obs(α)·f_ent(β),與其他通道共用同一個 1/R² 幾何項。"
        "f_obs 是觀測角窄峰(同軸時≈1);f_ent=cosβ 撐到約 40 度截止,是寬入射角支撐。ρ_retro 是校正增益,"
        "把 ASTM 的回反射係數與窄錐集中增益一起吸收。依據:ASTM E808/E810/D4956、Cheong & Ha 2024。\n\n"
        "三個一致性修正(在炫光峰值幾乎沒影響,只在掠角才有差):\n"
        "- Fresnel:同軸收發時半向量等於視線向量,Schlick 的角度項消失 → F = F0 常數。\n"
        "- Smith G:舊的 k=(m+1)²/8 是 GGX/直接光照版,配 Beckmann D 應該用 Beckmann 配套的 Smith 近似(Walter 2007)。\n"
        "- Diffuse:物理正規化的 Lambertian 要帶 1/π,之前漏了;補上後背景牆變暗 π 倍,所以重新校正了 "
        "optics_constant(0.047)與 ambient(4200,牆對比 SNR≈4)。")

    # ---- 12. Material reality: what does roughness m feel like? ------
    s = slide_title_only(prs); set_title(s, "Optics update — what does roughness m feel like?")
    add_text(s, CL, CT, CW, 0.6, [
        (0, "Roughness **m** maps to everyday materials — our scene materials are tagged in the last column."),
    ], size=18)
    add_table(s, CL, CT + 0.65, CW, 4.7,
        ["m", "Everyday materials", "Highlight look (lobe width)", "Our material"],
        [
        ["0.01–0.02", "鏡子、拋光金屬、靜水", "清晰倒影,亮點 ~1°", "—"],
        ["0.03–0.05", "鋼琴烤漆、手機螢幕", "清晰倒影,亮點銳 ~2°", "RETRO (0.05)"],
        ["0.05–0.10", "亮面塑膠、上釉陶瓷", "模糊倒影,亮點小 ~3–5°", "HR_SIGN(0.08)、HR_CONE(0.10)"],
        ["0.10–0.20", "拉絲不鏽鋼、亮面磁磚", "亮點變大變柔 ~5–10°", "—"],
        ["0.20–0.30", "緞面漆、銅器、皮革", "柔和高光 ~10–14°", "POLE (0.30)"],
        ["0.30–0.40", "噴砂金屬、霧面塑膠", "高光很散 ~14–19°", "MEDIUM (0.40)"],
        ["0.40–0.50", "霧面牆漆、紙板、瀝青", "幾乎無高光 ~19–24°", "WALL(0.50)、PERSON(0.50)"],
        ["0.50–0.60", "粗混凝土、石膏牆、布料", "純漫射 ~24–28°", "—"],
        [">0.6",      "粗糙石材、毛面織物、雪", "完全 Lambertian", "—"],
        ],
        header_size=16, body_size=14,
        bold_cells={(1, 3), (2, 3), (4, 3), (5, 3), (6, 3)})
    set_notes(s, "這頁讓 m 有真實感:m 就是表面的「粗糙度/光澤度」。\n\n"
        "我們的場景材質座落在哪:反光標誌類 HR_SIGN(m=0.08)、HR_CONE(0.10)、RETRO(0.05)落在「亮面塑膠/"
        "上釉陶瓷」這一帶——很光滑、會有強而窄的鏡面亮點,加上 retro 增益就是炫光源。柱子 POLE(0.30)像皮革/"
        "緞面漆;一般物體 MEDIUM(0.40)像霧面塑膠;背景牆 WALL 與人 PERSON(0.50)像霧面牆漆/石膏牆,幾乎純漫射、"
        "不會炫光。\n"
        "重點:m 越小→鏡面亮點越窄越強→越會 blooming;m 越大→越漫射→不炫光。這跟下一頁的粗糙度驗證圖一致。")

    # ---- 13. Validation: roughness response + tests -----------------
    s = render_fig_side(prs, "Optics update — validation (material response + tests)",
        fig("optics_brdf_roughness.png"),
        [
        (0, "**Material check (figure):** sweep roughness mirror→chalk → smooth = strong narrow spike, rough = no glare. Physically correct."),
        (0, "**Built-in test:** specular≈0 but **retro≈0.985 at 10°** — asserted in unit tests."),
        (0, "**60 unit tests pass** after the 1/π re-calibration (const 0.047, ambient 4200, wall SNR≈4)."),
        ], fig_frac=0.46, size=20)
    set_notes(s, "兩道驗證。\n\n"
        "材質驗證(圖):掃描粗糙度從鏡面到粉筆,模型的反應在物理上正確——低 m 是又高又窄的鏡面尖峰(強 blooming),"
        "高 m 變漫射(不炫光)。這證明光學模型對材質參數有正確反應。\n\n"
        "內建測試:validate_optics() 用斷言檢查角度行為,頭號斷言(10 度時 retro 還活著、鏡面已死)是硬斷言。"
        "做完 1/π 重新校正後,全部 60 個單元測試通過。")

    # ---- 14. Evidence: glare = retro-reflectance (sources) ----------
    s = render_text(prs, "Optics update — evidence: glare = retro-reflectance", [
        (0, "**Not our guess — this is the LiDAR field's consensus.** Sources that pin glare/blooming on retro-reflectance:"),
        (-1, "**Cheong & Ha (2024)**, IEEE ICCE-Asia — SPAD flash-LiDAR **blooming = reflective-sign crosstalk** (synthetic data + DL segmentation)."),
        (-1, "**Phys.-Based Automotive LiDAR sim** (arXiv:2512.05932) — models single-reflection and **retro-reflection as separate channels**."),
        (-1, "**Uttarkabat et al. (2024)**, IEEE IV — *BloomNet*: perception of the **blooming effect** from retro targets."),
        (-1, "**Xie et al. (2025)**, Applied Sciences 15(7):3904 — our B3/UDF source; retro signs → veiling + range-anomaly + blooming."),
        (-1, "**Retro-reflection standards** — ASTM E808 / E810 / D4956, CIE 54.2 (define α, β, coefficient R_A, sheeting Types I–XI)."),
        (-1, "**Industry / patents** — retro saturation → blooming/crosstalk; a 1D-scan retro glare artefact (US 11,536,804; US 11,592,537; CN 114729997A)."),
    ], size=18)
    set_notes(s, "這頁是「佐證」,用來擋住『你在唬爛』的質疑——把強回波改成 retro 通道不是我們臆測,是 LiDAR "
        "學界與產業的共識。\n\n"
        "感測器物理面:Cheong & Ha 2024 直接把 SPAD flash-LiDAR 的 blooming 建模成反光標誌串擾。\n"
        "模擬端:arXiv 2512.05932 把單次反射與回反射列為各自獨立的通道,跟我們的做法一樣。\n"
        "點雲後處理端:BloomNet(2024)、Xie 2025(就是我們 B3 的來源)都在反光標誌點雲上處理 blooming 等畸變。\n"
        "標準與產業:ASTM E808/E810/D4956、CIE 54.2 定義了回反射的觀測角 α、入射角 β、回反射係數;產業專利也記載 "
        "retro 飽和→blooming,甚至有 1D 掃描的 retro glare artefact。完整清單在最後一頁參考文獻。")

    # ==================================================================
    # VEILING REMOVAL (2 pages)
    # ==================================================================
    # ---- 15. Why UDF has veiling and we don't ------------------------
    s = render_text(prs, "Veiling removal — why UDF shows it and our twin does not", [
        (0, "**Veiling** = a faint ghost curtain around bright signs, reported by **Xie et al. (2025)** on **real measured** point clouds."),
        (0, "**Why they have it:** a **real-sensor artifact** (lens/receiver stray-light scattering) — observed, not derived."),
        (0, "**Why we don't:** our twin derives returns from first principles. **Pile-up & blooming follow; veiling does not** → injecting it would contradict the digital-twin principle."),
        ], size=22)
    set_notes(s, "Veiling 是 Xie 2025(UDF 那篇)在真實量測點雲上看到的——反光標誌周圍一層淡淡、距離異常的鬼影簾。\n\n"
        "為什麼他們有:那是真實感測器的產物,鏡頭/接收端的雜散光散射與該系統特定的串擾,是「事後在點雲裡觀察到」的,"
        "不是從第一性原理推導出來的。\n"
        "為什麼我們沒有:我們的孿生是從觸發機率+光學第一性原理推導。pile-up 和 blooming 可以這樣導出來,但 veiling 不行"
        "——它只能當成手動的第三層硬塞進去。我們自己的前向模型從來沒長出 veiling,硬塞就違反了數位孿生的原則"
        "(不要把假設烤進模擬器)。所以我們把它移除。")

    # ---- 16. What we removed + proof ---------------------------------
    s = render_fig_side(prs, "Veiling removal — what changed & the proof",
        proj("veiling_removed_clean_depth.png"),
        [
        (0, "**Removed** the manual veiling layer (GT field, config keys, render injection) — keeping only the **derivable** pile-up + blooming."),
        (0, "**Proof (right):** our measured depth on S2 has a **tight HR halo and no scattered veil curtain** — as the physics predicts."),
        (0, "**Impact:** B3 (UDF) previously profited from recovering veil ghosts; removing it makes the comparison **cleaner and fairer** — slightly favoring OURS."),
        ], fig_frac=0.44, size=20)
    set_notes(s, "我們移除了手動的 veiling 層:相關的 GT 欄位、config 參數、渲染注入全部拿掉,只保留可導出的 pile-up + "
        "blooming。\n\n"
        "右圖是證據:目前模型在 S2 的實測深度,HR 方塊周圍是緊湊的同深度光暈,沒有散開的 veil 鬼影簾——正是物理預測的樣子。\n"
        "對故事的影響:B3(UDF)原本靠撈回 veil 鬼影佔便宜;移除後比較更乾淨公平,而且對 OURS 略為有利,因為 OURS 的"
        "主場(pile-up + blooming)還在。")

    # ==================================================================
    # DATASET (1 page)
    # ==================================================================
    s = render_fig_top(prs, "Dataset — 12 structured scene types",
        fig("dataset_structure.png"),
        [
        (0, "**7703 scenes**, 12 enforced types **T0–T11** (train/val/test = 5502/1100/1101), each with its own invariant — structured, auditable, not random soup."),
        (0, "Glare-occlusion stress types ⭐: **T4** (HR front HIDES a weak target) and **T11** (glare BEHIND a weak front object); lateral types **T7–T9** add in-plane **roll**."),
        (0, "Stores histogram (superset) + rich GT; the multi-echo point cloud is **derived on the fly** so pre- and post-processing share one source."),
        ], fig_h_max=3.2, size=18)
    set_notes(s, "資料集共 7703 張,12 種結構化類型 T0–T11,每一類都有強制不變量(例如重疊型一定前後對齊且部分重疊、"
        "橫向型一定是細高 stripe 加間距),所以是有結構、可稽核的,不是亂數湯。train/val/test=5502/1100/1101。\n\n"
        "兩個炫光遮蔽壓力類型最關鍵:T4=HR 在前把後方弱目標遮住、T11=弱前景擋住後方的 HR(炫光躲在後面)。"
        "橫向型 T7–T9 還加了平面內 roll(旋轉),用來量斜向解析度。每張存直方圖(超集)+ 豐富 GT,多重回波點雲"
        "在需要時即時 derive,讓前處理與後處理共用同一份來源。")

    # ==================================================================
    # RESULTS (3 pages)
    # ==================================================================
    # ---- 18. S1-S6 benchmark table -----------------------------------
    s = slide_title_only(prs); set_title(s, "Results — S1–S6 benchmark (depth RMSE, m)")
    add_table(s, CL, CT, CW, 3.0,
        ["Scene", "B1", "B2", "OURS", "B3", "B4"],
        [
        ["S1 Flat",            "0.135", "0.072", "0.135", "0.135", "0.058"],
        ["S2 Single-HR",       "3.31",  "3.29",  "0.203", "0.203", "0.154"],
        ["S3 Multi-Obj",       "2.26",  "2.25",  "0.354", "0.355", "0.449"],
        ["S5 Lateral (rot0)",  "9.2",   "9.2",   "1.34",  "0.23",  "0.49"],
        ["S6 Range",           "3.31",  "3.31",  "1.45",  "0.27",  "0.163"],
        ],
        header_size=18, body_size=18,
        bold_cells={(0, 5), (1, 5), (2, 3), (2, 4), (3, 4), (4, 5)})
    add_text(s, CL, CT + 3.15, CW, CB - (CT + 3.15), [
        (0, "**OURS** cuts B1's glare error **up to ~16× (S2)**, ~2–7× on S3/S5/S6, at **B1-class latency (0.91 µs)** — without leaving the chip."),
        (0, "**B3** owns lateral resolution & recall (S5); **B4** owns depth-RMSE on S2/S6 and **mIoU on S3/S5/S6**. S4 omitted (all ambient-limited)."),
        (1, "Red = per-scene best. B1≈B2: detection without echo-selection buys nothing under glare."),
    ], size=20)
    set_notes(s, "S1–S6 六個手調場景的深度 RMSE(公尺,common-valid)。重點:OURS 把 B1 的炫光誤差最多砍掉約 "
        "16 倍(S2),S3/S5/S6 約 2–7 倍,而且只用 B1 級的延遲(0.91 微秒),不用離開晶片。B3 在橫向解析度與 recall(S5)最強;"
        "B4 在 S2/S6 的深度 RMSE 最好、而且 mIoU 在 S3/S5/S6 都最佳。S4 省略(所有方法都被背景光打到同一個地板)。"
        "紅字是每個場景的最佳。B1≈B2 說明:只有偵測、沒有回波選擇,在炫光下毫無幫助。")

    # ---- 19. 120-scene distribution evaluation -----------------------
    s = render_fig_top(prs, "Results — 120-scene evaluation (12 types × 10, random)",
        fig("preview_by_type.png"),
        [
        (0, "Beyond the 6 hand-tuned scenes: **120 randomly-sampled scenes** scored per type → answers the *sim-tuning* worry (eval ≠ tuning set)."),
        (0, "**Three-way win reproduced at distribution level:** OURS recall 0.73 at floor latency · **B3 best RMSE 1.13 / recall 0.79** · **B4 best mIoU 0.95 / fewest ghosts**."),
        (0, "Glare-occlusion types **T4/T11**: OURS recovers the background (recall **0.73–0.79**), B3 **0.50–0.88**; B4 stays conservative (0.33–0.38) but keeps ghosts lowest."),
        ], fig_h_max=3.1, size=18)
    set_notes(s, "只有 6 個手調場景說服力不夠,所以我們對 data_preview 的 120 張隨機抽樣場景(12 類各 10)跑全部五個"
        "演算法,按類型聚合。這直接回應『你是不是在調過的場景上評估』的疑慮——評估集不是任何旋鈕調過的場景。\n\n"
        "結果在分布層級重現了三軸三贏:OURS 用地板級延遲拿到 recall 0.73;B3 的 RMSE 1.13、recall 0.79 雙料最佳;"
        "B4 的 mIoU 0.95、ghost 最少雙料最佳。炫光遮蔽類型 T4/T11:OURS 撈回背景(recall 0.73–0.79),"
        "B3 介於 0.50–0.88(T4 較低 0.50、T11 較高 0.88),B4 較保守(0.33–0.38)但 ghost 壓最低。")

    # ---- 20. 5-axis radar summary ------------------------------------
    s = render_fig_side(prs, "Results — five-axis performance radar",
        fig("radar_performance.png"),
        [
        (0, "One picture, the whole trade-off (outer rim = better on **every** axis)."),
        (0, "**OURS (red):** spikes on **Latency & FLOPs**, with strong **BG Recall** — the real-time protagonist."),
        (0, "**B3 (teal):** owns **Depth RMSE & BG Recall** — the accuracy/recovery ceiling."),
        (0, "**B4 (orange):** owns **mIoU** — the cleanest segmentation."),
        (1, "Axes: Latency · FLOPs · Depth RMSE · mIoU · Background Recall (each min-max normalized across algorithms)."),
        ], fig_frac=0.46, size=19)
    set_notes(s, "一張圖看完所有取捨。五個軸都正規化成「越外圈=越好」(延遲、FLOPs、RMSE 這種越低越好的已反向)。\n\n"
        "OURS(紅)在延遲與 FLOPs 兩軸爆出,而且 BG Recall 也高——即時主角。B3(青)獨佔 Depth RMSE 與 BG Recall"
        "——精度與撈回天花板。B4(橘)獨佔 mIoU——最乾淨的分割。五軸:延遲、FLOPs、深度 RMSE、mIoU、背景 recall,"
        "每軸都是跨演算法 min-max 正規化,所以讀的是相對排名與取捨,不是絕對尺度。")

    # ==================================================================
    # CONCLUSION + FUTURE WORK
    # ==================================================================
    # ---- 21. Conclusion ----------------------------------------------
    s = render_text(prs, "Conclusion", [
        (0, "**Optics now matches the LiDAR literature:** a dedicated **retro channel** makes HR signs glare across realistic incidence angles (±40deg), not only face-on."),
        (0, "**Cleaner twin:** the non-physical veiling layer is gone; only first-principles pile-up + blooming remain → a more defensible digital twin."),
        (0, "**Three-axis-three-wins, confirmed on 120 scenes:** OURS = real-time protagonist (recall at floor latency) · B3 = accuracy/recall ceiling · B4 = cleanest segmentation."),
        (0, "**OURS' selling point holds:** in-histogram background recall, **hardware-friendly** (add / compare / shift), ~0.91 µs ≈ B1."),
    ], size=21)
    set_notes(s, "三個結論。① 光學現在對齊 LiDAR 文獻:用獨立 retro 通道讓 HR 標誌在真實入射角範圍(±40 度)都炫光,"
        "不再只有正對時。② 孿生更乾淨:非物理的 veiling 層拿掉了,只剩可從第一性原理導出的 pile-up + blooming,"
        "更站得住腳。③ 三軸三贏在 120 張上得到證實:OURS=即時主角、B3=精度/recall 天花板、B4=最乾淨分割。"
        "OURS 的賣點成立:直方圖內背景 recall、hardware-friendly(加/比較/位移)、約 0.91 微秒 ≈ B1。")

    # ---- 22. Future work ---------------------------------------------
    s = render_text(prs, "Future work", [
        (-1, "**1 · FPGA implementation of the OURS pipeline**"),
        (1, "Map Stage 0–3 to the TDC platform: power-of-two shifts, fixed-latency top-2, no sorter/divider."),
        (1, "Validate the ~0.91 µs/pixel pipeline-latency claim on real hardware (Xilinx/AMD)."),
        (-1, "**2 · Realistic deployment scene (digital-twin value)**"),
        (1, "Upgrade T10 open-road into a benchmark scene with real proportions: reflective signs (HR) + pedestrians + guardrail + far background."),
        (1, "Needs the target spec (FPGA model, real LiDAR range / FOV / resolution) to anchor the geometry — **input requested**."),
        (-1, ""),
        (-1, "Also pending: complete S5 d_min(R, angle) sweep · cylinder in-plane roll (optional)."),
    ], size=20)
    set_notes(s, "兩個方向。① 把 OURS pipeline 做進 FPGA:Stage 0–3 對應到 TDC 平台,用 2 的冪次位移、固定延遲的 top-2、"
        "不用排序器/除法器;在真實硬體(Xilinx/AMD)上驗證每像素約 0.91 微秒的管線延遲。② 擬真部署場景(數位孿生的價值):"
        "把 T10 開放道路升級成正式 benchmark 場景,用真實比例放反光標誌(HR)+ 行人 + 護欄 + 遠景。這需要你提供目標規格"
        "(FPGA 型號、真實 LiDAR 的 range/FOV/解析度)才能把幾何對上。另外待補:完整的 S5 d_min(R,角度) sweep、圓柱平面內 roll(選用)。")

    # ---- 23. References ----------------------------------------------
    s = render_text(prs, "References", [
        (-1, "**Related work (positioning):** [RW1] Tontini'24 (SPAD pile-up) · [RW2] Sun'22 (DNN SR) · [RW3] Seo'20 (SPAD/TDC HW) · [RW4] Man'21 (multi-echo) · [RW5] Pan'25 (point-cloud post)."),
        (-1, ""),
        (-1, "**Retro-reflectance → LiDAR glare/blooming:** Cheong & Ha (2024), IEEE ICCE-Asia · Uttarkabat et al. (2024) *BloomNet*, IEEE IV · Xie et al. (2025), Applied Sci. 15(7):3904 (B3/UDF) · Physically-Based Automotive LiDAR Sim, arXiv:2512.05932 · US 11,536,804 / US 11,592,537 / CN 114729997A."),
        (-1, ""),
        (-1, "**Retro-reflection standards:** ASTM E808 · E810 · D4956 · CIE 54.2 (observation angle α, entrance angle β, coefficient R_A)."),
        (-1, ""),
        (-1, "**BRDF / microfacet:** Cook & Torrance (1982) · Beckmann & Spizzichino (1963) · Walter et al. (2007) · Schlick (1994) · Karis (2013)."),
    ], size=16)

    os.makedirs(os.path.dirname(OUT_PROJ), exist_ok=True)
    prs.save(OUT_PROJ)
    n = len(prs.slides._sldIdLst)
    print(f"saved {OUT_PROJ}  ({n} slides)")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--v2", action="store_true",
                    help="build the legacy 44-page v2 report instead of the project report")
    args = ap.parse_args()
    if args.v2:
        build()
    else:
        build_project()
