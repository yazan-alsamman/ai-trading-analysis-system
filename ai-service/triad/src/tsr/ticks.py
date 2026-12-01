"""Tick data helpers (FxPro MT5 GOLD ticks in data/ticks/GOLD/<day>.parquet, UTC, bid/ask/spread).

minute_stats(): one row per UTC minute with bid and mid OHLC, tick spread min / mean / max and quote count.
Cached in data/ticks/GOLD_minutes.parquet (rebuilt when the number of day files changes).
spike_times(): minutes whose MAX tick spread ≥ T × its causal baseline (median of the same NY minute-of-day over
the previous 10 trading days), rising edge, at least `gap` minutes apart. Known at the close of that minute.
"""
from __future__ import annotations

import glob

import numpy as np
import pandas as pd

from . import config

TICKS = config.DATA / "ticks" / "GOLD"
CACHE = config.DATA / "ticks" / "GOLD_minutes.parquet"


def minute_stats() -> pd.DataFrame:
    files = sorted(glob.glob(str(TICKS / "*.parquet")))
    if CACHE.exists():
        m = pd.read_parquet(CACHE)
        if m.attrs.get("n_files") == len(files) or len(np.unique(m.index.date)) >= len(files):
            return m
    parts = []
    for f in files:
        tk = pd.read_parquet(f).sort_index()
        tk = tk[~tk.index.duplicated()]
        tk["mid"] = (tk.bid + tk.ask) / 2
        g = tk.resample("1min")
        parts.append(pd.DataFrame({
            "open": g.bid.first(), "high": g.bid.max(), "low": g.bid.min(), "close": g.bid.last(),
            "mid_open": g.mid.first(), "mid_high": g.mid.max(), "mid_low": g.mid.min(), "mid_close": g.mid.last(),
            "n": g.bid.count(), "s_min": g.spread.min(), "s_mean": g.spread.mean(), "s_max": g.spread.max()}).dropna())
    m = pd.concat(parts).sort_index()
    m = m[~m.index.duplicated()]
    m.attrs["n_files"] = len(files)
    m.to_parquet(CACHE)
    return m


def ny_minutes(idx: pd.DatetimeIndex) -> tuple[np.ndarray, np.ndarray]:
    ny = idx.tz_convert("America/New_York")
    mins = ((ny.hour * 60 + ny.minute) - 18 * 60) % 1440
    day = (ny + pd.Timedelta(hours=6)).normalize().tz_localize(None)
    return np.asarray(mins), np.asarray(day)


def spread_rel(m: pd.DataFrame, col: str = "s_max", lookback: int = 10) -> np.ndarray:
    mins, day = ny_minutes(m.index)
    grid = pd.DataFrame({"d": day, "m": mins, "v": m[col].to_numpy()}).pivot_table(index="d", columns="m", values="v")
    bg = grid.rolling(lookback, min_periods=5).median().shift(1).stack().rename("b")
    base = pd.DataFrame({"d": day, "m": mins}).join(bg, on=["d", "m"])["b"].to_numpy()
    return m[col].to_numpy() / base


def spike_times(m: pd.DataFrame, T: float, gap: int = 30, rel: np.ndarray | None = None) -> pd.DatetimeIndex:
    rel = spread_rel(m) if rel is None else rel
    prev = np.r_[np.nan, rel[:-1]]
    i = np.flatnonzero((rel >= T) & ~(prev >= T))
    keep, last = [], None
    for x in i:
        t = m.index[x]
        if last is None or (t - last) >= pd.Timedelta(minutes=gap):
            keep.append(t)
            last = t
    return pd.DatetimeIndex(keep)
