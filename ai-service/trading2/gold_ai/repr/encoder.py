"""PatchTST-style two-scale encoder with masked-patch reconstruction (plan: E6_PLAN.md section 3)."""
from __future__ import annotations

import torch
from torch import nn

from .sequences import CH, L1, L15

P1, P15 = 8, 4
N1, N15 = L1 // P1, L15 // P15        # 30 + 24 tokens


class Encoder(nn.Module):
    def __init__(self, d: int = 128, layers: int = 4, heads: int = 4, ff: int = 256, drop: float = 0.1):
        super().__init__()
        c = len(CH)
        self.c = c
        self.in1, self.in15 = nn.Linear(P1 * c, d), nn.Linear(P15 * c, d)
        self.pos = nn.Parameter(torch.randn(1, N1 + N15, d) * 0.02)
        self.scale = nn.Parameter(torch.randn(2, d) * 0.02)
        self.mask_tok = nn.Parameter(torch.randn(d) * 0.02)
        layer = nn.TransformerEncoderLayer(d, heads, ff, drop, batch_first=True, norm_first=True)
        self.enc = nn.TransformerEncoder(layer, layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(d)
        self.out1, self.out15 = nn.Linear(d, P1 * c), nn.Linear(d, P15 * c)

    def patches(self, x1, x15):
        b = x1.shape[0]
        return x1.reshape(b, N1, P1 * self.c), x15.reshape(b, N15, P15 * self.c)

    def tokens(self, p1, p15, mask=None):
        t = torch.cat([self.in1(p1) + self.scale[0], self.in15(p15) + self.scale[1]], 1)
        if mask is not None:
            t = torch.where(mask[..., None], self.mask_tok.to(t.dtype), t)
        return self.norm(self.enc(t + self.pos))

    def pretrain_loss(self, x1, x15, ratio: float = 0.4, gen: torch.Generator | None = None):
        p1, p15 = self.patches(x1, x15)
        b, n = p1.shape[0], N1 + N15
        k = int(round(ratio * n))
        r = torch.rand(b, n, device=p1.device, generator=gen)
        mask = torch.zeros(b, n, dtype=torch.bool, device=p1.device)
        mask.scatter_(1, r.argsort(1)[:, :k], True)
        h = self.tokens(p1, p15, mask)
        e1 = ((self.out1(h[:, :N1]) - p1) ** 2).mean(-1)
        e15 = ((self.out15(h[:, N1:]) - p15) ** 2).mean(-1)
        err = torch.cat([e1, e15], 1)
        return err[mask].mean()

    @torch.no_grad()
    def embed(self, x1, x15):
        p1, p15 = self.patches(x1, x15)
        return self.tokens(p1, p15).mean(1)
