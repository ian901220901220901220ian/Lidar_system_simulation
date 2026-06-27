# -*- coding: utf-8 -*-
"""Generate Chapter-2 thesis figures (2.2-2.5) as a single multi-page .drawio file.
Style: white bg, thick black frames, Helvetica bold, no shadow. Color only on
timing/signal charts (blue/red) per the user's per-figure spec.
"""
import html

OUT = r"C:\Users\ian09\Desktop\論文圖_第二章.drawio"

# ---- theme-robust black/white (force same look in draw.io light & dark themes) ----
WH = "light-dark(#FFFFFF,#FFFFFF)"   # always white
BK = "light-dark(#000000,#000000)"   # always black
BGD = "light-dark(#FFFFFF,#FFFFFF)"  # page background

# ---- style strings ----
BOX   = f"rounded=0;whiteSpace=wrap;html=1;fillColor={WH};strokeColor={BK};strokeWidth=3;fontFamily=Helvetica;fontSize=16;fontStyle=1;fontColor={BK};shadow=0;"
GROUP = f"rounded=1;arcSize=6;whiteSpace=wrap;html=1;fillColor={WH};strokeColor={BK};strokeWidth=3;fontFamily=Helvetica;fontSize=22;fontStyle=1;fontColor={BK};verticalAlign=top;shadow=0;"
BAR   = f"rounded=0;whiteSpace=wrap;html=1;fillColor={WH};strokeColor={BK};strokeWidth=2;shadow=0;"
BLU = "light-dark(#0066FF,#0066FF)"   # outgoing beam / ideal-echo accent
RED = "light-dark(#E60000,#E60000)"   # return beam / measured / ghost accent
GRY = "light-dark(#E6E6E6,#E6E6E6)"   # dead-time shading
BAR_DASH_BLUE = f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeColor={BLU};strokeWidth=2;dashed=1;dashPattern=6 4;shadow=0;"
SHADE = f"rounded=0;whiteSpace=wrap;html=1;fillColor={GRY};strokeColor=none;opacity=70;shadow=0;"

def TXT(size=16, color=BK, align="center", vert=False, bold=True):
    s = (f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=middle;"
         f"strokeColor=none;fillColor=none;fontFamily=Helvetica;fontSize={size};"
         f"fontStyle={'1' if bold else '0'};fontColor={color};")
    if vert:
        s += "horizontal=0;"
    return s

AXIS = f"endArrow=classic;html=1;strokeColor={BK};strokeWidth=3;"
def DASHLINE(color=BK):
    return f"endArrow=none;html=1;strokeColor={color};strokeWidth=2;dashed=1;dashPattern=6 6;"
def SOLIDLINE(color=BK, w=3):
    return f"endArrow=none;html=1;strokeColor={color};strokeWidth={w};"
def ARROW(color=BK, w=3, start=False):
    s = f"endArrow=classic;html=1;strokeColor={color};strokeWidth={w};fontFamily=Helvetica;fontSize=16;fontStyle=1;fontColor={color};"
    if start:
        s += "startArrow=classic;"
    return s
RAY_OUT = f"endArrow=none;html=1;strokeColor={BLU};strokeWidth=2;"
RAY_OUT_A = f"endArrow=classic;html=1;strokeColor={BLU};strokeWidth=2;"
RAY_IN  = f"endArrow=classic;html=1;strokeColor={RED};strokeWidth=2;"

