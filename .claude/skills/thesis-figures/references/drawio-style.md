# draw.io 風格庫（v2 — Style S 粗線簡潔風）

> 產生 mxGraphModel XML 時直接套用以下 style 字串。所有座標、寬高必須是 40 的倍數。
> **v2 規格（2026-07-10 大改，仿學長論文）**：粗黑線 2.5–3pt・純白底・**全字 Bold ≥13pt**・彩色虛線群組框分層・**紅=發射 / 藍=接收**・**不用引線**（標籤緊鄰目標）・元素極簡（方塊 ≤10、標籤 ≤6、光線 ≤5）。圖只畫結構骨架，細節寫論文內文。

## 0. 顏色語意（v2 固定，注意與 v1 相反）

| 顏色 | hex | 語意 |
|---|---|---|
| **紅** | `#CC0000` | **發射**（雷射出射 / TX / Transmitter 群組 / 400 MHz 域 / Start 脈衝） |
| **藍** | `#0066CC` | **接收**（回波 / RX / Receiver 群組 / 20 MHz 域 / Stop 脈衝） |
| 綠 | `#009E73` | 100 MHz 域 |
| 黃 | `#E6A700` | 125 MHz 域 |
| 黑 | `#000000` | 訊號/資料線、實體容器框、元件框、字 |

> ⚠️ v1 是「藍出紅回」，v2 **翻轉成「紅出藍回」**。舊圖轉 v2 時務必翻轉光路/脈衝顏色。

## 1. 基本 Style 字串（v2）

```
# 元件方塊（直角白底、2.5pt 框、18pt Bold、短名）
rounded=0;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor=#000000;strokeWidth=2.5;fontFamily=Helvetica;fontSize=18;fontStyle=1;fontColor=#000000;shadow=0;

# 實體容器（PC、FPGA…）：圓角實線黑框 3pt、無填色、標題 22pt Bold 置頂
rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor=none;strokeColor=#000000;strokeWidth=3;fontFamily=Helvetica;fontSize=22;fontStyle=1;fontColor=#000000;verticalAlign=top;spacingTop=8;shadow=0;

# 模組群組框（Tx=紅 / Rx=藍）：彩色虛線圓角框 2.5pt、無填色
rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor=none;strokeColor=#CC0000;strokeWidth=2.5;dashed=1;dashPattern=8 4;fontFamily=Helvetica;fontSize=16;fontStyle=1;fontColor=#CC0000;verticalAlign=top;spacingTop=6;shadow=0;
# （Rx 群組把 #CC0000 換成 #0066CC）

# 時脈域群組框：彩色虛線框 + 半透明淡色填底（頻率標籤同色 15pt Bold）
rounded=1;arcSize=4;whiteSpace=wrap;html=1;fillColor=#CC0000;opacity=10;strokeColor=#CC0000;strokeWidth=2.5;dashed=1;dashPattern=8 4;fontFamily=Helvetica;fontSize=15;fontStyle=1;fontColor=#CC0000;verticalAlign=top;spacingTop=6;shadow=0;
# （400M 紅 #CC0000 / 100M 綠 #009E73 / 125M 黃 #E6A700 / 20M 藍 #0066CC；填色用同色 opacity=10）

# 訊號/資料箭頭（黑 2.5pt、實心大箭頭）
endArrow=block;endFill=1;endSize=12;html=1;strokeColor=#000000;strokeWidth=2.5;fontFamily=Helvetica;fontSize=13;fontStyle=1;edgeStyle=orthogonalEdgeStyle;rounded=0;

# 匯流排（雙向實心大箭頭）
endArrow=block;endFill=1;startArrow=block;startFill=1;endSize=12;startSize=12;html=1;strokeColor=#000000;strokeWidth=2.5;edgeStyle=orthogonalEdgeStyle;

# 主要對外介面（空心大箭頭，每圖 ≤1）
endArrow=block;endFill=0;endSize=16;html=1;strokeColor=#000000;strokeWidth=2.5;

# 光路：發射（紅實線 2.5pt）
endArrow=block;endFill=1;endSize=10;html=1;strokeColor=#CC0000;strokeWidth=2.5;

# 光路：接收/回波（藍實線 2.5pt）
endArrow=block;endFill=1;endSize=10;html=1;strokeColor=#0066CC;strokeWidth=2.5;

# 光路：未掃描（同色虛線）→ 在上面加 dashed=1;dashPattern=8 4;

# 標籤（Bold ≥16pt，緊鄰目標、無引線；重點字 18–20pt）
text;html=1;fontFamily=Helvetica;fontSize=16;fontStyle=1;fontColor=#000000;align=left;
```

