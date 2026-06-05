# colab/ — B4 mini U-Net 訓練包(Colab 用)

把這個 `colab/` 資料夾整包丟上 Google Colab,就能訓練 **B4 = mini U-Net 眩光去噪器**
(residual 版),訓練完把權重下載回 local 端跑完整 benchmark。

## 這個資料夾裝了什麼

```
colab/
├── b4_train_colab.ipynb     # 主 notebook(訓練 + 可視化 + 推論對比)
├── README.md
├── config.py                # 全域參數(repo 的快照)
├── algorithms/              # B1 / B2 / OURS / B4 + base(推論用;不含 B3)
│   ├── base.py  b1_strongest.py  b2_oscfar.py  ours.py  b4_unet.py
├── training/                # B4 訓練 pipeline
│   ├── models.py            # MiniUNet(residual 支援)
│   ├── b4_data.py           # histogram → 多重回波輸入 + residual target
│   ├── train_b4.py          # 訓練 helper(_masked_l1 / _rmse_m / CKPT_PATH)
│   ├── dataset.py           # iter_split / load_split(simulator 改成 lazy import)
│   └── checkpoints/         # 訓練輸出 b4_unet.pt(下載回 local)
└── data/                    # ★ 你要自己放資料集(見下)
```

> **沒有 simulator/**:這個包只做「載入既有資料集 → 訓練 → 推論」,不重跑前向模型,
> 所以不需要 simulator。B3(UDF)需要 `simulator.geometry`,因此 **B3 不在這裡**,
> 留在 local 端跑完整 5 演算法 benchmark。

## 資料集從哪來

資料集在 **local 端**產生(需要 simulator),再上傳 Colab:

```bash
# local(repo 根目錄)
python -m training.dataset --num_scenes 7000 --split 0.714286 0.142857 0.142857 --viz
```

會在 `data/` 產生 11 類子資料夾 + `manifest.json`(train/val/test ≈ 5000/1000/1000)。
把整個 `data/` 上傳到 Colab(壓成 zip 上傳解壓,或放 Google Drive 後掛載)。

## 在 Colab 上怎麼跑

1. 上傳整個 `colab/` 資料夾到 Colab(或放 Drive)。把 `data/`(資料集)放進 `colab/data/`,
   或改 notebook 裡的 `DATA_DIR` 指到你的 Drive 路徑。
2. Runtime → Change runtime type → **GPU (T4)**。
3. 開 `b4_train_colab.ipynb`,從上到下執行:
   - **Cell 0(環境)**:會自動找含 `config.py` 的資料夾設成 `BASE_DIR`;找不到就設環境變數
     `LIDAR_COLAB_DIR` 或手動改。
   - **Cell 2(資料)**:第一次會把 5000+ 場景轉成 6-channel 多重回波輸入並 **快取**
     (`data/_b4cache/`),之後秒載。要快速 smoke 可把 `TRAIN_LIMIT` 設小。
   - **Cell 4(訓練)**:預設 `EPOCHS=60, BATCH=16`;保留 val RMSE 最佳權重。
   - **Cell 6(存權重)**:存成 `training/checkpoints/b4_unet.pt` 並觸發下載。
4. 下載 `b4_unet.pt`。

## 取回 local 端 inference

把下載的 `b4_unet.pt` 放到 **repo 的** `training/checkpoints/b4_unet.pt`,然後:

```bash
python -m evaluation.runner --all          # 5 演算法 benchmark(含 B4)
python -m evaluation.report --with-plots   # 重生圖表(注意別開著 results/*.csv)
```

`algorithms/b4_unet.py` 會自動讀 checkpoint 的 `residual` 旗標,用 `depth = B1 + residual` 重建。

## residual 模式(重點)

B4 不直接回歸絕對深度,而是預測「對 B1 strongest-echo 的修正量」:

```
final_depth = b1_depth + residual          # 背景/乾淨像素 residual ≈ 0
```

好處:網路只學稀疏的眩光修正,不會把整片背景重畫抹糊、ghost count 爆高
(絕對回歸模式的主要缺點)。輸出層在 residual 模式用 **tanh**(修正量 ∈ [-1,1] → ×max_range)。

## 與 repo 的關係(注意)

這裡的 `config.py` / `algorithms/` / `training/` 是 repo 對應檔案的**快照**,給 Colab 自帶用。
訓練用的 `MiniUNet` 定義必須與 local `training/models.py` 一致(權重才載得回去)——
**若改了 model 結構,記得兩邊同步**(把 repo 的檔案重新複製過來)。
