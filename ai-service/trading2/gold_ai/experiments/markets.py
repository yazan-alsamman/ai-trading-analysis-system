"""Other markets for the zones engine (owner choice 2026-12-11: "Yes, multiple markets").

Source: the owner's M1 files, read in place (settings.DRIVERS_ROOT, processed/ + lockbox/), cut at the end of
SEMI_HOLDOUT (2026-11-05) through the same keyed guard as gold. Timestamps are UTC (bar open).
Prices are bid; buys pay the bar spread.

Cost assumptions (FxPro Raw style, documented, not measured per market):
- spread: the bar's recorded spread (price units; zeros forward-filled) + 15% of the market's median spread as safety.
- commission per round trip as a fraction of price: FX 7e-5 ($3.5 per side per 100k), silver 3e-5 (gold-like),
  indices and bitcoin 0 (spread-only accounts).
- no new entry when the spread is above 3x the market's median spread.
DXY is left out (close prices only).

Bad-tick cleaning (found 2026-12-11: indices 2018-2022 have 1-8 one-minute spikes a day, and the model learned them,
IC 0.27): a wick longer than SPIKE_X times the median bar range of the previous 60 minutes is cut back to the
bar's body. Only past bars set the threshold. Gold's own file is not touched.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.calendar import add_calendar, news_block
from ..periods import guard
from ..settings import DRIVERS_ROOT, SERVER_TZ

COMM_FRAC = {"SILVER": 3e-5, "EURUSD": 7e-5, "GBPUSD": 7e-5, "USDJPY": 7e-5, "USDCAD": 7e-5, "USDCHF": 7e-5,
             "USDSEK": 7e-5, "USNDAQ100": 0.0, "USSPX500": 0.0, "BITCOIN": 0.0}
SAFETY, MAX_SPREAD_X, SPIKE_X = 0.15, 3.0, 8.0


def clean_spikes(m: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Cut abnormal wicks. Returns the cleaned bars and the share of bars changed."""
    rng = (m["high"] - m["low"]).rolling(60, min_periods=10).median().shift(1).bfill()
    body_hi = m[["open", "close"]].max(axis=1)
    body_lo = m[["open", "close"]].min(axis=1)
    cap = SPIKE_X * rng
    hi_bad = (m["high"] - body_hi) > cap
    lo_bad = (body_lo - m["low"]) > cap
    out = m.copy()
    out["high"] = np.where(hi_bad, body_hi, m["high"])
    out["low"] = np.where(lo_bad, body_lo, m["low"])
    return out, float((hi_bad | lo_bad).mean())


def load_market(sym: str, key: str, purpose: str) -> tuple[pd.DataFrame, float, float, float]:
    """Bars ready for the zones engine + (commission fraction of price, fixed commission, max spread)."""
    parts = [pd.read_parquet(DRIVERS_ROOT / sub / f"{sym}_M1.parquet") for sub in ("processed/drivers", "lockbox/drivers")]
    m = pd.concat(parts)
    m = m[~m.index.duplicated(keep="last")].sort_index()
    m.index.name = "open_utc"
    m = guard(m, through="SEMI_HOLDOUT", key=key, purpose=f"{purpose} [{sym}]")
    m, changed = clean_spikes(m)
    print(f"  {sym}: wicks cut on {changed:.3%} of bars", flush=True)
    sp = m["spread"].where(m["spread"] > 0).ffill().bfill()
    m["spread_f"] = sp
    m["srv"] = m.index.tz_convert(SERVER_TZ).tz_localize(None)
    b = add_calendar(m)
    b["news_block"] = news_block(b.index)
    med = float(sp.median())
    b["spread_px"] = sp + SAFETY * med
    return b, COMM_FRAC[sym], 0.0, MAX_SPREAD_X * med
