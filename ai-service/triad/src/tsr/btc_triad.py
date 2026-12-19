"""BTC-TRIAD shared logic (docs/BTC_TRIAD.md): H1 frame, the 10 Phase 1 candidate families, causal features, simulation.

Decisions at H1 closes (UTC). D1 values come from completed UTC days. Nothing here loads the lockbox.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import apply_swap, simulate

SWAP_L, SWAP_S = -30.0, -10.0   # PLACEHOLDER %/yr until the real FxPro BITCOIN swap is known
FAMILIES = ["L_PD", "L_PW", "L_MON", "L_PD_FAIL", "T_PB", "T_PB_DEEP", "S_IMPULSE", "S_COMPRESS", "S_DAYEXT7", "S_FADE"]


def h1_frame(bars: pd.DataFrame) -> pd.DataFrame:
    h = bars.resample("1h", label="left").agg({"open": "first", "high": "max", "low": "min", "close": "last",
                                               "spread": "median"}).dropna(subset=["close"])
    h["ts"] = bars.index[bars.index.searchsorted(h.index + pd.Timedelta(minutes=59), side="right") - 1]
    d = bars.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = d.close.shift()
    tr = np.maximum(d.high - d.low, np.maximum((d.high - pc).abs(), (d.low - pc).abs()))
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    d["atr5"] = tr.ewm(alpha=1 / 5, adjust=False, min_periods=5).mean()
    d["ema20"] = d.close.ewm(span=20, adjust=False).mean()
    d["ema50"] = d.close.ewm(span=50, adjust=False).mean()
    d["ret30"] = d.close - d.close.shift(30)
    P = d.shift(1).reindex(h.index.floor("1D"))
    P.index = h.index
    h["atr"], h["pdh"], h["pdl"], h["prange"] = P.atr, P.high, P.low, P.high - P.low
    h["atr5"], h["dema20"], h["dema50"], h["dclose"], h["ret30d"] = P.atr5, P.ema20, P.ema50, P.close, P.ret30
    h["ema20_slope"] = P.ema20 - d.shift(6).ema20.reindex(h.index.floor("1D")).to_numpy()
    h["up"] = (P.close > P.ema20) & (P.ema20 > P.ema50)
    h["dn"] = (P.close < P.ema20) & (P.ema20 < P.ema50)
    wk = h.index.to_period("W-SUN")
    w = h.groupby(wk).agg(wh=("high", "max"), wl=("low", "min"))
    wprev = w.shift(1).reindex(wk)
    h["pwh"], h["pwl"] = wprev.wh.to_numpy(), wprev.wl.to_numpy()
    mon = h[h.index.day_of_week == 0]
    mr = mon.groupby(mon.index.to_period("W-SUN")).agg(mh=("high", "max"), ml=("low", "min")).reindex(wk)
    h["mh"], h["ml"] = mr.mh.to_numpy(), mr.ml.to_numpy()
    h.loc[h.index.day_of_week == 0, ["mh", "ml"]] = np.nan
    h["hi24"] = h.high.rolling(24).max().shift(1)
    h["lo24"] = h.low.rolling(24).min().shift(1)
    h["hi7d"] = h.high.rolling(168).max().shift(1)
    h["lo7d"] = h.low.rolling(168).min().shift(1)
    h["ph"], h["pl"] = h.high.shift(1), h.low.shift(1)
    for k in (1, 4, 24, 72, 168):
        h[f"mv{k}"] = h.close - h.close.shift(k)
    return h.dropna(subset=["atr", "hi7d"])


def _first(h, long_cond, short_cond, key):
    s = pd.Series(0, index=h.index)
    for side, cond in ((1, long_cond), (-1, short_cond)):
        cond = cond.fillna(False)
        first = cond & ~cond.groupby(key).cummax().groupby(key).shift(1, fill_value=False)
        s[first & (s == 0)] = side
    return s


def families(h: pd.DataFrame) -> dict[str, pd.Series]:
    c, o_, hi, lo, A = h.close, h.open, h.high, h.low, h.atr
    bull, bear = c > o_, c < o_
    uk, wk = h.index.floor("1D"), h.index.to_period("W-SUN")
    return {
        "L_PD": _first(h, c > h.pdh, c < h.pdl, uk),
        "L_PW": _first(h, c > h.pwh, c < h.pwl, wk),
        "L_MON": _first(h, c > h.mh, c < h.ml, wk),
        "L_PD_FAIL": _first(h, (lo < h.pdl) & (c > h.pdl) & bull, (hi > h.pdh) & (c < h.pdh) & bear, uk),
        "T_PB": _first(h, h.up & (h.hi24 - lo >= 0.5 * A) & bull & (c > h.ph),
                       h.dn & (hi - h.lo24 >= 0.5 * A) & bear & (c < h.pl), uk),
        "T_PB_DEEP": _first(h, h.up & (h.hi24 - lo >= 0.8 * A) & bull & (c > h.ph),
                            h.dn & (hi - h.lo24 >= 0.8 * A) & bear & (c < h.pl), uk),
        "S_IMPULSE": _first(h, (hi - lo >= 0.35 * A) & (c - lo >= 0.75 * (hi - lo)),
                            (hi - lo >= 0.35 * A) & (hi - c >= 0.75 * (hi - lo)), uk),
        "S_COMPRESS": _first(h, (h.prange < 0.6 * A) & (c > h.pdh), (h.prange < 0.6 * A) & (c < h.pdl), uk),
        "S_DAYEXT7": _first(h, c > h.hi7d, c < h.lo7d, uk),
        "S_FADE": _first(h, (h.mv4 <= -0.8 * A) & bull, (h.mv4 >= 0.8 * A) & bear, uk),
    }


FEAT = ["fam", "side", "d_pdh", "d_pdl", "d_pwh", "d_pwl", "d_hi7", "d_lo7", "pos24", "mv1", "mv4", "mv24", "mv72", "mv168",
        "ret30d", "c_ema20", "c_ema50", "ema_gap", "ema_slope", "atr_px", "atr5_20", "body", "rng", "spr_atr", "hour", "dow"]


def candidates(h: pd.DataFrame) -> pd.DataFrame:
    """One row per candidate with causal features signed by side (positive = in the trade's favour)."""
    rows = []
    for k, (fam, sig) in enumerate(families(h).items()):
        m = sig != 0
        x = h[m].copy()
        x["family"], x["fam"], x["side"] = fam, k, sig[m].to_numpy()
        rows.append(x)
    x = pd.concat(rows).sort_index(kind="stable").rename_axis("hts").reset_index()
    s, A, c = x.side, x.atr, x.close
    x["d_pdh"], x["d_pdl"] = s * (c - x.pdh) / A, s * (c - x.pdl) / A
    x["d_pwh"], x["d_pwl"] = s * (c - x.pwh) / A, s * (c - x.pwl) / A
    x["d_hi7"], x["d_lo7"] = s * (c - x.hi7d) / A, s * (c - x.lo7d) / A
    x["pos24"] = s * ((c - x.lo24) / (x.hi24 - x.lo24).replace(0, np.nan) - 0.5)
    for k in (1, 4, 24, 72, 168):
        x[f"mv{k}"] = s * x[f"mv{k}"] / A
    x["ret30d"] = s * x.ret30d / A
    x["c_ema20"], x["c_ema50"] = s * (c - x.dema20) / A, s * (c - x.dema50) / A
    x["ema_gap"], x["ema_slope"] = s * (x.dema20 - x.dema50) / A, s * x.ema20_slope / A
    x["atr_px"], x["atr5_20"] = A / c, x.atr5 / A
    x["body"], x["rng"] = s * (c - x.open) / A, (x.high - x.low) / A
    x["spr_atr"] = x.spread / A
    x["hour"], x["dow"] = x.hts.dt.hour, x.hts.dt.day_of_week
    return x


def simulate_template(bars, x: pd.DataFrame, cost, stop_atr=0.5, hold_h=72) -> pd.DataFrame:
    o = pd.DataFrame({"ts": x.ts.to_numpy(), "side": x.side.to_numpy().astype(int), "entry_type": "market",
                      "sl_dist": stop_atr * x.atr.to_numpy(), "tp_r": np.nan,
                      "force_exit_ts": x.ts.to_numpy() + pd.Timedelta(hours=hold_h)})
    t = simulate(bars, o, cost)
    t.index = x.index
    return _swap_filled(t)


def _swap_filled(t):
    f = t[t.filled]
    f = apply_swap(f, SWAP_L, SWAP_S)
    t = t.copy()
    t["r"] = np.nan
    t.loc[f.index, "r"] = f.r
    t["swap_r"] = np.nan
    t.loc[f.index, "swap_r"] = f.swap_r
    return t
