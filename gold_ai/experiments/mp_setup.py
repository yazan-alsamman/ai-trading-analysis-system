"""Setup ("identity card") features for every candidate (plan MODEL_POOLS_PLAN_v2.md).
They describe the move that led to the signal, not just the market: the last impulse in the trade's direction and
the pullback from it (two zigzag scales), oscillator depth, how long since the day's extremes, the trigger candles
and tick-volume activity. All signed to the trade (positive = in the trade's favour), all known at the close of m."""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from .cand_families2 import tf_bars


@numba.njit(cache=True)
def _zigzag(c, a, k):
    """Causal zigzag on completed-bar closes, reversal threshold k*a[i]. For each bar: last confirmed pivot
    (price, bar, type +1 high / -1 low), the pivot before it, and the running extreme of the current leg."""
    n = len(c)
    p1 = np.full(n, np.nan); i1 = np.full(n, -1); t1 = np.zeros(n, np.int64)
    p0 = np.full(n, np.nan); i0 = np.full(n, -1)
    ex = np.full(n, np.nan); iex = np.full(n, -1)
    d = 0
    hi, ihi, lo, ilo = c[0], 0, c[0], 0
    e, ie = np.nan, -1
    lp, li, lt, pp, pi = np.nan, -1, 0, np.nan, -1
    for i in range(n):
        th = k * a[i]
        if np.isfinite(th):
            if d == 0:
                if c[i] > hi:
                    hi, ihi = c[i], i
                if c[i] < lo:
                    lo, ilo = c[i], i
                if c[i] - lo > th:
                    d, lp, li, lt, e, ie = 1, lo, ilo, -1, c[i], i
                elif hi - c[i] > th:
                    d, lp, li, lt, e, ie = -1, hi, ihi, 1, c[i], i
            elif d == 1:
                if c[i] > e:
                    e, ie = c[i], i
                elif e - c[i] > th:
                    pp, pi = lp, li
                    lp, li, lt = e, ie, 1
                    d, e, ie = -1, c[i], i
            else:
                if c[i] < e:
                    e, ie = c[i], i
                elif c[i] - e > th:
                    pp, pi = lp, li
                    lp, li, lt = e, ie, -1
                    d, e, ie = 1, c[i], i
        p1[i], i1[i], t1[i], p0[i], i0[i], ex[i], iex[i] = lp, li, lt, pp, pi, e, ie
    return p1, i1, t1, p0, i0, ex, iex


def _rsi(x: pd.Series, n: int) -> pd.Series:
    d = x.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _on_m1(q: pd.DataFrame, vals: np.ndarray, n: int) -> np.ndarray:
    """Values computed on completed higher-timeframe bars -> M1, valid from the last minute of each bar (m) on."""
    out = np.full(n, np.nan)
    out[q["m"].to_numpy()] = vals
    return pd.Series(out).ffill().to_numpy()


