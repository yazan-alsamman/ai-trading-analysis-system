"""Candidate 3: liquidity sweep and reclaim (reversal).

Levels per day (server time):
  pd   = previous trading day's high / low
  asia = high / low of 01:00-08:00 of the same day (only used after 08:00)
Inside the trade window, on M5 bars:
  sweep   = price trades beyond the level by at least sweep_min daily ATRs
  invalid = price runs further than sweep_max ATRs beyond it (a real breakout)
  reclaim = within reclaim_bars M5 bars of the first breach, an M5 bar closes back
            inside the level -> market entry against the sweep on the next M1 bar
Stop: beyond the sweep extreme + sl_buf ATRs. Target: tp_r x stop distance.
One trade per level per day.
"""
import numpy as np
import pandas as pd

from ..data import higher_tf
from .range_breakout import day_bounds


def _levels(bars: pd.DataFrame, use: tuple) -> dict:
    """Per M1 position arrays of level prices (NaN when not available yet)."""
    d = bars.index.normalize()
    hi_d = bars["high"].groupby(d).max()
    lo_d = bars["low"].groupby(d).min()
    out = {}
    if "pd" in use:
        out["pdh"] = hi_d.shift(1).reindex(d).to_numpy()
        out["pdl"] = lo_d.shift(1).reindex(d).to_numpy()
    if "asia" in use:
        a = bars[(bars["mod"] >= 60) & (bars["mod"] < 480)]
        ah = a["high"].groupby(a.index.normalize()).max().reindex(d).to_numpy()
        al = a["low"].groupby(a.index.normalize()).min().reindex(d).to_numpy()
        after = bars["mod"].to_numpy() >= 480
        out["asia_h"] = np.where(after, ah, np.nan)
        out["asia_l"] = np.where(after, al, np.nan)
    return out


def sweep_reversal(bars: pd.DataFrame, levels=("pd", "asia"), win_start: int = 480, win_end: int = 1080,
                   sweep_min: float = 0.02, sweep_max: float = 0.30, reclaim_bars: int = 3,
                   sl_buf: float = 0.02, tp_r: float = 1.5, days=(0, 1, 2, 3, 4)) -> pd.DataFrame:
    lv = _levels(bars, tuple(levels))
    h = higher_tf(bars, "5min")
    h["mod"] = h.index.hour * 60 + h.index.minute
    h = h[(h["mod"] >= win_start) & (h["mod"] + 5 <= win_end)]
    pos = h["pos"].to_numpy()
    hh, hl, hc, ha = h["high"].to_numpy(), h["low"].to_numpy(), h["close"].to_numpy(), h["atr_d"].to_numpy()
    day = h.index.normalize().to_numpy()
    dow = h.index.dayofweek.to_numpy()
    starts = np.flatnonzero(np.r_[True, day[1:] != day[:-1]]) if len(day) else np.array([], int)
    ends = np.r_[starts[1:], len(day)]
    rows = []
    for s, e in zip(starts, ends):
        if dow[s] not in days:
            continue
        for name, arr in lv.items():
            is_high = name in ("pdh", "asia_h")
            side = -1 if is_high else 1
            breach_at, ext, done = None, None, False
            for k in range(s, e):
                L = arr[pos[k]]
                if np.isnan(L) or done:
                    continue
                a = ha[k]
                beyond = (hh[k] - L) if is_high else (L - hl[k])
                if breach_at is None:
                    if beyond >= sweep_min * a:
                        breach_at, ext = k, (hh[k] if is_high else hl[k])
                    else:
                        continue
                else:
                    ext = max(ext, hh[k]) if is_high else min(ext, hl[k])
                if (ext - L if is_high else L - ext) > sweep_max * a:
                    done = True                       # real breakout, level dead for today
                    continue
                back_inside = hc[k] < L if is_high else hc[k] > L
                if back_inside:
                    if k - breach_at <= reclaim_bars:
                        sl = ext - side * sl_buf * a            # beyond the sweep extreme
                        ref = hc[k]
                        risk = abs(sl - ref)
                        rows.append({"bar": pos[k], "side": side, "kind": "market", "price": np.nan,
                                     "sl": sl, "tp": ref + side * tp_r * risk, "expiry": 1, "atr": a,
                                     "tag": f"sw_{name}", "grade": 1.0})
                    done = True
                elif k - breach_at > reclaim_bars:
                    done = True
    cols = ["bar", "side", "kind", "price", "sl", "tp", "expiry", "atr", "tag", "grade"]
    return pd.DataFrame(rows, columns=cols).sort_values("bar").reset_index(drop=True)
