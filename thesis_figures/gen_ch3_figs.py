# -*- coding: utf-8 -*-
"""Chapter-3 thesis figures (3.1 system architecture, 3.2 FPGA multi-clock-domain),
redrawn after 學長 圖3.1 (image10) and 圖3.11 (image20), updated to our platform.
Output: single multi-page C:\\Users\\ian09\\Desktop\\論文圖.drawio
Style: thesis engineering style, light-dark() locked so draw.io dark theme won't invert.
Color is intentional here (Tx=red / Rx=blue ; clock domains red/green/yellow/blue),
mirroring 學長's figures.
"""
import html, os

OUT = r"C:\Users\ian09\Desktop\論文圖.drawio"

def LD(hex_):                       # lock a color across draw.io light/dark themes
    return f"light-dark({hex_},{hex_})"

WH, BK = LD("#FFFFFF"), LD("#000000")
RED   = LD("#E8000D")               # transmitter / 400 MHz
BLU   = LD("#1565C0")               # receiver / 20 MHz
GRN   = LD("#2E9E2E")               # 100 MHz
YEL   = LD("#E08A00")               # 125 MHz
F_RED, F_GRN, F_YEL, F_BLU = LD("#F8C6CB"), LD("#CFEFD0"), LD("#FBE6BF"), LD("#CDE3F7")

def box(stroke=BK, fill=WH, fs=16):
    return (f"rounded=0;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};"
            f"strokeWidth=3;fontFamily=Helvetica;fontSize={fs};fontStyle=1;fontColor={stroke};shadow=0;")
def group(stroke=BK, fs=22):
    return (f"rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor=none;strokeColor={stroke};"
            f"strokeWidth=3;fontFamily=Helvetica;fontSize={fs};fontStyle=1;fontColor={stroke};"
            f"verticalAlign=top;shadow=0;")
def dgroup(stroke, fill, fs=18):     # dashed translucent clock-domain region
    return (f"rounded=1;arcSize=6;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};"
            f"strokeWidth=3;dashed=1;dashPattern=8 6;opacity=55;fontFamily=Helvetica;"
            f"fontSize={fs};fontStyle=1;fontColor={stroke};verticalAlign=top;shadow=0;")
def txt(color=BK, size=16, align="center", bold=True):
    return (f"text;html=1;whiteSpace=wrap;align={align};verticalAlign=middle;strokeColor=none;"
            f"fillColor=none;fontFamily=Helvetica;fontSize={size};fontStyle={'1' if bold else '0'};fontColor={color};")
def arr(color=BK, w=3, start=False, beam=False):
    s = (f"endArrow=classic;html=1;strokeColor={color};strokeWidth={w};"
         f"fontFamily=Helvetica;fontSize=16;fontStyle=1;fontColor={color};")
    if start: s += "startArrow=classic;"
    if beam:  s += "endArrow=none;opacity=70;"
    return s