def setup_context(b: pd.DataFrame) -> dict:
    n = len(b)
    c, o, h, l = (b[x].to_numpy(np.float64) for x in ("close", "open", "high", "low"))
    q = tf_bars(b, "5min")
    qm = q["m"].to_numpy()
    a5 = b["atr"].to_numpy()[qm]
    ctx = {"c": c, "atr": b["atr"].to_numpy()}
    for k in (0.5, 1.0):
        p1, i1, t1, p0, i0, ex, iex = _zigzag(q["c"].to_numpy(np.float64), a5, k)
        tag = f"z{int(k * 10)}"
        ctx[tag] = {name: _on_m1(q, v.astype(float), n) for name, v in
                    (("p1", p1), ("i1", np.where(i1 >= 0, qm[np.maximum(i1, 0)], -1)), ("t1", t1),
                     ("p0", p0), ("i0", np.where(i0 >= 0, qm[np.maximum(i0, 0)], -1)),
                     ("ex", ex), ("iex", np.where(iex >= 0, qm[np.maximum(iex, 0)], -1)))}
    ctx["rsi14_m5"] = _on_m1(q, _rsi(q["c"], 14).to_numpy(), n)
    q15 = tf_bars(b, "15min")
    ctx["rsi14_m15"] = _on_m1(q15, _rsi(q15["c"], 14).to_numpy(), n)
    ctx["rsi2_m15"] = _on_m1(q15, _rsi(q15["c"], 2).to_numpy(), n)
    cs = b["close"]
    ctx["z60"] = ((cs - cs.rolling(60).mean()) / cs.rolling(60).std()).to_numpy()
    dsg = np.sign(q["c"].diff().to_numpy())
    st = np.zeros(len(dsg))
    for i in range(1, len(dsg)):                                # signed run length of M5 close-to-close moves
        st[i] = st[i - 1] + dsg[i] if np.sign(st[i - 1]) == dsg[i] and dsg[i] != 0 else dsg[i]
    ctx["streak_m5"] = _on_m1(q, st, n)
    rng5 = (q["h"] - q["l"]).to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        ctx["m5_body"] = _on_m1(q, (q["c"] - q["o"]).to_numpy() / rng5, n)
        ctx["m5_lw"] = _on_m1(q, (np.minimum(q["o"], q["c"]) - q["l"]).to_numpy() / rng5, n)
        ctx["m5_uw"] = _on_m1(q, (q["h"] - np.maximum(q["o"], q["c"])).to_numpy() / rng5, n)
        r1 = h - l
        ctx["m1_body"] = (c - o) / r1
        ctx["m1_lw"] = (np.minimum(o, c) - l) / r1
        ctx["m1_uw"] = (h - np.maximum(o, c)) / r1
    g = b.groupby("tday")
    idx = np.arange(n)
    hi_i = pd.Series(np.where(b["high"].to_numpy() >= g["high"].cummax().to_numpy(), idx, np.nan)).groupby(
        b["tday"].to_numpy()).ffill().to_numpy()
    lo_i = pd.Series(np.where(b["low"].to_numpy() <= g["low"].cummin().to_numpy(), idx, np.nan)).groupby(
        b["tday"].to_numpy()).ffill().to_numpy()
    ctx["min_since_hi"], ctx["min_since_lo"] = idx - hi_i, idx - lo_i
    tv = b["tick_volume"].astype(float)
    s15 = tv.rolling(15).sum()
    key = b["ny_mod"].to_numpy()
    base = s15.groupby(key).transform(lambda x: x.shift(1).rolling(20, min_periods=10).median())
    ctx["tv15_rel"] = (s15 / base).to_numpy()
    s60 = tv.rolling(60).sum()
    ctx["tv15_60"] = (s15 * 4 / s60).to_numpy()
    return ctx


def setup_features(ctx: dict, m: np.ndarray, side: np.ndarray) -> pd.DataFrame:
    s = side.astype(float)
    c, a = ctx["c"][m], ctx["atr"][m]
    buy = s > 0
    out = {}
    for tag in ("z5", "z10"):
        z = ctx[tag]
        p1, i1, t1, p0, i0, ex, iex = (z[k][m] for k in ("p1", "i1", "t1", "p0", "i0", "ex", "iex"))
        # leg in the trade's direction: current leg if it runs that way (t1 == -side), else the last completed leg
        cur = t1 == -s
        start_p = np.where(cur, p1, p0)
        start_i = np.where(cur, i1, i0)
        end_p = np.where(cur, ex, p1)
        end_i = np.where(cur, iex, i1)
        leg = s * (end_p - start_p)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[f"{tag}_imp"] = leg / a
            out[f"{tag}_imp_min"] = end_i - start_i
            out[f"{tag}_pb_depth"] = s * (end_p - c) / leg
            out[f"{tag}_pb_min"] = m - end_i
            out[f"{tag}_speed_ratio"] = (s * (end_p - c) / np.maximum(m - end_i, 1)) / (leg / np.maximum(end_i - start_i, 1))
            out[f"{tag}_in_pb"] = (~cur).astype(float)
    out["rsi14_m5_s"] = np.where(buy, ctx["rsi14_m5"][m], 100 - ctx["rsi14_m5"][m])
    out["rsi14_m15_s"] = np.where(buy, ctx["rsi14_m15"][m], 100 - ctx["rsi14_m15"][m])
    out["rsi2_m15_s"] = np.where(buy, ctx["rsi2_m15"][m], 100 - ctx["rsi2_m15"][m])
    out["z60_s"] = s * ctx["z60"][m]
    out["streak_m5_s"] = s * ctx["streak_m5"][m]
    out["m5_body_s"] = s * ctx["m5_body"][m]
    out["m5_wick_for"] = np.where(buy, ctx["m5_lw"][m], ctx["m5_uw"][m])
    out["m5_wick_against"] = np.where(buy, ctx["m5_uw"][m], ctx["m5_lw"][m])
    out["m1_body_s"] = s * ctx["m1_body"][m]
    out["m1_wick_for"] = np.where(buy, ctx["m1_lw"][m], ctx["m1_uw"][m])
    out["min_since_ext_for"] = np.where(buy, ctx["min_since_hi"][m], ctx["min_since_lo"][m])
    out["min_since_ext_against"] = np.where(buy, ctx["min_since_lo"][m], ctx["min_since_hi"][m])
    out["tv15_rel"] = ctx["tv15_rel"][m]
    out["tv15_60"] = ctx["tv15_60"][m]
    return pd.DataFrame(out)
