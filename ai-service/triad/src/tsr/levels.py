"""Session calendar and causal price levels on UTC M1 bars.

The trading day runs 18:00 → 17:00 New York, so day_id is the NY date on which the session ends.
Every level series gives the value that is known BEFORE bar i opens (NaN when not yet defined).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

NY = "America/New_York"
ASIA_MINUTES = 8 * 60  # 18:00–02:00 New York


def session_info(index: pd.DatetimeIndex) -> pd.DataFrame:
    ny = index.tz_convert(NY)
    shifted = (ny + pd.Timedelta(hours=6)).tz_localize(None)
    day = shifted.normalize()
    week = day - pd.to_timedelta(day.day_of_week, unit="D")  # Monday of the trading week
    mins = ((ny.hour - 18) % 24) * 60 + ny.minute            # minutes since 18:00 NY reopen
    return pd.DataFrame({"day": day, "week": week, "mins": np.asarray(mins)}, index=index)


def day_end_utc(days: pd.Series | pd.DatetimeIndex, minutes_before: int = 5) -> pd.DatetimeIndex:
    """UTC timestamp `minutes_before` minutes ahead of the 17:00 NY close of each trading day."""
    local = pd.DatetimeIndex(days) + pd.Timedelta(hours=17) - pd.Timedelta(minutes=minutes_before)
    return local.tz_localize(NY).tz_convert("UTC")


def _prev_period_hl(bars: pd.DataFrame, key: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    g = bars.groupby(key.to_numpy())
    hl = pd.DataFrame({"h": g["high"].max(), "l": g["low"].min()}).sort_index()
    prev = hl.shift(1)
    return (prev["h"].reindex(key.to_numpy()).to_numpy(), prev["l"].reindex(key.to_numpy()).to_numpy())


def htf_atr(bars: pd.DataFrame, rule: str = "1h", n: int = 24) -> pd.Series:
    """ATR of completed higher-timeframe bars, stamped on M1 bars only after the HTF bar closes."""
    agg = bars.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = agg["close"].shift()
    tr = np.maximum(agg["high"] - agg["low"],
                    np.maximum((agg["high"] - pc).abs(), (agg["low"] - pc).abs()))
    a = tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    a.index = a.index + pd.Timedelta(rule)  # usable from the first minute after the HTF bar
    return a.reindex(bars.index, method="ffill")


def build_levels(bars: pd.DataFrame, round_step: float | str = 25.0) -> pd.DataFrame:
    s = session_info(bars.index)
    out = pd.DataFrame(index=bars.index)
    out["day"], out["week"], out["mins"] = s["day"], s["week"], s["mins"]

    out["pdh"], out["pdl"] = _prev_period_hl(bars, s["day"])
    out["pwh"], out["pwl"] = _prev_period_hl(bars, s["week"])

    # Asia range of the current day, active once the Asia window has closed
    in_asia = s["mins"] < ASIA_MINUTES
    asia = bars[in_asia.to_numpy()].groupby(s.loc[in_asia, "day"].to_numpy()).agg(h=("high", "max"), l=("low", "min"))
    active = ~in_asia.to_numpy()
    out["ash"] = np.where(active, asia["h"].reindex(s["day"].to_numpy()).to_numpy(), np.nan)
    out["asl"] = np.where(active, asia["l"].reindex(s["day"].to_numpy()).to_numpy(), np.nan)

    # previous completed 4-hour block of the session clock (18:00, 22:00, 02:00 ... NY)
    day_num = (s["day"] - pd.Timestamp("2000-01-01")).dt.days  # unit-safe day ordinal
    block = day_num * 6 + s["mins"] // 240
    out["h4h"], out["h4l"] = _prev_period_hl(bars, block)

    prev_close = bars["close"].shift()
    if isinstance(round_step, str) and round_step.startswith("pct:"):
        # price-relative grid: ≈ pct of price, snapped to a 1/2/5 × 10^n step (e.g. BTC at $100k → $1000)
        raw = prev_close * float(round_step[4:])
        mag = 10 ** np.floor(np.log10(raw))
        frac = raw / mag
        round_step = mag * np.select([frac < 1.5, frac < 3.5, frac < 7.5], [1.0, 2.0, 5.0], 10.0)
    out["rnd_up"] = np.ceil(prev_close / round_step) * round_step
    out["rnd_dn"] = np.floor(prev_close / round_step) * round_step
    step = pd.Series(round_step, index=out.index) if np.ndim(round_step) else round_step
    up_eq = out["rnd_up"] == prev_close
    dn_eq = out["rnd_dn"] == prev_close
    out.loc[up_eq, "rnd_up"] += step[up_eq] if np.ndim(round_step) else step
    out.loc[dn_eq, "rnd_dn"] -= step[dn_eq] if np.ndim(round_step) else step
    return out
