"""Build 0629_SPAD_meeting.pptx — a ~24-slide, 30-min meeting deck (all English).

Narrative (起承轉合): glare problem -> why a digital twin (how it is built:
optics + SPAD Poisson trigger + dead-time) -> why the benchmark / why OURS is
designed this way -> 3 result slides.  Figures-heavy, sparse text; detailed
narration lives in speaker notes.

Advisor notes honoured:
  * "reproduce / simulate the phenomena", never "prove".
  * radar mIoU axis on an ABSOLUTE linear scale (min-max made OURS look unfairly
    low) + a real data table beside it.
  * 4 algorithms only (B2 OS-CFAR dropped): B1 / OURS / B3 / B4.
  * 12 scene types as a TREE (coverage of real-life situations).

Run:  python -m tools.build_meeting_pptx
Out:  results/report/0629_SPAD_meeting.pptx
"""
from __future__ import annotations
import os, re, csv, subprocess, tempfile
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn

import tools.build_report_pptx as R

ROOT = R.ROOT
OUT = os.path.join(ROOT, "results", "report", "0629_SPAD_meeting.pptx")
PROJ = R.PROJ
os.makedirs(PROJ, exist_ok=True)
def pj(n): return os.path.join(PROJ, n)

DRAWIO = r"C:\Program Files\draw.io\draw.io.exe"
DESKTOP = r"C:\Users\ian09\Desktop"

# algo display
ALGOS = ["b1", "ours", "b3", "b4"]
ACOL = {"b1": "#888888", "ours": "#D55E00", "b3": "#0072B2", "b4": "#009E73"}
ALAB = {"b1": "B1 Strongest", "ours": "OURS", "b3": "B3 UDF", "b4": "B4 U-Net"}


# --------------------------------------------------------------------------- #
# data
# --------------------------------------------------------------------------- #
def preview_overall():
    rows = {}
    for r in csv.DictReader(open(os.path.join(ROOT, "results", "preview_eval_overall.csv"))):
        rows[r["algorithm"]] = {k: (float(v) if _num(v) else v) for k, v in r.items()}
    return rows

def _num(v):
    try:
        float(v); return True
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# figure: fixed radar (mIoU / recall / rmse absolute-linear; latency / flops log)
# --------------------------------------------------------------------------- #
def gen_meeting_radar(out_path):
    m = preview_overall()
    RMSE_CAP = 2.5                       # m; >=cap -> worst (0)
    def lognorm(key, invert=True):       # log10 then min-max across algos
        vals = {a: np.log10(max(m[a][key], 1e-9)) for a in ALGOS}
        lo, hi = min(vals.values()), max(vals.values())
        out = {}
        for a in ALGOS:
            f = (vals[a] - lo) / (hi - lo) if hi > lo else 1.0
            out[a] = (1.0 - f) if invert else f
        return out
    lat = lognorm("latency_us")
    flo = lognorm("flops")
    axes = ["Latency", "FLOPs", "Depth RMSE", "mIoU", "BG Recall"]
    norm = {}
    for a in ALGOS:
        norm[a] = [
            lat[a],
            flo[a],
            1.0 - min(m[a]["depth_rmse"] / RMSE_CAP, 1.0),   # absolute, capped
            m[a]["miou"],                                     # absolute 0-1
            m[a]["background_recall"],                        # absolute 0-1
        ]
    n = len(axes)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    closed = np.concatenate([ang, ang[:1]])
    fig, ax = plt.subplots(figsize=(6.4, 6.2), subplot_kw={"polar": True})
    ax.set_theta_offset(np.pi / 2); ax.set_theta_direction(-1)
    ax.set_xticks(ang)
    ax.set_xticklabels([a + ("\n(low=good)" if a in ("Latency", "FLOPs", "Depth RMSE") else "")
                        for a in axes], fontsize=11)
    ax.set_ylim(0, 1.0); ax.set_yticks([0.25, 0.5, 0.75, 1.0]); ax.set_yticklabels([])
    ax.grid(True, alpha=0.4)
    for a in ALGOS:
        v = np.array(norm[a] + norm[a][:1])
        ax.plot(closed, v, color=ACOL[a], linewidth=2.4, label=ALAB[a])
        ax.fill(closed, v, color=ACOL[a], alpha=0.10)
    ax.legend(loc="upper right", bbox_to_anchor=(1.32, 1.12), fontsize=10)
    fig.text(0.5, 0.015,
             "mIoU / Recall / RMSE on absolute linear scale;  Latency / FLOPs log-relative.  Outer = better.",
             ha="center", fontsize=8.5, color="gray")
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return out_path


