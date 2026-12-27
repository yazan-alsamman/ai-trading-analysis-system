"""Cross-asset features v1 (definitions in features/registry.py, group "cross").

Source: the owner's M1 driver files, read in place (settings.DRIVERS_ROOT; processed/ + lockbox/).
Index = bar open time in UTC, same clock as gold (audit: return correlation peaks at lag 0).
A driver bar that opens at t closes at t+1min, together with the gold bar of the same minute,
so at t_dec (close of gold bar i) the driver bar with the same open time is complete.
Each series is put on the gold M1 grid with the last value at or before that minute,
at most 5 minutes old; older -> NaN (no long forward fill).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..periods import guard
from ..settings import DRIVERS_ROOT

SYMBOLS = {"silver": "SILVER", "dxy": "DXY", "eurusd": "EURUSD", "usdjpy": "USDJPY", "spx": "USSPX500"}
STALE = pd.Timedelta(minutes=5)
DAY = 1440


def load_close(sym: str) -> pd.Series:
    parts = [pd.read_parquet(p, columns=["close"]) for sub in ("processed/drivers", "lockbox/drivers")
             if (p := DRIVERS_ROOT / sub / f"{sym}_M1.parquet").exists()]
    d = pd.concat(parts)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    d.index = d.index.as_unit("ns")
    d = guard(d, purpose=f"driver {sym}")             # DEV + VAL only
    return d["close"].astype(np.float64)


def on_grid(s: pd.Series, grid: pd.DatetimeIndex) -> pd.Series:
    """Last value with open time <= grid minute, at most STALE old."""
    return s.reindex(grid.as_unit("ns"), method="ffill", tolerance=STALE)


def _z(x: pd.Series, n: int) -> pd.Series:
    sd = x.diff().rolling(DAY, min_periods=DAY // 2).std()
    return (x - x.shift(n)) / (sd * np.sqrt(n))


def cross_features(b: pd.DataFrame, g: pd.DataFrame) -> pd.DataFrame:
    """b: prepare_bars output (gold M1, UTC). g: decision grid with column i."""
    i = g["i"].to_numpy()
    grid = b.index
    F: dict[str, np.ndarray] = {}
    gold = b["close"].astype(np.float64)
    gold.index = grid.as_unit("ns")
    raw = {}
    for k, sym in SYMBOLS.items():
        x = on_grid(load_close(sym), grid)
        raw[k] = x
        for n in (15, 60, 240):
            F[f"x_{k}_{n}"] = _z(x, n).to_numpy()[i]
    F["x_gold_silver_60"] = _z(gold, 60).to_numpy()[i] - F["x_silver_60"]
    F["x_corr_dxy_240"] = gold.diff().rolling(240, min_periods=120).corr(raw["dxy"].diff()).to_numpy()[i]
    F["x_spx_avail"] = raw["spx"].notna().to_numpy()[i].astype(np.float64)
    out = pd.DataFrame(F, index=g.index).astype(np.float32)
    return out.replace([np.inf, -np.inf], np.nan)
