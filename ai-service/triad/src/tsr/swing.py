"""Multi-day (swing) signal families, decided at the close of each trading day (17:00 NY rollover side).

Each generator returns an order table for tsr.backtest.simulate: market entry at the next bar's open,
stop = s × daily ATR (completed days), forced exit after `hold` calendar days, no TP.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def day_closes(bars: pd.DataFrame, lv: pd.DataFrame) -> pd.DataFrame:
    """One row per trading day: the last bar of the day and completed-day OHLC + ATR(14)."""
    day = lv["day"].to_numpy()
    pos = pd.Series(np.arange(len(bars))).groupby(day).max()
    g = bars.groupby(day)
    d = pd.DataFrame({"i": pos, "o": g.open.first(), "h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
    pc = d.c.shift()
    tr = np.maximum(d.h - d.l, np.maximum((d.h - pc).abs(), (d.l - pc).abs()))
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()  # includes today: known at today's close
    d["sma50"] = d.c.rolling(50).mean()
    d["sma200"] = d.c.rolling(200).mean()
    d["ts"] = bars.index[d.i.to_numpy()]
    return d.dropna(subset=["atr"])


def daily_atr_on_bars(bars: pd.DataFrame, d: pd.DataFrame) -> pd.Series:
    """Daily ATR stamped on M1 bars from the bar after each day's close (for ATR trailing stops)."""
    s = pd.Series(d.atr.to_numpy(), index=bars.index[np.minimum(d.i.to_numpy() + 1, len(bars) - 1)])
    s = s[~s.index.duplicated(keep="last")]
    return s.reindex(bars.index, method="ffill")


def donchian_regime(d: pd.DataFrame, n: int, hold: int, s: float, regime: str, shorts: bool) -> pd.DataFrame:
    """Donchian with a trend-regime gate. Longs need the regime to be 'up'; shorts (optional) need 'down'.
    regime: none | sma200 (close vs 200-day SMA) | cross (50-day SMA vs 200-day SMA)."""
    hi = d.h.shift(1).rolling(n).max()
    lo = d.l.shift(1).rolling(n).min()
    if regime == "none":
        up = pd.Series(True, index=d.index)
        down = up
    elif regime == "sma200":
        up, down = d.c > d.sma200, d.c < d.sma200
    else:
        up, down = d.sma50 > d.sma200, d.sma50 < d.sma200
    side = np.select([(d.c > hi) & up, (d.c < lo) & down & shorts], [1, -1], 0)
    return _orders(d, side, s, hold, f"DON{n}-{regime}{'-LS' if shorts else '-L'}")


def _orders(d: pd.DataFrame, side: np.ndarray, s: float, hold: int, family: str) -> pd.DataFrame:
    m = side != 0
    x = d[m]
    return pd.DataFrame({"ts": x.ts.to_numpy(), "side": side[m].astype(int), "entry_type": "market",
                         "sl_dist": s * x.atr.to_numpy(), "tp_r": np.nan,
                         "force_exit_ts": x.ts + pd.Timedelta(days=hold), "family": family})


def momentum(d: pd.DataFrame, lookback: int, hold: int, s: float) -> pd.DataFrame:
    """Time-series momentum: side = sign of the last `lookback` days' return."""
    side = np.sign(d.c - d.c.shift(lookback)).fillna(0).to_numpy()
    return _orders(d, side, s, hold, f"MOM{lookback}")


def donchian(d: pd.DataFrame, n: int, hold: int, s: float) -> pd.DataFrame:
    """Close above the prior n-day high → long; below the prior n-day low → short."""
    hi = d.h.shift(1).rolling(n).max()
    lo = d.l.shift(1).rolling(n).min()
    side = np.select([d.c > hi, d.c < lo], [1, -1], 0)
    return _orders(d, side, s, hold, f"DON{n}")


def reversal(d: pd.DataFrame, x: float, hold: int, s: float) -> pd.DataFrame:
    """Fade a large day: day move ≤ −x ATR → long; ≥ +x ATR → short."""
    move = (d.c - d.o) / d.atr.shift(1)
    side = np.select([move <= -x, move >= x], [1, -1], 0)
    return _orders(d, side, s, hold, f"REV{x}")
