"""Round 8: candidates from sources other than gold's own candle shapes:
other markets (silver, S&P 500, USD/JPY), the London gold fixings, spread shocks, and a self-switching
momentum/reversal rule. Each returns DataFrame(m, side); only past data. Driver closes are read in place,
1-minute outlier returns (bad ticks, common before 2023) are removed before use.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..periods import guard
from ..settings import DRIVERS_ROOT
from .cand_families import dedup


def driver_close(b: pd.DataFrame, sym: str, key: str) -> np.ndarray:
    """Driver close on the gold minute grid (last value at most 2 minutes old). A 1-minute return larger than
    10x its rolling 60-minute median absolute return is treated as a bad tick (the price is held)."""
    parts = [pd.read_parquet(DRIVERS_ROOT / sub / f"{sym}_M1.parquet", columns=["close"])
             for sub in ("processed/drivers", "lockbox/drivers")]
    d = pd.concat(parts)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    d.index = d.index.as_unit("ns")
    d = guard(d, through="SEMI_HOLDOUT", key=key, purpose=f"CAND LAB round 8 [{sym}]")["close"]
    r = np.log(d).diff()
    med = r.abs().rolling(60, min_periods=20).median().shift(1)
    bad = r.abs() > 10 * med
    d = d.where(~bad).ffill()
    return d.reindex(b.index.as_unit("ns"), method="ffill", tolerance=pd.Timedelta(minutes=2)).to_numpy()


def _z_move(x: np.ndarray, n: int) -> np.ndarray:
    lx = pd.Series(np.log(x))
    sd = lx.diff().rolling(1440, min_periods=600).std().shift(1) * np.sqrt(n)
    return ((lx - lx.shift(n)) / sd).to_numpy()


def silver_gap(b: pd.DataFrame, key: str, n: int = 30, z: float = 2.0) -> pd.DataFrame:
    """Gold vs silver over the last n minutes: residual = gold move - beta * silver move (beta from the past
    5 days of 1-minute returns). Residual z <= -z (gold lagged silver) -> buy gold; >= z -> sell."""
    s = driver_close(b, "SILVER", key)
    lg, ls = pd.Series(np.log(b["close"].to_numpy())), pd.Series(np.log(s))
    rg, rs = lg.diff(), ls.diff()
    w = 1440 * 5
    beta = (rg.rolling(w, min_periods=w // 3).cov(rs) / rs.rolling(w, min_periods=w // 3).var()).shift(1)
    res = (lg - lg.shift(n)) - beta * (ls - ls.shift(n))
    sd = (rg - beta * rs).rolling(1440, min_periods=600).std().shift(1) * np.sqrt(n)
    zz = (res / sd).to_numpy()
    m = np.flatnonzero(np.abs(zz) >= z)
    return dedup(pd.DataFrame({"m": m, "side": -np.sign(zz[m]).astype(int)}), b, 30)


def haven_flow(b: pd.DataFrame, key: str, sym: str, sign: int, n: int = 15, z: float = 2.5,
               lag_max: float = 0.3) -> pd.DataFrame:
    """A driver moved hard over n minutes (z >= z) and gold has not yet reacted (< lag_max ATR in the expected
    direction): trade gold in the expected direction = sign * driver direction.
    S&P 500 falls -> gold up (sign -1); USD/JPY falls (yen up) -> gold up (sign -1)."""
    zz = _z_move(driver_close(b, sym, key), n)
    c, a = b["close"].to_numpy(), b["atr"].to_numpy()
    gm = (c - np.r_[np.full(n, np.nan), c[:-n]]) / a
    side = sign * np.sign(zz)
    hit = (np.abs(zz) >= z) & (side * gm < lag_max)
    m = np.flatnonzero(hit & np.isfinite(zz))
    return dedup(pd.DataFrame({"m": m, "side": side[m].astype(int)}), b, 30)


def london_fix(b: pd.DataFrame, fix: str = "15:00", look: int = 60, k: float = 0.5, fade: bool = True) -> pd.DataFrame:
    """London gold fixing (10:30 AM / 15:00 PM London time): move over the `look` minutes into the fix >= k ATR_H1
    -> at the fix, trade against it (fade) or with it."""
    lon = b.index.tz_convert("Europe/London")
    mod = lon.hour * 60 + lon.minute
    hh, mm = map(int, fix.split(":"))
    fx = hh * 60 + mm
    c, a = b["close"].to_numpy(), b["atr"].to_numpy()
    t = b.index
    i1 = np.flatnonzero(mod == fx - 1)                       # minute closing at the fix
    i0 = t.searchsorted(t[i1] - pd.Timedelta(minutes=look))
    ok = (t[i0] == t[i1] - pd.Timedelta(minutes=look))
    i0, i1 = i0[ok], i1[ok]
    mv = (c[i1] - c[i0]) / a[i1]
    sel = np.abs(mv) >= k
    side = np.sign(mv[sel]).astype(int) * (-1 if fade else 1)
    return pd.DataFrame({"m": i1[sel], "side": side})


def spread_shock(b: pd.DataFrame, x_wide: float = 3.0, k: float = 1.0) -> pd.DataFrame:
    """Liquidity vacuum: the spread was >= x_wide times its 60-minute median at some minute in the last 15, price
    moved >= k ATR_H1 over those 15 minutes, and the spread is now back to <= 1.5x -> fade the move."""
    sp = b["spread_f"].astype(float)
    med = sp.rolling(60, min_periods=30).median().shift(1)
    wide = (sp >= x_wide * med).astype(float).rolling(15).max().to_numpy() > 0
    norm = (sp <= 1.5 * med).to_numpy()
    c, a = b["close"].to_numpy(), b["atr"].to_numpy()
    mv = (c - np.r_[np.full(15, np.nan), c[:-15]]) / a
    hit = wide & norm & (np.abs(mv) >= k)
    m = np.flatnonzero(hit)
    return dedup(pd.DataFrame({"m": m, "side": -np.sign(mv[m]).astype(int)}), b, 60)


def autocorr_switch(b: pd.DataFrame, ac_min: float = 0.05, k: float = 0.5) -> pd.DataFrame:
    """Self-switching rule on M5 closes: lag-1 autocorrelation of M5 returns over the past 2 days (completed bars).
    If > +ac_min the market is trending -> follow the last 30-minute move; if < -ac_min it is reverting -> fade it.
    Checked every 30 minutes when the 30-minute move is >= k ATR_H1."""
    from .cand_families2 import tf_bars
    q = tf_bars(b, "5min")
    r = q["c"].pct_change()
    ac = r.rolling(576, min_periods=300).corr(r.shift(1)).to_numpy()   # 2 days of M5 bars
    m = q["m"].to_numpy()
    c, a = b["close"].to_numpy(), b["atr"].to_numpy()
    mv = (c[m] - np.r_[np.full(6, np.nan), c[m][:-6]]) / a[m]
    on_30 = (q.index.minute % 30) == 25                                 # bar closing on :00 / :30
    big = np.abs(mv) >= k
    trend = on_30 & big & (ac > ac_min)
    revert = on_30 & big & (ac < -ac_min)
    s = pd.concat([pd.DataFrame({"m": m[trend], "side": np.sign(mv[trend]).astype(int)}),
                   pd.DataFrame({"m": m[revert], "side": -np.sign(mv[revert]).astype(int)})])
    return s.sort_values("m").reset_index(drop=True)
