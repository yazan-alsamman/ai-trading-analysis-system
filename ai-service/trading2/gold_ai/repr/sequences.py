"""Raw multi-market sequences for E6 (plan: gold_ai/plans/E6_PLAN.md section 2).

Per M1 bar k (all causal, computed once): 13 channels
  gold   ret (close - prev close), range (high - low), body (close - open), upper wick, lower wick   [price units]
         tick volume: log(tv / mean tv of the last 240 bars), spread (price units)
  cross  silver, dxy, eurusd, usdjpy, spx: M1 return / std of M1 returns over the last 1440 bars
         (series on the gold grid, last value <= minute, at most 5 minutes old), spx availability (1/0)
Per completed M15 bar: the same 13 channels on M15 bars (tv ratio over 96 bars, cross z over 96 bars).
A window for decision bar i = M1 bars [i-239, i] and the 96 M15 bars with avail_utc <= close of bar i.
Price channels (ret, range, body, wicks, spread) are divided by sigma15 at bar i; values clipped to +-10; NaN -> 0.
Mirror (SELL view): ret, body, cross returns -> negated; upper <-> lower wick.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import torch

from ..data.bars import asof, build_tf
from ..features import cross
from ..labeling.sampler import atr_m15
from ..settings import costs

L1, L15 = 240, 96
CH = ["ret", "range", "body", "uwick", "lwick", "tv", "spread",
      "x_silver", "x_dxy", "x_eurusd", "x_usdjpy", "x_spx", "spx_avail"]
PRICE = [0, 1, 2, 3, 4, 6]                      # divided by sigma15 of the decision bar
NEG = [0, 2, 7, 8, 9, 10, 11]                   # mirror: negated
SWAP = (3, 4)                                   # mirror: swapped
CLIP = 10.0


def _gold_channels(o, h, l, c, tv, sp, n_tv: int) -> np.ndarray:
    ret = np.r_[np.nan, np.diff(c)]
    up = h - np.maximum(o, c)
    lo = np.minimum(o, c) - l
    tvr = np.log(tv / pd.Series(tv).rolling(n_tv, min_periods=n_tv // 4).mean().to_numpy())
    return np.c_[ret, h - l, c - o, up, lo, tvr, sp]


def _cross_channels(series: dict, n_std: int) -> np.ndarray:
    cols = []
    for k in ("silver", "dxy", "eurusd", "usdjpy", "spx"):
        x = series[k]
        d = x.diff()
        cols.append((d / d.rolling(n_std, min_periods=n_std // 2).std()).to_numpy())
    cols.append(series["spx"].notna().to_numpy().astype(np.float64))
    return np.c_[tuple(cols)]


def bar_arrays(b: pd.DataFrame, drivers: dict | None = None) -> dict:
    """b: sampler.prepare_bars output. drivers: optional {symbol: close series} (tests)."""
    c = costs()
    load = (lambda s: drivers[s]) if drivers is not None else cross.load_close
    grid = b.index.as_unit("ns")
    on = {k: cross.on_grid(load(sym), grid) for k, sym in cross.SYMBOLS.items()}
    m1 = np.c_[_gold_channels(*(b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close")),
                              b["tick_volume"].to_numpy(np.float64).clip(1), b["spread_px"].to_numpy(np.float64), 240),
               _cross_channels(on, 1440)]
    t_close = grid + pd.Timedelta(minutes=1)
    sigma = asof(t_close, atr_m15(b), ["atr"])["atr"].to_numpy()
    f = build_tf(b, "M15")
    sp15 = (f["spread_f"].to_numpy() + c["safety_pts"]) * c["point"]
    on15 = {k: v.groupby(v.index.floor("15min")).last().reindex(f.index.as_unit("ns")) for k, v in on.items()}
    m15 = np.c_[_gold_channels(*(f[x].to_numpy(np.float64) for x in ("open", "high", "low", "close")),
                               f["tick_volume"].to_numpy(np.float64).clip(1), sp15, 96),
                _cross_channels(on15, 96)]
    avail15 = f["avail_utc"].dt.as_unit("ns").astype("int64").to_numpy() if hasattr(f["avail_utc"], "dt") \
        else pd.DatetimeIndex(f["avail_utc"]).as_unit("ns").asi8
    p15 = np.searchsorted(avail15, t_close.asi8, side="right") - 1
    return {"m1": m1.astype(np.float32), "m15": m15.astype(np.float32), "sigma": sigma.astype(np.float32),
            "p15": p15.astype(np.int64), "t_close": t_close.asi8}


def valid(arr: dict, idx: np.ndarray) -> np.ndarray:
    """Bars with a full M1 and M15 history and a usable sigma."""
    s = arr["sigma"][idx]
    return (idx >= L1 - 1) & (arr["p15"][idx] >= L15 - 1) & np.isfinite(s) & (s > 0)


class Source:
    """Per-bar arrays as tensors; builds normalised windows for a batch of decision bars."""

    def __init__(self, arr: dict, device: str = "cpu"):
        self.m1 = torch.from_numpy(arr["m1"]).to(device)
        self.m15 = torch.from_numpy(arr["m15"]).to(device)
        self.sigma = torch.from_numpy(arr["sigma"]).to(device)
        self.p15 = torch.from_numpy(arr["p15"]).to(device)
        self.device = device
        self.o1 = torch.arange(-L1 + 1, 1, device=device)
        self.o15 = torch.arange(-L15 + 1, 1, device=device)
        self.price = torch.zeros(len(CH), dtype=torch.bool, device=device)
        self.price[PRICE] = True
        self.neg = torch.ones(len(CH), device=device)
        self.neg[NEG] = -1.0
        self.perm = torch.arange(len(CH), device=device)
        self.perm[SWAP[0]], self.perm[SWAP[1]] = SWAP[1], SWAP[0]

    def windows(self, idx, mirror: bool | torch.Tensor = False):
        """idx: M1 bar positions (LongTensor). mirror: bool or BoolTensor per sample.
        Returns x1 [B, 240, 13], x15 [B, 96, 13]."""
        idx = torch.as_tensor(idx, device=self.device)
        s = self.sigma[idx][:, None, None]
        x1 = self.m1[idx[:, None] + self.o1]
        x15 = self.m15[self.p15[idx][:, None] + self.o15]
        out = []
        for x in (x1, x15):
            x = torch.where(self.price, x / s, x)
            x = torch.nan_to_num(x, nan=0.0, posinf=0.0, neginf=0.0).clamp(-CLIP, CLIP)
            out.append(x)
        if mirror is not False:
            m = torch.as_tensor(mirror, device=self.device)
            m = m.expand(len(idx)) if m.dim() == 0 else m
            for k in range(2):
                xm = out[k][..., self.perm] * self.neg
                out[k] = torch.where(m[:, None, None], xm, out[k])
        return out[0], out[1]