cells = []
def vtx(cid, x, y, w, h, val, style):
    cells.append(
        f'<mxCell id="{cid}" value="{html.escape(val)}" style="{style}" vertex="1" parent="1">'
        f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')

def line(cid, x1, y1, x2, y2, style, val=""):
    cells.append(
        f'<mxCell id="{cid}" value="{html.escape(val)}" style="{style}" edge="1" parent="1">'
        f'<mxGeometry relative="1" as="geometry">'
        f'<mxPoint x="{x1}" y="{y1}" as="sourcePoint"/>'
        f'<mxPoint x="{x2}" y="{y2}" as="targetPoint"/></mxGeometry></mxCell>')

pages = []
def flush(pid, name, w, h):
    body = "\n".join(cells)
    pages.append(
        f'<diagram id="{pid}" name="{html.escape(name)}">'
        f'<mxGraphModel dx="1200" dy="800" grid="0" gridSize="10" guides="1" tooltips="1" '
        f'connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{w}" pageHeight="{h}" '
        f'background="{BGD}" math="0" shadow="0"><root>'
        f'<mxCell id="0"/><mxCell id="1" parent="0"/>'
        f'{body}</root></mxGraphModel></diagram>')
    cells.clear()

# =====================================================================
# 圖 2-2  Photon-Count Histogram: Max Count vs CoM
# =====================================================================
def bars_hist(prefix, x0, base, slot, bw, heights, style=BAR, dashstyle=None, dashset=None):
    for i, h in enumerate(heights):
        st = style
        if dashset and i in dashset:
            st = dashstyle
        if h <= 0:
            continue
        vtx(f"{prefix}b{i}", x0 + i*slot, base - h, bw, h, "", st)

base = 520
x0 = 150
slot = 34
bw = 24
H = [30,22,36,20,32,26,40,24,64,150,250,330,280,180,90,40,30,24,36,26,34,22]
bars_hist("p22", x0, base, slot, bw, H)
# axes
line("p22_xax", 120, base, 930, base, AXIS)
line("p22_yax", 120, base, 120, 90, AXIS)
vtx("p22_xlab", 430, base+12, 300, 26, "Time bin  (→ distance)", TXT(16))
vtx("p22_ylab", 40, 260, 30, 160, "Photon count", TXT(16, vert=True))
peak_cx = x0 + 11*slot + bw//2
peak_top = base - 330
# True echo label (topmost, centered over peak)
vtx("p22_trlab", peak_cx-90, 58, 180, 26, "True echo", TXT(16))
# CoM window bracket over bins 9..13
wl = x0 + 9*slot                # left of bin9
wr = x0 + 13*slot + bw          # right of bin13
braceY = 132
line("p22_brace", wl, braceY, wr, braceY, SOLIDLINE(BK, 3))
line("p22_bl", wl, braceY, wl, braceY+20, SOLIDLINE(BK, 3))
line("p22_br", wr, braceY, wr, braceY+20, SOLIDLINE(BK, 3))
vtx("p22_wlab", wl-20, braceY-32, wr-wl+40, 26, "CoM window (w)", TXT(16))
# Max Count arrow -> bin11 top
vtx("p22_mclab", 700, peak_top-6, 150, 28, "Max Count", TXT(16))
line("p22_mcarr", 700, peak_top+8, peak_cx+14, peak_top+2, ARROW(BK, 3))
# Background floor label + arrow
vtx("p22_bglab", 720, base-70, 190, 26, "Background floor", TXT(16))
line("p22_bgarr", 720, base-58, 880, base-12, ARROW(BK, 3))
# CoM (sub-bin) dashed line at centroid ~ bin 11.24 ; label to its right at mid-height
cen = 11.24
com_x = int(x0 + cen*slot + bw/2)
line("p22_comline", com_x, base, com_x, braceY+24, DASHLINE(BK))
vtx("p22_comlab", com_x+16, 280, 210, 26, "← CoM (sub-bin)", TXT(16, align="left"))
flush("fig2-2", "圖 2-2 Max Count vs CoM", 1000, 640)

# =====================================================================
# 圖 2-3  1D Line-Scan LiDAR Architecture
# =====================================================================
# optical row
vtx("p23_laser", 40, 150, 150, 64, "Pulsed Laser", BOX)
vtx("p23_doe", 230, 155, 90, 54, "DOE", BOX)
vtx("p23_galvo", 440, 120, 130, 120, "Galvo\n(1-axis)", BOX)
# scene plane (tall wall)
vtx("p23_scene", 860, 60, 40, 420, "", BOX)
vtx("p23_scenelab", 820, 20, 130, 30, "Scene plane", TXT(16))
# laser -> DOE (blue beam)
line("p23_l2d", 190, 182, 230, 182, RAY_OUT_A)
# DOE fan-out -> galvo height span (diverging blue lines)
doe_tip = (320, 182)
for k, yy in enumerate([130, 165, 200, 235]):
    line(f"p23_fan{k}", doe_tip[0], doe_tip[1], 440, yy, RAY_OUT)
# Galvo -> scene : vertical line beam (blue fan to different heights)
gv = (570, 180)
for k, yy in enumerate([90, 160, 230, 300, 370, 450]):
    line(f"p23_lb{k}", gv[0], gv[1], 860, yy, RAY_OUT)
vtx("p23_lbeam_lab", 690, 250, 150, 26, "Line beam", TXT(16, color=BLU))
# Scan direction double arrow (vertical) near galvo
line("p23_scan", 620, 110, 620, 250, ARROW(BK, 3, start=True), "")
vtx("p23_scanlab", 628, 150, 130, 50, "Scan\ndirection", TXT(16))
# return red rays scene -> SPAD line array
spad_pt = (560, 470)
for k, yy in enumerate([120, 200, 280, 360, 440]):
    line(f"p23_ret{k}", 860, yy, spad_pt[0], spad_pt[1], RAY_IN)
# electronic row
vtx("p23_spad", 390, 470, 180, 70, "SPAD line array", BOX)
vtx("p23_tdc", 230, 480, 110, 54, "TDC", BOX)
vtx("p23_hist", 40, 478, 140, 60, "Histogram", BOX)
line("p23_s2t", 390, 505, 340, 505, ARROW(BK, 3))
line("p23_t2h", 230, 507, 180, 507, ARROW(BK, 3))
flush("fig2-3", "圖 2-3 1D Line-Scan Architecture", 1000, 600)

# =====================================================================
# 圖 2-4  Pile-up & Range Walk
# =====================================================================
base = 520
x0 = 150
slot = 36
bw = 26
# ideal (dashed blue, symmetric) centered bin 12
ideal = {10:60, 11:160, 12:240, 13:160, 14:60}
# measured (solid, shifted earlier, saturated rising edge) peak bin 10
meas  = {8:95, 9:205, 10:250, 11:175, 12:100, 13:55}
# dead-time shaded region (bins 11..14)
vtx("p24_dead", x0 + 11*slot, base-300, int(3.4*slot), 300, "", SHADE)
# measured bars
for i, h in meas.items():
    vtx(f"p24_m{i}", x0+i*slot, base-h, bw, h, "", BAR)
# ideal dashed bars
for i, h in ideal.items():
    vtx(f"p24_i{i}", x0+i*slot, base-h, bw, h, "", BAR_DASH_BLUE)
# axes
line("p24_xax", 120, base, 770, base, AXIS)
line("p24_yax", 120, base, 120, 120, AXIS)
vtx("p24_xlab", 330, base+12, 300, 26, "Time bin  (→ distance)", TXT(16))
vtx("p24_ylab", 40, 280, 30, 160, "Photon count", TXT(16, vert=True))
# true distance (blue dashed) at bin12 center ; measured distance (red solid) at bin10
true_x = int(x0 + 12*slot + bw/2)
meas_x = int(x0 + 10*slot + bw/2)
line("p24_truel", true_x, base, true_x, 150, DASHLINE(BLU))
line("p24_measl", meas_x, base, meas_x, 150, SOLIDLINE(RED, 3))
vtx("p24_truelab", true_x-70, 120, 200, 26, "True distance", TXT(15, color=BLU))
vtx("p24_measlab", meas_x-130, 120, 130, 26, "Measured distance", TXT(15, color=RED))
# range walk arrow between the two lines
rwY = 250
line("p24_rw", meas_x, rwY, true_x, rwY, ARROW(RED, 3, start=True))
vtx("p24_rwlab", (meas_x+true_x)//2-90, rwY-34, 180, 26, "Range walk Δ", TXT(16, color=RED))
# echo labels
vtx("p24_ideallab", true_x-30, base-285, 200, 26, "Ideal echo", TXT(15, color=BLU))
vtx("p24_pulab", x0+8*slot-150, base-260, 150, 40, "Measured\n(pile-up)", TXT(15, color=RED))
vtx("p24_deadlab", x0 + 11*slot-10, base-330, 200, 26, "Dead-time (masked bins)", TXT(14))
flush("fig2-4", "圖 2-4 Pile-up & Range Walk", 870, 640)

# =====================================================================
# 圖 2-5  Multi-Echo & Mixed-Pixel Ghost
# =====================================================================
# left panel group
vtx("p25_gL", 40, 80, 560, 430, "(a) Pixel beam footprint", GROUP)
# right panel group
vtx("p25_gR", 640, 80, 620, 430, "(b) Multi-echo histogram", GROUP)
# ---- left: geometry ----
vtx("p25_pix", 70, 280, 84, 54, "Pixel", BOX)
# beam cone (two diverging black lines)
line("p25_cone_t", 154, 300, 470, 175, SOLIDLINE(BK, 2))
line("p25_cone_b", 154, 312, 470, 455, SOLIDLINE(BK, 2))
vtx("p25_conelab", 200, 320, 180, 24, "beam footprint", TXT(14))
# foreground (near) box, upper, intercepts top of cone
vtx("p25_fg", 300, 150, 130, 72, "Foreground\n(near)", BOX)
# background (far) wall, lower-right
vtx("p25_bg", 520, 120, 30, 360, "", BOX)
vtx("p25_bglab", 470, 86, 130, 26, "Background (far)", TXT(14))
# near/far returns hint arrows
line("p25_nf", 360, 222, 360, 280, ARROW(BK, 2, start=True))
vtx("p25_nflab", 364, 232, 150, 24, "two surfaces", TXT(13))
# ---- right: histogram ----
rb = 460        # baseline
rx0 = 700
rslot = 30
rbw = 22
echo = {3:50, 4:120, 5:240, 6:140, 7:50, 11:30, 12:60, 13:95, 14:55, 15:25}
floorbins = {0:18,1:14,2:20,8:16,9:12,10:18,16:14,17:20,18:14}
for i, h in {**floorbins, **echo}.items():
    vtx(f"p25_h{i}", rx0+i*rslot, rb-h, rbw, h, "", BAR)
line("p25_xax", rx0-20, rb, rx0+19*rslot, rb, AXIS)
line("p25_yax", rx0-20, rb, rx0-20, 150, AXIS)
vtx("p25_xlab", rx0+120, rb+10, 260, 24, "Time bin  (→ distance)", TXT(15))
# echo labels
e1x = rx0 + 5*rslot + rbw//2
e2x = rx0 + 13*rslot + rbw//2
vtx("p25_e1lab", e1x-90, rb-275, 180, 24, "Echo 1 (foreground)", TXT(14))
vtx("p25_e2lab", e2x-90, rb-135, 180, 24, "Echo 2 (background)", TXT(14))
# Nf >> Nb
vtx("p25_nlab", e1x-30, rb-230, 160, 24, "N_f ≫ N_b", TXT(15))
# ghost CoM line (red) at weighted centroid ~ bin 7.1
ghost = 7.1
gx = int(rx0 + ghost*rslot + rbw/2)
line("p25_ghost", gx, rb, gx, 175, DASHLINE(RED))
vtx("p25_glab", gx-95, 150, 250, 40, "CoM →\nmixed-pixel ghost", TXT(14, color=RED))
flush("fig2-5", "圖 2-5 Multi-Echo & Mixed-Pixel", 1300, 560)

# =====================================================================
xml = '<mxfile host="Electron" pages="4">' + "".join(pages) + "</mxfile>"
with open(OUT, "w", encoding="utf-8") as f:
    f.write(xml)
print("WROTE", OUT, len(xml), "bytes")

# also dump each page as a standalone single-page file for preview rendering
import os
SCR = os.path.dirname(os.path.abspath(__file__))
for i, pg in enumerate(pages):
    one = f'<mxfile host="Electron" pages="1">{pg}</mxfile>'
    with open(os.path.join(SCR, f"page{i}.drawio"), "w", encoding="utf-8") as f:
        f.write(one)
print("wrote", len(pages), "preview pages")