# --------------------------------------------------------------------------- #
# figure: 12 scene-type tree
# --------------------------------------------------------------------------- #
def gen_dataset_tree(out_path):
    groups = [
        ("Single surface\n(sanity)", ["T0  Flat wall", "T1  Single HR", "T2  Single normal"]),
        ("Depth overlap\n(occlusion / glare)", ["T3  2x HR overlap", "T4  HR front + normal back  *",
                                                "T5  2x normal overlap", "T11 normal front + HR back  *"]),
        ("Lateral stripes\n(+ in-plane roll)", ["T7  2x HR stripe", "T8  2x normal stripe", "T9  HR + normal stripe"]),
        ("Multi / realistic", ["T6  Multi-object", "T10 Open road"]),
    ]
    fig, ax = plt.subplots(figsize=(11.5, 6.2)); ax.axis("off")
    ax.set_xlim(0, 12); ax.set_ylim(0, 10)
    leaves = sum(len(g[1]) for g in groups)
    ys = np.linspace(9.2, 0.8, leaves)
    rootx, gx, lx = 0.7, 4.2, 6.6
    rooty = 5.0
    def box(x, y, w, h, txt, fc, fs, bold=True):
        ax.add_patch(FancyBboxPatch((x, y - h / 2), w, h, boxstyle="round,pad=0.04,rounding_size=0.10",
                                    fc=fc, ec="black", lw=1.8))
        ax.text(x + w / 2, y, txt, ha="center", va="center", fontsize=fs,
                fontweight=("bold" if bold else "normal"), family="DejaVu Sans")
    box(rootx, rooty, 3.0, 1.1, "12 structured\nscene types", "#1F3864", 13)
    ax.texts[-1].set_color("white")
    li = 0
    gcols = ["#E8EEF7", "#FCE9D6", "#E3F1E3", "#F1E3F1"]
    for (gname, leaves_), gc in zip(groups, gcols):
        gy = float(np.mean(ys[li:li + len(leaves_)]))
        ax.plot([rootx + 3.0, gx], [rooty, gy], color="black", lw=1.6)
        box(gx, gy, 2.3, 1.05, gname, gc, 11)
        for lf in leaves_:
            ly = ys[li]; li += 1
            star = lf.strip().endswith("*")
            ax.plot([gx + 2.3, lx], [gy, ly], color="black", lw=1.3)
            box(lx, ly, 3.5, 0.62, lf.replace("  *", "  (glare-hide)"),
                "#FFF3BF" if star else "white", 10, bold=star)
    ax.text(11.9, 0.1, "*  glare-occlusion stress cases", ha="right", va="bottom",
            fontsize=9, color="#9A6A00", style="italic")
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return out_path


