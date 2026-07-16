# 模擬數據圖規範（matplotlib）

適用：LiDAR 模擬平台的所有量化結果圖——多重回波波形、ToF 直方圖、眩光偵測 ROC/混淆矩陣、濾波前後點雲/波形比較、誤差 vs 距離曲線、數位孿生 vs 實測對照。

## 1. 環境

```bash
pip install matplotlib numpy scipy scienceplots
```

## 2. 全域樣式模板（每個繪圖 script 開頭必用）

```python
import matplotlib.pyplot as plt
import scienceplots  # noqa: F401

plt.style.use(['science', 'ieee'])
plt.rcParams.update({
    'figure.dpi': 150,
    'savefig.dpi': 600,
    'font.size': 9,            # 與論文 10pt 內文協調
    'axes.labelsize': 9,
    'legend.fontsize': 8,
    'xtick.labelsize': 8,
    'ytick.labelsize': 8,
    'lines.linewidth': 1.2,
    'axes.grid': True,
    'grid.alpha': 0.3,
})

# Okabe-Ito 色盲安全色盤（固定語意）
C = {
    'raw':      '#0072B2',  # 藍：原始訊號/量測
    'filtered': '#009E73',  # 綠：濾波後/處理後
    'glare':    '#D55E00',  # 橘紅：眩光/干擾/錯誤
    'truth':    '#000000',  # 黑：ground truth/理論值
    'aux':      '#CC79A7',  # 粉紫：輔助比較
}
```

## 3. 尺寸規則

| 用途 | figsize (inch) |
|---|---|
| 單欄圖（論文正文預設） | `(3.5, 2.4)` |
| 全頁寬圖 | `(7.0, 3.0)` |
| 2×1 子圖比較（濾波前/後） | `(3.5, 4.2)`，共用 x 軸 `sharex=True` |
| 直方圖 + 波形疊圖 | `(3.5, 2.6)` |

## 4. 內容規則

1. **圖內不放標題**——標題寫在論文圖說（caption）裡；圖內只有軸標籤、圖例、必要註記。
2. 軸標籤含單位：`Time (ns)`、`Distance (m)`、`Photon count`、`Intensity (a.u.)`。
3. ground truth 一律黑色虛線 `'--'`；量測/模擬用實線；同一語意在全論文用同一顏色（見色盤 C）。
4. 濾波前後比較固定版式：上下子圖 + 共用 x 軸 + 標注 (a)(b)；或同圖疊線（raw 淡化 `alpha=0.45`、filtered 實色）。
5. 重要事件（真實回波、眩光峰）用 `annotate` 細箭頭標注，字 8pt。
6. 圖例放不遮資料處；超過 4 條線改用直接標線（在線尾標文字）。
7. 直方圖 bin 邊線 `edgecolor='black', linewidth=0.4`，避免糊成色塊。

## 5. 輸出與可重現性

```python
fig.savefig('figures/fig4-2_multi_echo_waveform.pdf')   # 論文用（向量）
fig.savefig('figures/fig4-2_multi_echo_waveform.png')   # 自檢/預覽用
```

- 每張圖一個獨立 script：`plots/fig4-2_multi_echo_waveform.py`，資料路徑用 argparse 或頂部常數，**改資料重跑即可再生圖**。
- 亂數一律 `np.random.default_rng(42)` 固定種子。
- 存檔後執行自檢：讀 PNG 檢查（1）標籤/圖例是否遮擋資料（2）刻度是否過密（3）線條是否可在灰階列印下區分（依靠線型不只靠顏色：`'-', '--', '-.', ':'` 搭配使用）。

## 6. 常用圖模板索引

- 多重回波波形 + 偵測門檻線：`axhline` 灰虛線 + 門檻標籤
- ToF 直方圖 + 高斯擬合疊線：bar + plot，擬合線用 truth 黑
- ROC / PR 曲線：正方形圖 `figsize=(2.8, 2.8)`，對角參考線灰虛線
- 誤差 vs 距離：誤差棒 `errorbar(capsize=2)` 或填色帶 `fill_between(alpha=0.2)`
- 數位孿生 vs 實測：散點 + `y=x` 參考線 + R²/RMSE 文字框（`bbox=dict(fc='white', ec='black', lw=0.5)`）
