"""Shared setup for the geometry studies: DEV market arrays and the generic
candidate set (every M5 close in trading hours, both sides), with causal
volatility scalers and structure levels. Cached to out/cands_dev.parquet.

Never touches HOLDOUT: everything is cut at PERIODS['DEV'][1]."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "research"))
import os  # noqa: E402
os.chdir(ROOT)

from engine.config import Costs, PERIODS  # noqa: E402
from engine.data import load_market  # noqa: E402
from label import Market, htf_atr_at, m5_close_positions, seasonal_hour_range as _shr  # noqa: E402

OUT = HERE / "out"
OUT.mkdir(exist_ok=True)
TRADE_HOURS = [3, 4, 5] + list(range(8, 22))      # PHASE_A allowed entry hours (server)
DEV_END = PERIODS["DEV"][1]


def dev_frame(spread_model: str = "recorded") -> pd.DataFrame:
    return load_market(Costs(spread_model=spread_model), end=DEV_END)


def seasonal_hour_range(df: pd.DataFrame, pos: np.ndarray, days: int = 20) -> np.ndarray:
    """Mean H1 high-low range of the same clock hour over the previous `days` trading days
    (strictly before today). Causal; MQL5: loop over iHigh/iLow(PERIOD_H1) of past days."""
    h = df.resample("1h", label="left", closed="left").agg({"high": "max", "low": "min"}).dropna()
    h["rng"] = h["high"] - h["low"]
    h["hour"] = h.index.hour
    h["day"] = h.index.normalize()
    piv = h.pivot_table(index="day", columns="hour", values="rng")
    exp = piv.rolling(days, min_periods=10).mean().shift(1)     # previous days only
    t = df.index[pos]
    d = t.normalize()
    out = exp.stack().rename("v")
    key = pd.MultiIndex.from_arrays([d, t.hour])
    return out.reindex(key).to_numpy()


def build_candidates(df: pd.DataFrame) -> pd.DataFrame:
    pos = m5_close_positions(df)
    pos = pos[pos + 1 < len(df)]
    t = df.index[pos]
    keep = np.isin(t.hour, TRADE_HOURS)
    pos = pos[keep]
    t = df.index[pos]
    c = pd.DataFrame({"pos": pos, "time": t, "year": t.year, "hour": t.hour, "dow": t.dayofweek})
    for rule, n, name in [("5min", 14, "atr_m5_14"), ("5min", 48, "atr_m5_48"), ("15min", 14, "atr_m15_14"),
                          ("15min", 48, "atr_m15_48"), ("1h", 14, "atr_h1_14"), ("1h", 24, "atr_h1_24")]:
        c[name] = htf_atr_at(df, rule, n, pos)
    c["atr_d20"] = df["atr_d"].to_numpy()[pos]
    c["seas_h1_20"] = seasonal_hour_range(df, pos)
    c["blend_m15_seas"] = np.sqrt(c["atr_m15_14"] * c["seas_h1_20"])
    # forward realized range of bid over the next 60 / 120 M1 bars (fill bar onwards)
    hi, lo = df["high"].to_numpy(), df["low"].to_numpy()
    tm = df.index.to_numpy()
    for h in (60, 120):
        fh = pd.Series(hi[::-1]).rolling(h, min_periods=h).max().to_numpy()[::-1]   # max hi[i..i+h-1]
        fl = pd.Series(lo[::-1]).rolling(h, min_periods=h).min().to_numpy()[::-1]
        j = pos + 1
        jj = np.minimum(j, len(df) - 1)
        rng = fh[jj] - fl[jj]
        end = np.minimum(j + h - 1, len(df) - 1)
        span = (tm[end] - tm[jj]) / np.timedelta64(1, "m")
        c[f"fwd_rng{h}"] = np.where((span <= h + 5) & (j + h - 1 < len(df)), rng, np.nan)
    # structure: extremes of the last 30 / 60 M1 bars including the signal bar
    for w in (30, 60):
        c[f"lo{w}"] = pd.Series(lo).rolling(w).min().to_numpy()[pos]
        c[f"hi{w}"] = pd.Series(hi).rolling(w).max().to_numpy()[pos]
    c["close"] = df["close"].to_numpy()[pos]
    c["spread_px"] = df["spread_px"].to_numpy()[np.minimum(pos + 1, len(df) - 1)]
    c["entry_ok"] = Market.from_frame(df, Costs()).entry_ok[np.minimum(pos + 1, len(df) - 1)]
    return c


def candidates(df: pd.DataFrame | None = None) -> pd.DataFrame:
    f = OUT / "cands_dev.parquet"
    if f.exists():
        return pd.read_parquet(f)
    c = build_candidates(df if df is not None else dev_frame())
    c.to_parquet(f)
    return c