`fontStyle=1` = Bold（v2 **全圖 Bold**）。

## 2. 光學元件符號畫法（B 類，v2 用粗線 2.5–3pt）

只在必要時畫符號，能用群組框+方塊表達就別堆符號（v2 重簡潔）。
- **Galvo**：傾斜粗線鏡面 `shape=line;strokeWidth=5;rotation=45;` + 旋轉雙箭頭（2.5pt）。
- **DOE**：直立矩形 3pt + 內部 3–4 條垂直短線（2pt）。
- **SPAD line array**：長條 3pt + 等距分隔線（2pt）。
- **Scene / Target**：直立長條 3pt。
- 光束範圍：半透明同色面（`fillColor=<紅/藍>;opacity=15;strokeColor=none`）。
- **光路一律 紅=出射、藍=回波**；標籤同色 Bold 緊鄰、無引線。

## 3. 版面（v2）

- 骨架優先：一張圖一個重點，方塊 ≤10、標籤 ≤6、光線 ≤5、訊號名 ≤5，留白 ≥30%。
- 分層用**群組框**（實體容器=實線黑框；模組群組=彩色虛線；時脈域=彩色虛線+淡填底），不靠細線分層。
- 標籤直接放在目標旁（框角 / 方塊上緣 / 線中段），**不畫引線**。
- 訊號流由左至右或上至下一致；回授線走外圍直角。

## 4. C 類時序 / 直方圖（v2）

- 座標軸黑 3pt，波形/bar 邊框 2.5pt。軸標籤 14pt Bold。
- 直方圖：bar 白底黑框 2.5pt；**標註 ≤6 個**、字 13–14pt Bold、緊鄰不加引線。
- 顏色標註：紅=發射/Start、藍=接收/Stop、綠=正確、黃/橘=次要；區間用半透明同色填。

## 5. 強制自檢清單（v2 — 每張圖跑，最多 3 輪）

1. 產生 `.drawio` 後匯出 PNG（`--width 2000`，白底非透明）。
2. 逐項檢查：
   - [ ] **全部文字 Bold、≥16pt**（元件 18 / 容器標題 22 / 群組標籤 20 / 頻率 18 / 最小標籤 16）；短名優先（TDC 不寫全稱）；**PNG 縮到 50% 仍清楚可讀**。
   - [ ] 線寬粗且一致：實體容器 3pt / 元件·訊號·群組虛線框·光路 2.5pt（全圖粗線風）。
   - [ ] **顏色語意正確：紅=發射、藍=接收**（光路、Start/Stop、Tx/Rx 群組、400M 紅/20M 藍）。
   - [ ] 分層用群組框：實體容器=實線黑框無填色；模組群組=彩色虛線框無填色；時脈域=彩色虛線框+半透明淡填底，一眼分群。
   - [ ] **標籤緊鄰目標、無引線、無浮空**；每圖標籤 ≤6 個。
   - [ ] 密度上限：方塊 ≤10、光線 ≤5、訊號名 ≤5；留白 ≥30%。
   - [ ] 主要對外介面空心大箭頭 ≤1；其餘實心大箭頭（endSize 大、粗）。
   - [ ] 無陰影、無漸層；元件白底、直角框。
   - [ ] 只畫結構骨架，沒有塞小字細節（細節留論文內文）。
3. 任一項不符 → 修正 → 重匯出 → 重檢。3 輪後仍有問題列給使用者裁決。**未通過不得宣告完成。**

## 6. 匯出

CLI（`C:\Program Files\draw.io\draw.io.exe`；多分頁 `-p` 為 **1-based**）：
- 預覽自檢：`drawio -x -f png -p <N> --width 2000 -o out.png in.drawio`
- 交付 PDF：`drawio -x -f pdf -p <N> --crop -o out.pdf in.drawio`
- 交付 PNG 300DPI：`drawio -x -f png -p <N> -s 3 --crop -o out.png in.drawio`
