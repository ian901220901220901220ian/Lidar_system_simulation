# -*- coding: utf-8 -*-
"""
train_b4.py - Train the B4 mini U-Net glare/veil denoiser (CLAUDE.md 5.5).

Loads the structured dataset (training.dataset split), builds multi-echo inputs + GT depth
targets (training.b4_data), trains the mini U-Net (training.models.MiniUNet) with a masked
L1 depth loss, and reports the val depth RMSE vs the B1 baseline (channel-0 strongest echo)
so we can see the net actually cleans glare. Small + CPU-friendly (100-scene smoke OK).

Usage:
    python -m training.train_b4 --data data/ --epochs 25
"""
import argparse
import os
import numpy as np
import torch
import torch.nn as nn

from config import SYSTEM_CONFIG, PROJECT_ROOT
from training.models import MiniUNet, count_params
from training.b4_data import load_split, K_ECHO

CKPT_DIR = os.path.join(PROJECT_ROOT, "training", "checkpoints")
CKPT_PATH = os.path.join(CKPT_DIR, "b4_unet.pt")


def _masked_l1(pred, target, mask):
    return (torch.abs(pred - target) * mask).sum() / mask.sum().clamp_min(1.0)


def _weighted_masked_l1(pred, target, mask, glare_w=0.0, thr_norm=1.0 / 30.0):
    """Masked L1 that up-weights the (sparse) glare pixels by (1 + glare_w).

    In residual mode only ~1.3% of pixels carry a real correction (|residual|>1m); the other
    ~99% want 0. Plain masked L1 averages over all of them, so the net minimizes loss by
    predicting ~0 everywhere (= B1) and never learns the corrections. Weighting the glare
    pixels (|target| > thr_norm) makes them dominate the gradient. glare_w=0 == _masked_l1.
    """
    w = mask * (1.0 + glare_w * (target.abs() > thr_norm).float())
    return (torch.abs(pred - target) * w).sum() / w.sum().clamp_min(1.0)


def _rmse_m(pred_depth_norm, gt, mask, maxr):
    """Depth RMSE (m) over masked pixels. pred_depth_norm,(B,1,H,W) absolute; gt,(B,H,W)."""
    pred_m = pred_depth_norm[:, 0] * maxr
    m = mask[:, 0] > 0.5
    e = (pred_m - gt)[m]
    return float(torch.sqrt((e ** 2).mean())) if e.numel() else float("nan")


def train(data_dir, epochs=25, batch=8, lr=1e-3, base=24, seed=0, residual=True,
          glare_weight=0.0, verbose=True):
    torch.manual_seed(seed); np.random.seed(seed)
    maxr = SYSTEM_CONFIG['max_range_m']

    Xtr, Ttr, Mtr, Gtr = load_split(data_dir, "train", residual=residual)
    Xva, Tva, Mva, Gva = load_split(data_dir, "val", residual=residual)
    if verbose:
        print(f"train {len(Xtr)} / val {len(Xva)} scenes | input {Xtr.shape[1:]} | "
              f"mode={'residual' if residual else 'absolute'}")

    Xtr, Ttr, Mtr = map(lambda a: torch.from_numpy(a), (Xtr, Ttr, Mtr))
    Xva = torch.from_numpy(Xva); Tva = torch.from_numpy(Tva)
    Mva = torch.from_numpy(Mva); Gva = torch.from_numpy(Gva)

    model = MiniUNet(in_ch=2 * K_ECHO, base=base, out_ch=1, residual=residual)
    if verbose:
        print(f"MiniUNet base={base} params={count_params(model):,}")
    opt = torch.optim.Adam(model.parameters(), lr=lr)

    # residual mode: predicted depth = B1 (channel 0) + residual; absolute: prediction itself
    def to_depth_norm(pred, X):
        return X[:, 0:1] + pred if residual else pred

    # B1 baseline val RMSE (channel-0 strongest-echo depth) for reference
    b1_rmse = _rmse_m(Xva[:, 0:1], Gva, Mva, maxr)

    n = len(Xtr)
    for ep in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(n)
        tot = 0.0
        for i in range(0, n, batch):
            idx = perm[i:i + batch]
            opt.zero_grad()
            pred = model(Xtr[idx])
            loss = _weighted_masked_l1(pred, Ttr[idx], Mtr[idx], glare_weight) if glare_weight \
                else _masked_l1(pred, Ttr[idx], Mtr[idx])
            loss.backward(); opt.step()
            tot += loss.item() * len(idx)
        if verbose and (ep % 5 == 0 or ep == 1 or ep == epochs):
            model.eval()
            with torch.no_grad():
                vpred = model(Xva)
                vl1 = _masked_l1(vpred, Tva, Mva).item()
                vrmse = _rmse_m(to_depth_norm(vpred, Xva), Gva, Mva, maxr)
            print(f"  epoch {ep:3d}  train_L1={tot / n:.4f}  val_L1={vl1:.4f}  "
                  f"val_depth_RMSE={vrmse * 100:5.1f}cm  (B1={b1_rmse * 100:.1f}cm)")

    os.makedirs(CKPT_DIR, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "base": base, "k_echo": K_ECHO,
                "max_range_m": maxr, "residual": residual}, CKPT_PATH)
    if verbose:
        print(f"saved -> {CKPT_PATH}")
        print(f"FINAL: B4 val depth RMSE {vrmse * 100:.1f}cm vs B1 {b1_rmse * 100:.1f}cm "
              f"({'B4 better' if vrmse < b1_rmse else 'no gain'})")
    return model


def main():
    p = argparse.ArgumentParser(description="Train B4 mini U-Net denoiser.")
    p.add_argument("--data", default=os.path.join(PROJECT_ROOT, "data"))
    p.add_argument("--epochs", type=int, default=25)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--base", type=int, default=24)
    p.add_argument("--no-residual", dest="residual", action="store_false",
                   help="regress absolute depth instead of the B1 correction (default: residual)")
    p.add_argument("--glare_weight", type=float, default=0.0,
                   help="up-weight glare pixels in the loss (e.g. 30); 0 = plain masked L1")
    p.set_defaults(residual=True)
    args = p.parse_args()
    train(args.data, epochs=args.epochs, batch=args.batch, lr=args.lr, base=args.base,
          residual=args.residual, glare_weight=args.glare_weight)


if __name__ == "__main__":
    main()