# --------------------------------------------------------------------------- #
# figure: common-baseline I/O pipeline
# --------------------------------------------------------------------------- #
def gen_io_baseline(out_path):
    fig, ax = plt.subplots(figsize=(11.5, 5.0)); ax.axis("off")
    ax.set_xlim(0, 12); ax.set_ylim(0, 7)
    def box(x, y, w, h, txt, fc="white", fs=13, tc="black", sub=None):
        ax.add_patch(FancyBboxPatch((x, y - h / 2), w, h, boxstyle="round,pad=0.04,rounding_size=0.10",
                                    fc=fc, ec="black", lw=2.0))
        ax.text(x + w / 2, y + (0.12 if sub else 0), txt, ha="center", va="center",
                fontsize=fs, fontweight="bold", color=tc)
        if sub:
            ax.text(x + w / 2, y - 0.22, sub, ha="center", va="center", fontsize=9.5,
                    color="#555555", style="italic")
    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color="black", lw=2.0))
    box(0.3, 3.5, 2.4, 2.4, "Per-pixel\nhistogram\n(H x W x T)", "#1F3864", 13, "white")
    lanes = [("B1 Strongest", 5.6, "white", None),
             ("OURS", 4.25, "#FDE3D0", None),
             ("B3 UDF", 2.75, "white", "post: on B1 depth"),
             ("B4 U-Net", 1.4, "white", "post: on B1 depth")]
    for name, y, fc, sub in lanes:
        box(4.6, y, 2.9, 1.0, name, fc, 13, sub=sub)
        arrow(2.7, 3.5, 4.6, y)
        arrow(7.5, y, 9.4, 3.5)
    box(9.4, 3.5, 2.3, 2.4, "Depth map\n(H x W)", "#1F3864", 13, "white")
    ax.text(6.05, 6.7, "Same per-pixel histogram in", ha="center", fontsize=13, fontweight="bold")
    ax.text(6.05, 0.25, "Same depth_map[H, W] out  ->  fair, common-baseline comparison",
            ha="center", fontsize=13, color="#1F3864", fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return out_path


# --------------------------------------------------------------------------- #
# export a single page of a multi-page .drawio to PNG
# --------------------------------------------------------------------------- #
def export_drawio_page(drawio_path, page_index, out_png, scale=2):
    xml = open(drawio_path, encoding="utf-8").read()
    diags = re.findall(r"<diagram\b.*?</diagram>", xml, flags=re.S)
    one = f'<mxfile host="Electron" pages="1">{diags[page_index]}</mxfile>'
    tmp = os.path.join(tempfile.gettempdir(), f"_dwg_{os.getpid()}_{page_index}.drawio")
    open(tmp, "w", encoding="utf-8").write(one)
    subprocess.run([DRAWIO, "-x", "-f", "png", "-o", out_png, tmp,
                    "--no-sandbox", "-s", str(scale)],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
    return out_png


def _find_drawios():
    """Locate the ch2 (4-page) and ch3 (2-page) .drawio by page count, so we never
    depend on the exact unicode bytes of the Chinese filenames. Prefer the repo
    backups, fall back to the Desktop masters."""
    cands = []
    for d in (os.path.join(ROOT, "thesis_figures"), DESKTOP):
        if not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if f.endswith(".drawio") and "範本" not in f and "template" not in f.lower():
                cands.append(os.path.join(d, f))
    ch2 = ch3 = None
    for p in cands:
        try:
            npg = len(re.findall(r"<diagram\b", open(p, encoding="utf-8").read()))
        except Exception:
            continue
        if npg == 4 and ch2 is None:
            ch2 = p
        elif npg == 2 and ch3 is None:
            ch3 = p
    return ch2, ch3


def prepare_meeting_figures():
    gen_meeting_radar(pj("meeting_radar.png"))
    gen_dataset_tree(pj("dataset_tree.png"))
    gen_io_baseline(pj("io_baseline.png"))
    try:
        from evaluation.plots import plot_depth_map_comparison
        plot_depth_map_comparison("s3_multi_object", out_dir=PROJ,
                                  algos=["b1", "ours", "b3", "b4"])
    except Exception as e:
        print("depthmap gen skipped:", e)
    ch2, ch3 = _find_drawios()
    try:
        if ch3:
            export_drawio_page(ch3, 0, pj("m_sys_arch.png"))    # 圖3-1 system arch
        if ch2:
            export_drawio_page(ch2, 2, pj("m_pileup.png"))      # 圖2-4 pile-up
            export_drawio_page(ch2, 3, pj("m_multiecho.png"))   # 圖2-5 multi-echo
            export_drawio_page(ch2, 1, pj("m_linescan.png"))    # 圖2-3 line-scan
        print("drawio: ch2=%s ch3=%s" % (bool(ch2), bool(ch3)))
    except Exception as e:
        print("drawio export skipped:", e)


# --------------------------------------------------------------------------- #
# build the deck
# --------------------------------------------------------------------------- #
def build_meeting():
    prepare_meeting_figures()
    prs = Presentation(R.TPL)
    xs = prs.slides._sldIdLst
    for sld in list(xs):
        rId = sld.get(qn("r:id"))
        if rId:
            prs.part.drop_rel(rId)
        xs.remove(sld)

    def notes(s, t): R.set_notes(s, t); return s

    # ===== 1. Title =====
    s = prs.slides.add_slide(prs.slide_layouts[R.TITLE_LAYOUT])
    if s.shapes.title is not None:
        tf = s.shapes.title.text_frame; tf.clear()
        R._runs(tf.paragraphs[0], "Adaptive Glare Detection & Multi-Echo Filtering",
                32, R.NAVY, bold_default=True)
        R._runs(tf.add_paragraph(), "for a 1D Line-Scan SPAD LiDAR", 28, R.NAVY, bold_default=True)
    for ph in s.placeholders:
        if ph.has_text_frame and ph != s.shapes.title:
            tf = ph.text_frame; tf.clear()
            R._runs(tf.paragraphs[0], "High-Fidelity Digital-Twin Validation", 22, R.GREY)
            R._runs(tf.add_paragraph(), "SPAD Meeting · 2026-06-29", 18, R.GREY)
            break

    # ===== 2. Outline =====
    notes(R.render_text(prs, "Outline", [
        (0, "**1. The problem** — why HR glare matters and why fix it on-sensor"),
        (0, "**2. The digital twin** — why we need it, and how its physics are built"),
        (0, "**3. Benchmark & OURS** — why the evaluation is set up this way"),
        (0, "**4. Results** — three axes, three winners"),
    ]), "30-min talk. The weight is on parts 2 and 3: how the twin reproduces the sensor "
        "physics, and why OURS is designed the way it is. Results are kept to three slides.")

    # ===== 3. Background =====
    notes(R.render_fig_side(prs, "1D Line-Scan SPAD LiDAR", pj("m_linescan.png"), [
        (0, "Pulsed laser -> **DOE fans a line** -> a 1-axis galvo scans rows."),
        (0, "Echoes hit a **32x32 SPAD line array**; each pixel builds a timing histogram."),
        (0, "One scan axis -> fewer moving parts, higher frame rate -> attractive for **automotive**."),
    ], fig_frac=0.5), "Establish the platform in one slide: line-scan, SPAD histogram, automotive context.")

    # ===== 4. Glare: three effects =====
    notes(R.render_two_fig_top(prs, "The problem: HR glare has three effects",
        [pj("m_pileup.png"), pj("m_multiecho.png")], [
        (0, "**Pile-up -> range walk**: strong rising edge saturates early bins, peak read too near."),
        (0, "**Blooming**: optical/cross-talk bleed paints the HR depth onto neighbour pixels."),
        (0, "**Multi-echo / mixed-pixel ghost**: foreground + background in one beam -> a CoM ghost between them, **background buried**."),
    ], fig_h_max=2.7, captions=["pile-up / range walk", "multi-echo / mixed-pixel"]),
        "Three coupled artifacts, all from one cause: a high-reflectivity return. The key one for "
        "us is the buried background — it is recoverable because the real echo still survives as a weaker second peak.")

    # ===== 5. Goal =====
    notes(R.render_text(prs, "Goal: suppress glare on-sensor", [
        (0, "**Hardware-friendly** — adds, compares, shifts only; no division, no sorting."),
        (0, "**Self-triggering** — detects glare per-pixel and switches itself on; no global mode flag."),
        (0, "**Low latency** — a single in-histogram pass, fixed pipeline depth (~0.91 µs)."),
        (0, "**Background recall** — actively recovers the buried wall, not just rejects ghosts."),
    ]), "These four are the design contract for OURS; every later design choice traces back here.")

    # ===== 6. Real platform =====
    notes(R.render_figure_full(prs, "The real platform", pj("m_sys_arch.png"),
        takeaway="Transmitter (940 nm laser, DOE, GVS002 galvo) · FPGA (Kintex-7 KC705) · Receiver (Edmund filter, lens, 32x32 SPAD)."),
        "Our lab platform, inherited and extended. FPGA orchestrates laser, galvo and SPAD timing, "
        "builds histograms and streams depth to the PC.")

    # ===== 7. System bottleneck =====
    notes(R.render_text(prs, "Why not just measure on the bench?", [
        (0, "After a **laser swap**, emitted power dropped sharply -> far fewer echo photons."),
        (0, "Histogram **SNR collapses**; most ranges no longer image cleanly."),
        (0, "Only a **narrow near range (~2.889 m)** yields a trustworthy histogram today."),
        (0, "And the bench gives **no ground truth** and **no controlled sweeps** of distance / reflectivity / ambient."),
    ]), "This is the honest motivation for simulation: the current bench cannot support a full, "
        "controlled, GT-backed evaluation. Real-hardware validation across the full range is the next hardware phase.")

    # ===== 8. Why digital twin =====
    notes(R.render_text(prs, "Why a digital twin", [
        (0, "We need **known ground truth** + **controlled** distance / reflectivity / multi-target / ambient + the **full range**."),
        (0, "So we build a forward model that **reproduces the sensor physics from first principles**."),
        (0, "We **reproduce / simulate** the phenomena — we do **not** claim to *prove* the hardware."),
        (0, "Discipline: any effect we cannot derive from physics is removed (we dropped a hand-injected 'veiling' layer)."),
    ]), "Advisor's wording matters: reproduce / simulate, never prove. The veiling removal is the "
        "credibility anchor — we only keep effects derivable from trigger-probability + optics.")

    # ===== Physics 1 — optics module (with formulas, for rigour) =====
    notes(R.render_figure_full(prs, "Physics 1 — optics module (reflection model)",
        R.proj("model_formulas.png"),
        takeaway="Return = diffuse (Lambertian/π) + specular (Cook-Torrance) + retro channel — all angle-dependent;  HR / retro targets return orders more photons."),
        "The received photon count is N = N_diff + N_spec + N_retro, each scaled by the 1/R^2 geometric "
        "term. Diffuse is Lambertian (rho/pi · cos theta); specular is Cook-Torrance with a Beckmann "
        "distribution D and Smith masking G (monostatic, so G = G1^2); the retro channel models road "
        "signs with an observation-angle Gaussian. A face-on retro / HR target returns orders more "
        "photons than a matte wall — that is the physical origin of the saturating return that drives glare.")

    # ===== Physics 2 — SPAD trigger statistics =====
    notes(R.render_text(prs, "Physics 2 — SPAD trigger statistics", [
        (0, "Photon arrivals follow an **inhomogeneous Poisson process** — we model a per-bin **trigger probability**, not a linear photon sum."),
        (0, "P(trigger at bin k) = lambda_k · exp(−Σ_{j<k} lambda_j Δt): once a bin fires it **shadows** the bins just after it."),
        (0, "Dead-time is **short**, so within one measurement the SPAD **re-arms and fires several times** — it does **not** cap at one event per pulse."),
    ], eqs=[R.eq("spad")] if os.path.exists(R.eq("spad")) else None),
        "Key correction: the SPAD is NOT one-shot per pulse. With a short dead-time it re-arms and "
        "records multiple photons per measurement window. The non-linearity that matters is the "
        "exp() shadowing term — earlier bins suppress the probability of later ones, so under a "
        "strong return the early bins win. This non-invertibility is also why a DL denoiser trained "
        "on a naive-Poisson sim would prove nothing.")

    # ===== Physics 3 — dead-time -> pile-up =====
    notes(R.render_fig_side(prs, "Physics 3 — dead-time -> pile-up", pj("m_pileup.png"), [
        (0, "After each detection the SPAD is blind for only **~10 ns**, then **re-arms** (non-paralyzable) -> several detections per pulse."),
        (0, "But each detection **masks the next ~10 ns of bins**; under a strong return the early bins fire first and keep masking the bins **around the true peak**."),
        (0, "Counts pile onto the **rising edge** -> the histogram skews **early** -> **range walk** (measured too near)."),
    ], fig_frac=0.5), "Short dead-time (~10 ns) means multiple triggers, but the repeated blind windows "
        "still drop counts around the true peak -> pile-up -> range walk. Validated: walk lands at "
        "1–3 cm, matching SPAD literature.")

    # ===== Why the three together produce glare (concrete) =====
    notes(R.render_text(prs, "Why the three together produce glare", [
        (0, "**Optics** — a high-reflectivity target sends back a **huge photon burst**."),
        (0, "**Too many, too early** — the first time-bins fill at once and the burst **bleeds to neighbour pixels -> blooming**."),
        (0, "**Dead-time masking** — repeated blind windows drop counts around the true peak **-> pile-up / range walk**."),
        (-1, ""),
        (0, "The real surface behind still survives as a **weaker second peak** — buried, but **recoverable** -> OURS's target."),
    ]), "Plain-language bridge: strong return -> too many photons too early -> early bins win + neighbours "
        "bloom + dead-time masks the true peak. The buried-but-surviving second peak is exactly what OURS recovers.")

    # ===== 14. Evaluation rationale =====
    notes(R.render_text(prs, "Why the benchmark is set up this way", [
        (0, "To expose a glare method's weak spots you must **sweep**: distance, reflectivity, multi-target, ambient."),
        (0, "And you must have **ground truth** to quantify error — only the twin gives both."),
        (0, "So: a structured **dataset** for distribution-level stats + **S1–S6** controlled stress scenes."),
    ]), "Sets up the next two slides: the 12-type dataset tree and the S1–S6 scenes.")

    # ===== 15. Dataset tree =====
    notes(R.render_figure_full(prs, "Dataset: 12 scene types (coverage tree)", pj("dataset_tree.png"),
        takeaway="Single surface · depth overlap · lateral stripes (+roll) · multi/realistic — covering everyday situations."),
        "Advisor #4: show the taxonomy as a tree to argue coverage of real-life situations. Starred "
        "types (T4, T11) are the glare-occlusion stress cases — the hardest for background recall.")

    # ===== 16. S1-S6 scenes =====
    notes(R.render_figure_full(prs, "S1–S6 controlled stress scenes",
        R.fig("scenes_topdown_schematic.png"),
        takeaway="Flat · single-HR · multi-object · ambient sweep · lateral resolution · range stacking."),
        "S1 sanity, S2 the canonical glare case, S3 multi-object, S4 ambient, S5 lateral resolution "
        "(algorithm-dependent), S6 range stacking.")

    # ===== 17. Common-baseline I/O =====
    notes(R.render_figure_full(prs, "Same input, same output — fair comparison", pj("io_baseline.png"),
        takeaway="Pre eats the histogram, post eats B1 depth; all four emit depth_map[H,W]."),
        "Critical for fairness: every algorithm is scored on the same depth_map interface from the "
        "same histogram, so differences are the method, not the I/O.")

    # ===== 18. Algorithm positioning =====
    s = R.slide_title_only(prs); R.set_title(s, "Four algorithms — two floors, OURS, one ceiling")
    R.add_table(s, R.CL, R.CT + 0.2, R.CW, 3.6,
        ["Algorithm", "Type", "Input", "One-liner"],
        [["B1 Strongest", "pre", "histogram", "strongest echo; no glare handling (naive floor)"],
         ["OURS", "pre", "histogram", "single-pass in-histogram; recovers background (real-time)"],
         ["B3 UDF", "post", "multi-echo cloud", "MSAC plane + occlusion recovery (accuracy ceiling)"],
         ["B4 U-Net", "post", "multi-echo grid", "residual CNN; cleanest segmentation (mIoU ceiling)"]],
        header_size=16, body_size=15, bold_cells={(1, 0), (1, 3)})
    notes(s, "B2 OS-CFAR dropped for this talk. OURS is the only real-time (pre, µs) method that "
             "approaches the offline post-processing ceilings.")

    # ===== 19. OURS pipeline =====
    notes(R.render_figure_full(prs, "OURS — single-pass in-histogram pipeline",
        R.st1("stage1_ours_pipeline.png"),
        takeaway="Stage 0 noise floor -> Stage 1 top-2 echo -> Stage 2 distance-adaptive I_sat -> Stage 3 glare decision + recall."),
        "The protagonist. Stages 0–2 are per-pixel; Stage 3 uses row neighbours (free, the row is "
        "built in parallel) for a spatial-correlation glare decision.")

    # ===== 20. OURS design rationale =====
    notes(R.render_text(prs, "Why OURS is designed this way", [
        (0, "**No division** -> distance-adaptive I_sat is a power-of-two **bit-shift** LUT (maps the optics 1/R² falloff)."),
        (0, "**No sorting** -> top-2 echoes via a sliding CoM sum + two comparators (vs OS-CFAR's sort)."),
        (0, "**Self-triggering** -> Stage-3 condition (saturated peak ∧ real 2nd peak ∧ neighbour agrees) switches recall on."),
        (0, "**Fixed latency** -> one streaming pass, ~91 cycles @100 MHz ≈ **0.91 µs**, frame-size independent."),
    ]), "Each bullet ties a hardware constraint to a physics fact from slides 10–12. This is the "
        "'why this design' the advisor asked for.")

    # ===== Results 1/4: depth-map imaging (same scene, four algorithms) =====
    notes(R.render_figure_full(prs, "Results 1/4 — same scene, four algorithms (S3)",
        pj("depthmap_s3_multi_object.png"),
        takeaway="B1 ghosts the near HR sign;  OURS flags glare (red) and recovers the wall;  B3 / B4 clean it offline."),
        "The visual the professors need: identical S3 scene, GT vs B1 / OURS / B3 / B4 depth maps. "
        "Look at the near HR sign on the left — B1 pulls it too near and blooms it; OURS' red glare "
        "flags mark where it switched to the second peak and recovered the background; B3/B4 reach a "
        "similar result but only as offline post-processing.")

    # ===== Results 2/4: RMSE table =====
    s = R.slide_title_only(prs); R.set_title(s, "Results 2/4 — depth RMSE (m), S1–S6")
    R.add_table(s, R.CL, R.CT + 0.2, R.CW, 3.4,
        ["Scene", "B1", "OURS", "B3", "B4"],
        [["S1 Flat", "0.14", "0.14", "0.14", "0.06"],
         ["S2 Single-HR", "3.31", "0.20", "0.20", "0.15"],
         ["S3 Multi-object", "2.26", "0.35", "0.35", "0.45"],
         ["S4 Ambient (20k)", "10.8", "10.8", "10.8", "15.4"],
         ["S5 Lateral (rot0)", "9.22", "1.34", "0.23", "0.49"],
         ["S6 Range stack", "3.31", "1.45", "0.27", "0.16"]],
        header_size=16, body_size=15, bold_cells={(1, 2), (2, 2)})
    R.add_text(s, R.CL, R.CB - 0.7, R.CW, 0.6,
        [(-1, "OURS collapses S2 glare error 3.31 -> 0.20 m at B1-level latency; B3/B4 set the offline ceiling.")],
        size=18, align=PP_ALIGN.CENTER, color=R.NAVY)
    notes(s, "B1≈OURS on no-glare scenes (S1/S4) by design. The story is S2/S3: OURS jumps to near-ceiling accuracy in real time.")

    # ===== 22. Results: radar + table =====
    s = R.slide_title_only(prs); R.set_title(s, "Results 3/4 — three axes, three winners")
    R.place_image(s, pj("meeting_radar.png"), R.CL, R.CT, R.CW * 0.52, R.CH,
                  halign="left", valign="middle")
    tx = R.CL + R.CW * 0.52 + 0.2
    m = preview_overall()
    R.add_table(s, tx, R.CT + 0.5, R.CR - tx, 2.4,
        ["", "RMSE", "mIoU", "Recall", "Lat."],
        [["B1", "2.12", "0.86", "0.00", "0.9µs"],
         ["OURS", "1.38", "0.89", "0.73", "0.9µs"],
         ["B3", "1.13", "0.91", "0.79", "69ms"],
         ["B4", "1.24", "0.95", "0.43", "30ms"]],
        header_size=14, body_size=14, bold_cells={(1, 0)})
    R.add_text(s, tx, R.CT + 3.2, R.CR - tx, 2.6, [
        (0, "**OURS** — real-time (µs), strong recall"),
        (0, "**B3** — accuracy / recall ceiling"),
        (0, "**B4** — mIoU / ghost-cleanliness ceiling"),
        (-1, "mIoU axis is absolute-linear (values are close, ~0.86–0.95)."),
    ], size=16)
    notes(s, "Addresses the advisor: on a min-max radar OURS' mIoU 0.889 looked crushed (only 31% of "
             "the 0.86–0.95 span). On an absolute scale it sits near the rim — the table proves the "
             "values are genuinely close. OURS owns the latency axis by orders of magnitude.")

    # ===== 23. Results: distribution =====
    notes(R.render_figure_full(prs, "Results 4/4 — 120-scene distribution",
        R.fig("preview_by_type.png"),
        takeaway="Per-type aggregates over 120 scenes reproduce the same three-way win — not cherry-picked."),
        "Distribution-level confirmation across all 12 types, including the T4/T11 glare-occlusion "
        "stress cases. The benchmark story holds on the full preview set.")

    # ===== 24. Conclusion =====
    notes(R.render_text(prs, "Conclusion", [
        (0, "A **physics-grade digital twin** (optics + Poisson trigger + dead-time) reproduces SPAD glare from first principles."),
        (0, "**OURS**: the first **in-histogram, self-triggering** glare suppressor with **background recall** at **B1-level latency**."),
        (0, "**Three winners**: OURS real-time · B3 accuracy ceiling · B4 mIoU ceiling."),
        (-1, ""),
        (0, "Next phase: **real-hardware validation** across range + **FPGA** implementation."),
    ]), "Close on the contribution: the novelty is hardware-level, in-histogram background recall — "
        "no prior work does glare correction inside the histogram in real time. If asked about "
        "credibility vs hardware: reproduce-not-prove, physics matches literature (walk 1–3 cm, "
        "blooming vs commercial), 2.889 m anchor, full-range bench validation is the next phase.")

    prs.save(OUT)
    print("WROTE", OUT, "·", len(prs.slides._sldIdLst), "slides")


if __name__ == "__main__":
    build_meeting()
