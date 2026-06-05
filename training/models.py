# -*- coding: utf-8 -*-
"""
models.py - B4 mini U-Net (grid denoiser) for glare/veil cleanup (CLAUDE.md 5.5).

A small 3-level U-Net (NOT PointNet): the data is a 128x128 grid (line-scan array), so an
image CNN exploits the spatial neighbourhood (is this near pixel a glare halo or a real
object? -> look at the surrounding background), which a point-set network discards. Input
is the MULTI-ECHO channel stack (top-K (depth, intensity) maps) so the net can see the
background 2nd peak that B1's single depth collapsed away. Output is a cleaned depth map.

Tiny on purpose (~0.5M params, base=24): the scenes are simple and 128x128 is low-res, so
it trains in minutes on CPU.
"""
import torch
import torch.nn as nn


class _DoubleConv(nn.Module):
    def __init__(self, ci, co):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(ci, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True),
            nn.Conv2d(co, co, 3, padding=1), nn.BatchNorm2d(co), nn.ReLU(inplace=True),
        )

    def forward(self, x):
        return self.net(x)


class MiniUNet(nn.Module):
    """3-level U-Net. in_ch = 2*K multi-echo channels; out = 1.

    residual=False : output is the cleaned depth normalized to [0,1] (sigmoid).
    residual=True  : output is the depth CORRECTION on B1 in [-1,1] (tanh), so the final
                     depth is b1_depth + out*max_range. Background / clean pixels -> ~0, so the
                     net only learns the sparse glare corrections instead of repainting the whole
                     scene (which blurred the background and spiked ghost count in absolute mode).
    """
    def __init__(self, in_ch=6, base=24, out_ch=1, residual=False):
        super().__init__()
        self.residual = residual
        self.e1 = _DoubleConv(in_ch, base)
        self.e2 = _DoubleConv(base, base * 2)
        self.bott = _DoubleConv(base * 2, base * 4)
        self.pool = nn.MaxPool2d(2)
        self.up2 = nn.ConvTranspose2d(base * 4, base * 2, 2, stride=2)
        self.d2 = _DoubleConv(base * 4, base * 2)
        self.up1 = nn.ConvTranspose2d(base * 2, base, 2, stride=2)
        self.d1 = _DoubleConv(base * 2, base)
        self.out = nn.Conv2d(base, out_ch, 1)

    def forward(self, x):
        e1 = self.e1(x)                              # (B,base,128,128)
        e2 = self.e2(self.pool(e1))                  # (B,2base,64,64)
        b = self.bott(self.pool(e2))                 # (B,4base,32,32)
        d2 = self.d2(torch.cat([self.up2(b), e2], dim=1))
        d1 = self.d1(torch.cat([self.up1(d2), e1], dim=1))
        out = self.out(d1)
        return torch.tanh(out) if self.residual else torch.sigmoid(out)


def count_params(model):
    return sum(p.numel() for p in model.parameters())