cells = []
def vtx(cid, x, y, w, h, val, style):
    cells.append(f'<mxCell id="{cid}" value="{html.escape(val)}" style="{style}" vertex="1" parent="1">'
                 f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
def edge(cid, x1, y1, x2, y2, style, val=""):
    cells.append(f'<mxCell id="{cid}" value="{html.escape(val)}" style="{style}" edge="1" parent="1">'
                 f'<mxGeometry relative="1" as="geometry"><mxPoint x="{x1}" y="{y1}" as="sourcePoint"/>'
                 f'<mxPoint x="{x2}" y="{y2}" as="targetPoint"/></mxGeometry></mxCell>')
pages = []
def flush(pid, name, w, h):
    pages.append(f'<diagram id="{pid}" name="{html.escape(name)}">'
                 f'<mxGraphModel dx="1400" dy="850" grid="0" gridSize="10" guides="1" tooltips="1" '
                 f'connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{w}" pageHeight="{h}" '
                 f'background="{WH}" math="0" shadow="0"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
                 f'{"".join(cells)}</root></mxGraphModel></diagram>')
    cells.clear()

# =====================================================================
# 圖 3-1  System architecture (after 學長 圖3.1, updated to our platform)
# =====================================================================
# --- Transmitter group (red) ---
vtx("g_tx", 40, 60, 900, 300, "Transmitter", group(RED, 22))
vtx("tx_drv",   90, 120, 160, 72, "Driver", box(RED))
vtx("tx_laser",300, 120, 180, 72, "Pulsed Laser\n(940 nm)", box(RED))
vtx("tx_doe",  530, 120, 110, 72, "DOE", box(RED))
vtx("tx_galvo",690, 120, 220, 72, "Galvo scan\n(Thorlabs GVS002)", box(RED, fs=15))
vtx("tx_dac",  300, 250, 180, 72, "DAC\n(EVAL-AD5764)", box(RED, fs=15))
edge("e_drv_l", 250, 156, 300, 156, arr(RED))
edge("e_l_doe", 480, 156, 530, 156, arr(RED))
edge("e_doe_g", 640, 156, 690, 156, arr(RED))
edge("e_dac_g", 480, 286, 770, 200, arr(RED))
# --- FPGA / PC (black) ---
vtx("fpga", 90, 410, 520, 92, "FPGA  (AMD Kintex-7 KC705)", box(BK))
vtx("pc",  700, 410, 240, 92, "PC  (MATLAB)", box(BK))
edge("e_fpga_pc", 610, 456, 700, 456, arr(BK), "Ethernet")
edge("e_fpga_drv", 170, 410, 170, 192, arr(RED))     # FPGA -> Driver
edge("e_fpga_dac", 390, 410, 390, 322, arr(RED))     # FPGA -> DAC
edge("e_spad_fpga",405, 560, 405, 502, arr(BLU))     # SPAD -> FPGA
# --- Receiver group (blue) ---
vtx("g_rx", 40, 560, 900, 190, "Receiver", group(BLU, 22))
vtx("rx_pwr",  90, 612, 160, 72, "Power board", box(BLU))
vtx("rx_spad",320, 612, 200, 72, "SPAD array\n(32x32)", box(BLU, fs=15))
vtx("rx_lens",600, 612, 110, 72, "Lens", box(BLU))
vtx("rx_filt",740, 612, 180, 72, "Bandpass filter\n(Edmund 940 nm)", box(BLU, fs=14))
edge("e_pwr_spad", 250, 648, 320, 648, arr(BLU))
edge("e_lens_spad",600, 648, 520, 648, arr(BLU))
edge("e_filt_lens",740, 648, 710, 648, arr(BLU))
# --- Target plane + beams ---
vtx("tgt", 1090, 210, 130, 320, "", box(BK))
vtx("tgt_lab", 1075, 170, 160, 30, "Target", txt(BK, 18))
for k, yy in enumerate([300, 330, 360]):              # red laser line-scan marks
    edge(f"tgt_l{k}", 1100, yy, 1210, yy, arr(RED, 3, beam=True))
edge("beam_out1", 910, 150, 1090, 290, arr(RED, 4, beam=True))   # Galvo -> Target
edge("beam_out2", 910, 175, 1090, 320, arr(RED, 4, beam=True))
edge("beam_in1", 1090, 430, 915, 645, arr(BLU, 4, beam=True))    # Target -> filter
edge("beam_in2", 1090, 460, 915, 660, arr(BLU, 4, beam=True))
flush("fig3-1", "圖 3-1 System Architecture", 1300, 800)

# =====================================================================
# 圖 3-2  FPGA multi-clock-domain block diagram (after 學長 圖3.11)
# =====================================================================
vtx("fpga_box", 90, 50, 1340, 730, "FPGA", group(BK, 24))
# clock-domain regions (added first => behind the blocks)
vtx("cd_100", 130, 120, 660, 620, "", dgroup(GRN, F_GRN))
vtx("cd_125", 470, 120, 900, 360, "", dgroup(YEL, F_YEL))
vtx("cd_20",  760, 540, 600, 200, "", dgroup(BLU, F_BLU))
vtx("cd_400", 190, 120, 250, 360, "", dgroup(RED, F_RED))
vtx("cd_400_l", 230, 132, 180, 28, "400 MHz", txt(RED, 18))
vtx("cd_100_l", 220, 700, 180, 28, "100 MHz", txt(GRN, 18))
vtx("cd_125_l", 860, 132, 180, 28, "125 MHz", txt(YEL, 18))
vtx("cd_20_l",  980, 700, 180, 28, "20 MHz",  txt(BLU, 18))
# blocks
vtx("b_sync", 210, 170, 220, 90, "Synchronizer", box())
vtx("b_tdc",  240, 380, 160, 90, "TDC", box())
vtx("b_pc",   180, 600, 210, 90, "Photon\nCounter", box())
vtx("b_fifo", 510, 380, 150, 90, "FIFO", box())
vtx("b_dp",   510, 600, 250, 90, "Data Processing", box())
vtx("b_axi",  800, 170, 270, 90, "AXI Interconnect", box())
vtx("b_udp",  800, 380, 210, 90, "UDP IP", box())
vtx("b_mig", 1110, 170, 270, 90, "Memory Interface\nGenerator", box(BK, fs=15))
vtx("b_eth", 1110, 380, 270, 90, "Ethernet MAC", box())
vtx("b_trk",  860, 600, 270, 90, "Tracking IP", box())
# external ports
vtx("p_stop", 10, 195, 80, 30, "Stop", txt(BK, 17))
vtx("p_ddr3",1462, 195, 150, 30, "DDR3", txt(BK, 17, align="left"))
vtx("p_phy", 1462, 405, 150, 30, "PHY", txt(BK, 17, align="left"))
vtx("p_pos", 1462, 600, 150, 50, "Position\n& Row", txt(BK, 16, align="left"))
edge("x_stop", 90, 210, 210, 210, arr(BK))                 # Stop -> Sync
edge("x_ddr3",1380, 210, 1455, 210, arr(BK, 3, start=True)) # MIG <-> DDR3
edge("x_phy", 1380, 420, 1455, 420, arr(BK, 3, start=True)) # Eth <-> PHY
edge("x_pos", 1130, 645, 1455, 645, arr(BK))               # Tracking -> Pos&Row
# internal arrows
edge("i1", 320, 260, 320, 380, arr(BK))                    # Sync -> TDC
edge("i2", 260, 260, 260, 600, arr(BK))                    # Sync -> Photon Counter
edge("i3", 510, 425, 400, 425, arr(BK))                    # FIFO -> TDC
edge("i4", 390, 645, 510, 645, arr(BK))                    # Photon Counter -> Data Proc
edge("i5", 580, 600, 580, 470, arr(BK))                    # Data Proc -> FIFO
edge("i6", 640, 380, 820, 260, arr(BK))                    # FIFO -> AXI
edge("i7",1070, 215, 1110, 215, arr(BK, 3, start=True))    # AXI <-> MIG
edge("i8", 910, 260, 910, 380, arr(BK, 3, start=True))     # AXI <-> UDP
edge("i9",1010, 425, 1110, 425, arr(BK, 3, start=True))    # UDP <-> Eth
edge("i10",760, 645, 860, 645, arr(BK, 3, start=True))     # Data Proc <-> Tracking
flush("fig3-2", "圖 3-2 FPGA Multi-Clock-Domain", 1630, 820)

# =====================================================================
xml = '<mxfile host="Electron" pages="2">' + "".join(pages) + "</mxfile>"
with open(OUT, "w", encoding="utf-8") as f:
    f.write(xml)
print("WROTE", OUT, len(xml), "bytes")
SCR = os.path.dirname(os.path.abspath(__file__))
for i, pg in enumerate(pages):
    with open(os.path.join(SCR, f"ch3_page{i}.drawio"), "w", encoding="utf-8") as f:
        f.write(f'<mxfile host="Electron" pages="1">{pg}</mxfile>')
print("wrote", len(pages), "preview pages to", SCR)
