"""New strategy families, chosen to be DIFFERENT from POOL16 (which is all breakouts/momentum/levels):
mean reversion, fixed-time effects learned walk-forward, USD lead-lag, weekend gap, trend pullbacks.
Each returns DataFrame(m, side[, stop_px]); m = decision bar; only data up to m is used.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..periods import guard
from ..settings import DRIVERS_ROOT
from .cand_families import dedup


def tf_bars(b: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Completed UTC bars of `freq` with the position of their last minute (m)."""
    g = b.index.floor(freq)
    pos = pd.Series(np.arange(len(b)), index=b.index)
    n_need = int(pd.Timedelta(freq) / pd.Timedelta("1min"))
    q = pd.DataFrame({"o": b["open"].groupby(g).first(), "h": b["high"].groupby(g).max(),
                      "l": b["low"].groupby(g).min(), "c": b["close"].groupby(g).last(),
                      "m": pos.groupby(g).max(), "n": pos.groupby(g).size()})
    return q[q["n"] == n_need]


def seasonal_hour(b: pd.DataFrame, lookback: int = 250, t_min: float = 2.0) -> pd.DataFrame:
    """Each NY hour: the mean return of that hour over the previous `lookback` days (past only). If its t-stat
    is beyond t_min, trade that hour's direction at the hour's start."""
    mod, td = b["ny_mod"].to_numpy(), b["tday"].to_numpy()
    c = b["close"].to_numpy()
    out = []
    for hr in range(24):
        start = hr * 60 - 1 if hr else 1439            # minute closing at hr:00
        end = (hr + 1) * 60 - 1
        i0 = np.flatnonzero(mod == start % 1440)
        i1 = np.flatnonzero(mod == end % 1440)
        s0 = pd.Series(i0, index=td[i0])
        s0 = s0[~s0.index.duplicated()]
        s1 = pd.Series(i1, index=td[i1])
        s1 = s1[~s1.index.duplicated()]
        both = s0.index.intersection(s1.index)
        if not len(both):
            continue
        a0, a1 = s0[both].to_numpy(), s1[both].to_numpy()
        ok = a1 > a0
        ret = pd.Series((c[a1] - c[a0]) / c[a0], index=both).where(ok)
        mu = ret.rolling(lookback, min_periods=lookback // 2).mean().shift(1)
        sd = ret.rolling(lookback, min_periods=lookback // 2).std().shift(1)
        t = mu / (sd / np.sqrt(ret.rolling(lookback, min_periods=lookback // 2).count().shift(1)))
        sel = t.abs() >= t_min
        out.append(pd.DataFrame({"m": a0[sel.to_numpy()], "side": np.sign(t[sel]).astype(int).to_numpy()}))
    return pd.concat(out, ignore_index=True)


def ny_intraday_mom(b: pd.DataFrame, z_min: float = 0.5, entry_mod: int = 870) -> pd.DataFrame:
    """Intraday momentum: the day's move from its open (17:00) to 10:00 NY, in units of its 60-day SD.
    |z| >= z_min -> trade with it at 14:30 NY, held to the forced exit."""
    mod, td = b["ny_mod"].to_numpy(), b["tday"].to_numpy()
    c, o = b["close"].to_numpy(), b["open"].to_numpy()
    dop = pd.Series(o).groupby(td).transform("first").to_numpy()
    i10 = np.flatnonzero(mod == 599)
    s = pd.Series(c[i10] - dop[i10], index=td[i10])
    s = s[~s.index.duplicated()]
    z = s / s.rolling(60, min_periods=30).std().shift(1)
    ie = np.flatnonzero(mod == entry_mod - 1)
    pe = pd.Series(ie, index=td[ie])
    pe = pe[~pe.index.duplicated()]
    z = z.reindex(pe.index)
    sel = (z.abs() >= z_min).to_numpy()
    return pd.DataFrame({"m": pe.to_numpy()[sel], "side": np.sign(z[sel]).astype(int).to_numpy()})


def dxy_lead(b: pd.DataFrame, key: str, n: int = 10, z_min: float = 2.5, lag_max: float = 0.3) -> pd.DataFrame:
    """The dollar index moved hard in the last n minutes (z >= z_min) but gold has not yet moved the opposite way
    (its own n-minute move, signed against the dollar, < lag_max ATR) -> trade gold opposite the dollar."""
    parts = [pd.read_parquet(DRIVERS_ROOT / sub / "DXY_M1.parquet", columns=["close"])
             for sub in ("processed/drivers", "lockbox/drivers")]
    d = pd.concat(parts)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    d.index = d.index.as_unit("ns")
    d = guard(d, through="SEMI_HOLDOUT", key=key, purpose="CAND LAB: DXY lead-lag family")["close"]
    dx = d.reindex(b.index.as_unit("ns"), method="ffill", tolerance=pd.Timedelta(minutes=2))
    r = np.log(dx).diff(n)
    sd = np.log(dx).diff().rolling(1440, min_periods=600).std().shift(1) * np.sqrt(n)
    z = (r / sd).to_numpy()
    c = b["close"].to_numpy()
    a = b["atr"].to_numpy()
    gmove = (c - np.r_[np.full(n, np.nan), c[:-n]]) / a
    side = -np.sign(z)
    hit = (np.abs(z) >= z_min) & (side * gmove < lag_max)
    m = np.flatnonzero(hit & np.isfinite(z))
    return dedup(pd.DataFrame({"m": m, "side": side[m].astype(int)}), b, 30)


def bb_fade_m15(b: pd.DataFrame, k: float = 2.5) -> pd.DataFrame:
    """An M15 bar closes beyond k SD of the 20-bar band (past bars), the next M15 bar closes back inside -> fade.
    Stop beyond the extreme of the two bars."""
    q = tf_bars(b, "15min")
    mid = q["c"].rolling(20).mean().shift(1)
    sd = q["c"].rolling(20).std().shift(1)
    up_out = (q["c"] > mid + k * sd).shift(1, fill_value=False)
    dn_out = (q["c"] < mid - k * sd).shift(1, fill_value=False)
    up_back = up_out & (q["c"] < mid + k * sd)
    dn_back = dn_out & (q["c"] > mid - k * sd)
    hh = q["h"].rolling(2).max()
    ll = q["l"].rolling(2).min()
    s = pd.concat([pd.DataFrame({"m": q.loc[up_back, "m"], "side": -1, "stop_px": hh[up_back]}),
                   pd.DataFrame({"m": q.loc[dn_back, "m"], "side": 1, "stop_px": ll[dn_back]})])
    return s.reset_index(drop=True)


def weekend_gap_fade(b: pd.DataFrame, min_gap: float = 0.5) -> pd.DataFrame:
    """Week's first bar vs last Friday close: gap >= min_gap ATR_H1 -> fade it at 18:15 NY (first allowed entry)."""
    t = b.index
    c, o, a = b["close"].to_numpy(), b["open"].to_numpy(), b["atr"].to_numpy()
    mod = b["ny_mod"].to_numpy()
    gap_i = np.flatnonzero(np.r_[False, (t[1:] - t[:-1]) > pd.Timedelta(hours=24)])
    out = []
    for i in gap_i:
        g = (o[i] - c[i - 1]) / a[i - 1]
        if not np.isfinite(g) or abs(g) < min_gap:
            continue
        w = np.flatnonzero(mod[i:i + 120] == 1094)   # minute closing at 18:15 NY
        if len(w):
            out.append((i + w[0], -int(np.sign(g))))
    return pd.DataFrame(out, columns=["m", "side"])


def h1_trend_pullback(b: pd.DataFrame) -> pd.DataFrame:
    """H1 trend (EMA20 above EMA50 and EMA50 rising over 6 h, on completed hours); price dips to the H1 EMA20 and
    closes back above it -> buy (mirror for sells). At most one per hour per side. Stop 0.2 ATR beyond the dip."""
    h1 = b["close"].resample("1h").last().dropna()
    e20, e50 = h1.ewm(span=20, adjust=False).mean(), h1.ewm(span=50, adjust=False).mean()
    st = pd.DataFrame({"e20": e20, "e50": e50, "sl": e50 - e50.shift(6)})
    st.index = st.index + pd.Timedelta(hours=1)
    st = st.reindex(b.index, method="ffill")
    c, h, l, a = (b[x].to_numpy() for x in ("close", "high", "low", "atr"))
    e20v, e50v, slv = st["e20"].to_numpy(), st["e50"].to_numpy(), st["sl"].to_numpy()
    up = (e20v > e50v) & (slv > 0) & (l <= e20v) & (c > e20v)
    dn = (e20v < e50v) & (slv < 0) & (h >= e20v) & (c < e20v)
    mu, md = np.flatnonzero(up), np.flatnonzero(dn)
    s = pd.concat([pd.DataFrame({"m": mu, "side": 1, "stop_px": l[mu] - 0.2 * a[mu]}),
                   pd.DataFrame({"m": md, "side": -1, "stop_px": h[md] + 0.2 * a[md]})])
    return dedup(s, b, 60)


def rsi_dip_trend(b: pd.DataFrame, lo: float = 25.0) -> pd.DataFrame:
    """M5 RSI(14) below `lo` while the H4 EMA50 rises (above 100-lo while it falls) -> buy the dip (sell the rip)."""
    q = tf_bars(b, "5min")
    d = q["c"].diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    h4 = b["close"].resample("4h").last().dropna()
    e = h4.ewm(span=50, adjust=False).mean()
    sl = (e - e.shift(3))
    sl.index = sl.index + pd.Timedelta(hours=4)
    slq = sl.reindex(q.index + pd.Timedelta(minutes=5), method="ffill").to_numpy()
    buy = (rsi.to_numpy() < lo) & (slq > 0)
    sell = (rsi.to_numpy() > 100 - lo) & (slq < 0)
    s = pd.concat([pd.DataFrame({"m": q["m"].to_numpy()[buy], "side": 1}),
                   pd.DataFrame({"m": q["m"].to_numpy()[sell], "side": -1})])
    return dedup(s, b, 60)


def rsi_dip(b: pd.DataFrame, tf: str = "5min", lo: float = 25.0, trend: str | None = "4h") -> pd.DataFrame:
    """General form of rsi_dip_trend: RSI(14) on completed `tf` bars below lo -> buy, above 100-lo -> sell,
    only with the `trend` EMA50 slope (3 bars, completed bars) when trend is given. One per hour per side."""
    q = tf_bars(b, tf)
    d = q["c"].diff()
    up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()
    if trend is None:
        ok_b = ok_s = np.ones(len(q), bool)
    else:
        ht = b["close"].resample(trend).last().dropna()
        e = ht.ewm(span=50, adjust=False).mean()
        sl = e - e.shift(3)
        sl.index = sl.index + pd.Timedelta(trend)
        slq = sl.reindex(q.index + pd.Timedelta(tf), method="ffill").to_numpy()
        ok_b, ok_s = slq > 0, slq < 0
    buy = (rsi < lo) & ok_b
    sell = (rsi > 100 - lo) & ok_s
    s = pd.concat([pd.DataFrame({"m": q["m"].to_numpy()[buy], "side": 1}),
                   pd.DataFrame({"m": q["m"].to_numpy()[sell], "side": -1})])
    return dedup(s, b, 60)


# ---- Round 6: more pullback-within-trend ideas. Trend = slope of the EMA50 over 3 completed bars of `tf`. ----

def trend_sign(b: pd.DataFrame, tf: str = "4h") -> np.ndarray:
    """+1 / -1 / 0 per minute from the last COMPLETED `tf` bar (no partial bar)."""
    ht = b["close"].resample(tf).last().dropna()
    e = ht.ewm(span=50, adjust=False).mean()
    sl = e - e.shift(3)
    sl.index = sl.index + pd.Timedelta(tf)
    return np.sign(sl.reindex(b.index, method="ffill").to_numpy())


def _with_trend(b, buy, sell, tr, gap=60):
    if tr is not None:
        buy, sell = buy & (tr > 0), sell & (tr < 0)
    s = pd.concat([pd.DataFrame({"m": np.flatnonzero(buy), "side": 1}),
                   pd.DataFrame({"m": np.flatnonzero(sell), "side": -1})])
    return dedup(s, b, gap)


def vwap_dip_trend(b: pd.DataFrame, k: float = 1.0, use_trend: bool = True) -> pd.DataFrame:
    """Price k ATR_H1 below the day's VWAP in an uptrend -> buy (mirror)."""
    from .range_build import day_vwap
    vw = day_vwap(b)
    c, a = b["close"].to_numpy(), b["atr"].to_numpy()
    d = (c - vw) / a
    return _with_trend(b, d <= -k, d >= k, trend_sign(b) if use_trend else None)


def zscore_dip_trend(b: pd.DataFrame, z: float = 2.0, n: int = 60, use_trend: bool = True) -> pd.DataFrame:
    """Close z SD below its n-minute mean (past n minutes incl. this one) in an uptrend -> buy (mirror)."""
    c = b["close"]
    zz = ((c - c.rolling(n).mean()) / c.rolling(n).std()).to_numpy()
    return _with_trend(b, zz <= -z, zz >= z, trend_sign(b) if use_trend else None)


def drop_from_high_trend(b: pd.DataFrame, k: float = 1.5) -> pd.DataFrame:
    """In an uptrend, price is k ATR_H1 below the day's high so far -> buy (mirror from the day's low)."""
    g = b.groupby("tday")
    hi, lo = g["high"].cummax().to_numpy(), g["low"].cummin().to_numpy()
    c, a = b["close"].to_numpy(), b["atr"].to_numpy()
    return _with_trend(b, (hi - c) >= k * a, (c - lo) >= k * a, trend_sign(b))


def failed_break_trend(b: pd.DataFrame, look: int = 120) -> pd.DataFrame:
    """In an uptrend, a minute trades below the low of the previous `look` minutes and closes back above it
    (failed breakdown) -> buy (mirror). Stop 0.2 ATR beyond that minute's extreme."""
    h, l, c, a = (b[x].to_numpy() for x in ("high", "low", "close", "atr"))
    pl = b["low"].rolling(look).min().shift(1).to_numpy()
    ph = b["high"].rolling(look).max().shift(1).to_numpy()
    tr = trend_sign(b)
    buy = (l < pl) & (c > pl) & (tr > 0)
    sell = (h > ph) & (c < ph) & (tr < 0)
    s = pd.concat([pd.DataFrame({"m": np.flatnonzero(buy), "side": 1, "stop_px": (l - 0.2 * a)[buy]}),
                   pd.DataFrame({"m": np.flatnonzero(sell), "side": -1, "stop_px": (h + 0.2 * a)[sell]})])
    return dedup(s, b, 60)


def down_streak_trend(b: pd.DataFrame, n: int = 4) -> pd.DataFrame:
    """n consecutive down M5 closes in an M5-completed sense, in an uptrend -> buy (mirror)."""
    q = tf_bars(b, "5min")
    d = np.sign(q["c"].diff()).to_numpy()
    dn = pd.Series(d < 0).rolling(n).sum().to_numpy() == n
    up = pd.Series(d > 0).rolling(n).sum().to_numpy() == n
    tr = trend_sign(b)[q["m"].to_numpy()]
    m = q["m"].to_numpy()
    s = pd.concat([pd.DataFrame({"m": m[dn & (tr > 0)], "side": 1}),
                   pd.DataFrame({"m": m[up & (tr < 0)], "side": -1})])
    return dedup(s, b, 60)


def rsi2_m15_trend(b: pd.DataFrame, lo: float = 10.0) -> pd.DataFrame:
    """Short-memory RSI(2) on M15 below lo in an uptrend -> buy (mirror)."""
    q = tf_bars(b, "15min")
    d = q["c"].diff()
    up = d.clip(lower=0).ewm(alpha=1 / 2, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / 2, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / dn.replace(0, np.nan))).to_numpy()
    tr = trend_sign(b)[q["m"].to_numpy()]
    m = q["m"].to_numpy()
    s = pd.concat([pd.DataFrame({"m": m[(rsi < lo) & (tr > 0)], "side": 1}),
                   pd.DataFrame({"m": m[(rsi > 100 - lo) & (tr < 0)], "side": -1})])
    return dedup(s, b, 60)
