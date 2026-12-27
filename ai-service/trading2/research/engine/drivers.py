"""Cross-asset M1 data ("drivers") from the user's data folder D:/trading_senior/data.

Files are read in place; nothing is copied. Source timestamps are UTC. They are converted to
the broker server clock (Europe/Athens, naive) so they align with data/processed/gold_m1.parquet.
History  : processed/drivers/<SYM>_M1.parquet  2016-01 .. 2026-01-09
Extension: lockbox/drivers/<SYM>_M1.parquet    2026-01-11 .. 2026-11-23
Rows after `end` are dropped inside this function, so HOLDOUT (>= 2026-07-01) never reaches the
caller unless `end` is moved past it on purpose.

Symbols: DXY (close only), EURUSD, GBPUSD, USDJPY, USDCAD, USDCHF, USDSEK, SILVER,
USSPX500, USNDAQ100, BITCOIN.
"""
from __future__ import annotations

import os

import pandas as pd

from .config import PERIODS, SERVER_TZ

SRC = os.environ.get("DRIVERS_ROOT", "D:/trading_senior/data")
SYMBOLS = ["DXY", "EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF", "USDSEK", "SILVER",
           "USSPX500", "USNDAQ100", "BITCOIN"]


def load_driver(sym: str, start=None, end=None, cols=("open", "high", "low", "close")) -> pd.DataFrame:
    end = pd.Timestamp(end) if end is not None else PERIODS["RECENT"][1]
    parts = []
    for sub in ("processed/drivers", "lockbox/drivers"):
        p = f"{SRC}/{sub}/{sym}_M1.parquet"
        if os.path.exists(p):
            parts.append(pd.read_parquet(p))
    if not parts:
        raise FileNotFoundError(sym)
    d = pd.concat(parts)
    d = d[~d.index.duplicated(keep="last")].sort_index()
    d.index = d.index.tz_convert(SERVER_TZ).tz_localize(None)
    d.index.name = "time"
    keep = [c for c in cols if c in d.columns]
    d = d[keep]
    if start is not None:
        d = d[d.index >= pd.Timestamp(start)]
    return d[d.index <= end]


def load_drivers(symbols=None, start=None, end=None, field: str = "close") -> pd.DataFrame:
    """One column per symbol (default: close), on the union of minute timestamps (no fill)."""
    symbols = symbols or SYMBOLS
    return pd.concat({s: load_driver(s, start, end)[field] for s in symbols}, axis=1)
