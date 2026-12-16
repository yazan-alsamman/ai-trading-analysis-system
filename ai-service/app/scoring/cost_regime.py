"""Gold's cost regime for the user (``docs/vol/COST_REGIME.md``): information only.

The share of a typical hour's move that the trading cost takes, averaged over the last 20 New
York weekdays. The rule comes from TRIAD's regime alarm (Fadi's other research project,
``D:\\trading_senior\\docs\\REGIME_GATE.md``): its model-picked trend books lost in 2019-2023
and earned from 2024, and the 20-day cost / ATR(1h) never fell to 0.03 before April 2024.

For day d (a New York weekday): cost_d = the median spread of d's 15m bars + the commission;
atr_d = the mean true range of the last 14 1h bars closed by 16:00 New York on d (1h bars built
from the 15m bars); x_d = cost_d / atr_d. The regime at ``as_of`` is the mean of x over the last
20 days before ``as_of``'s New York date with a value: ``low_cost`` at or below 0.03, otherwise
``high_cost``. **It changes no setup, state, size or abstention.** Nothing reads a clock, a random
source or a file."""

from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

NY = "America/New_York"
DAYS = 20
ATR_BARS = 14
AT_MIN = 16 * 60  # 16:00 New York
THRESHOLD = 0.03
VERSION = "cost-regime-v1"


class CostRegime(BaseModel):
    """Cost / ATR(1h), 20-day mean. Information, not advice."""

    status: Literal["ok", "insufficient_history", "missing_spread", "not_supported"]
    version: str = VERSION
    cost_atr: float | None = None  # 20-day mean of (spread + commission) / ATR(1h)
    threshold: float = THRESHOLD
    state: Literal["low_cost", "high_cost"] | None = None
    atr_1h_usd: float | None = None  # 20-day mean ATR(1h) at 16:00 New York
    cost_usd: float | None = None  # 20-day mean of median spread + commission
    days: int = 0


def daily(m: pd.DataFrame, commission: float) -> pd.DataFrame:
    """One row per New York weekday: ``cost``, ``atr`` and ``x`` (NaN where unknown). ``m``: 15m
    bars with ``ts_utc`` (open, UTC), ``high``, ``low``, ``close``, ``spread`` (price units)."""
    ts = pd.DatetimeIndex(m["ts_utc"])
    ny = ts.tz_convert(NY)
    wk = ny.day_of_week < 5
    day = ny.tz_localize(None).normalize()
    spread = pd.Series(m["spread"].to_numpy(float), index=day)[wk]
    cost = spread.groupby(level=0).median() + commission
    # 1h bars from the 15m bars (New York offsets are whole hours), closed ones only
    h = pd.DataFrame({"high": m["high"].to_numpy(float), "low": m["low"].to_numpy(float),
                      "close": m["close"].to_numpy(float)}, index=ts.floor("1h"))  # fmt: skip
    h1 = h.groupby(level=0).agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    pc = h1["close"].shift(1)
    tr = np.maximum(h1["high"] - h1["low"],
                    np.maximum((h1["high"] - pc).abs(), (h1["low"] - pc).abs()))  # fmt: skip
    atr = tr.rolling(ATR_BARS).mean()
    close_ny = (h1.index + pd.Timedelta(hours=1)).tz_convert(NY)
    rows = []
    for d in cost.index:
        cut = (d + pd.Timedelta(minutes=AT_MIN)).tz_localize(NY)
        ok = close_ny <= cut
        a = float(atr[ok].iloc[-1]) if ok.any() else np.nan
        rows.append((d, float(cost[d]), a))
    out = pd.DataFrame(rows, columns=["day", "cost", "atr"]).set_index("day")
    out["x"] = out["cost"] / out["atr"]
    return out


def regime(m: pd.DataFrame, as_of: pd.Timestamp, commission: float | None) -> CostRegime:
    """The regime at ``as_of`` (UTC) from the 15m bars closed by then."""
    if commission is None:
        return CostRegime(status="not_supported")
    close = pd.DatetimeIndex(m["ts_utc"]) + pd.Timedelta(minutes=15)
    m = m[np.asarray(close <= as_of)]
    if m.empty:
        return CostRegime(status="insufficient_history")
    d = daily(m, commission)
    today = as_of.tz_convert(NY).tz_localize(None).normalize()
    d = d[(d.index < today)]
    if d["cost"].isna().tail(DAYS).any():
        return CostRegime(status="missing_spread")
    d = d[np.isfinite(d["x"])].tail(DAYS)
    if len(d) < DAYS:
        return CostRegime(status="insufficient_history", days=len(d))
    x = float(d["x"].mean())
    return CostRegime(
        status="ok",
        cost_atr=round(x, 4),
        state="low_cost" if x <= THRESHOLD + 1e-12 else "high_cost",
        atr_1h_usd=round(float(d["atr"].mean()), 2),
        cost_usd=round(float(d["cost"].mean()), 3),
        days=len(d),
    )
