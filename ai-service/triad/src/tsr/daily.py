"""Daily bias / trend-day dataset for gold.

Decision point: the close of the 01:59 New York bar (end of the Asia session, just before London).
Everything in the feature row is known at that moment. Labels describe the rest of the trading day,
up to the close of the 16:54 NY bar:
  dir_up     = rest-of-day move > 0
  trend_day  = |rest-of-day move| ≥ TREND_ATR × daily ATR (completed days only)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .levels import day_end_utc, htf_atr

DECISION_MINS = 8 * 60 - 1      # bar 01:59 NY (minutes since the 18:00 NY reopen)
EXIT_MINS = 22 * 60 + 54        # bar 16:54 NY
TREND_ATR = 0.6


def build_daily(bars: pd.DataFrame, lv: pd.DataFrame, arr: dict, cal: pd.DataFrame | None = None,
                require_exit: bool = True) -> pd.DataFrame:
    """require_exit=False keeps days whose 16:54 NY bar does not exist yet (live use): labels are NaN there."""
    mins = lv["mins"].to_numpy()
    day = lv["day"].to_numpy()
    pos = np.arange(len(bars))
    dec = pd.Series(pos[mins == DECISION_MINS], index=day[mins == DECISION_MINS])
    ext = pd.Series(pos[mins == EXIT_MINS], index=day[mins == EXIT_MINS])
    dec = dec[~dec.index.duplicated()]
    ext = ext[~ext.index.duplicated()]
    d = pd.DataFrame({"i": dec}).join(pd.DataFrame({"x": ext}), how="inner" if require_exit else "left")
    i = d.i.to_numpy()
    has_x = d.x.notna().to_numpy()
    x = np.where(has_x, d.x.fillna(0).to_numpy(), i).astype(int)
    c, h, l, o = (bars[k].to_numpy() for k in ("close", "high", "low", "open"))
    atr_d1 = arr["atr_d1"][i]
    atr_h1 = arr["atr_h1"][i]

    # daily OHLC of completed days (for multi-day context)
    g = bars.groupby(day)
    daily = pd.DataFrame({"o": g.open.first(), "h": g.high.max(), "l": g.low.min(), "c": g.close.last(),
                          "tv": g.tick_volume.sum()})
    prev = daily.shift(1)
    ema20 = daily.c.ewm(span=20, adjust=False).mean().shift(1)
    ema50 = daily.c.ewm(span=50, adjust=False).mean().shift(1)
    c5 = daily.c.shift(6)
    c20 = daily.c.shift(21)
    P = lambda s: s.reindex(d.index).to_numpy()  # noqa: E731  (value for the current day, from completed days)

    asia_o = arr["day_open"][i]
    asia_h, asia_l = arr["day_high"][i], arr["day_low"][i]
    f = pd.DataFrame(index=d.index)
    f["dow"] = pd.DatetimeIndex(d.index).day_of_week
    f["vol_regime"] = arr["vol_regime"][i]
    f["h1_vs_d1_atr"] = atr_h1 / atr_d1
    f["prev_ret"] = (P(prev.c) - P(prev.o)) / atr_d1
    f["prev_range"] = (P(prev.h) - P(prev.l)) / atr_d1
    f["prev_close_pos"] = (P(prev.c) - P(prev.l)) / np.maximum(P(prev.h) - P(prev.l), 1e-9)
    f["ret_5d"] = (P(prev.c) - P(c5)) / atr_d1
    f["ret_20d"] = (P(prev.c) - P(c20)) / atr_d1
    f["vs_ema20"] = (c[i] - P(ema20)) / atr_d1
    f["vs_ema50"] = (c[i] - P(ema50)) / atr_d1
    f["asia_ret"] = (c[i] - asia_o) / atr_d1
    f["asia_range"] = (asia_h - asia_l) / atr_d1
    f["asia_close_pos"] = (c[i] - asia_l) / np.maximum(asia_h - asia_l, 1e-9)
    f["asia_tickvol_rel"] = bars.tick_volume.astype("float64").groupby(day).cumsum().to_numpy()[i] / P(prev.tv.rolling(20).mean())
    f["to_pdh"] = (arr["pdh"][i] - c[i]) / atr_d1
    f["to_pdl"] = (c[i] - arr["pdl"][i]) / atr_d1
    f["to_pwh"] = (arr["pwh"][i] - c[i]) / atr_d1
    f["to_pwl"] = (c[i] - arr["pwl"][i]) / atr_d1
    f["slope_h4"] = (arr["ema20_h4"][i] - arr["ema20_h4_prev"][i]) / atr_h1
    f["trend_h1"] = (c[i] - arr["ema50_h1"][i]) / atr_h1
    if cal is not None:  # scheduled USD high-impact events later today (times are public in advance)
        ev = cal[(cal.currency == "USD") & (cal.importance >= 3)]
        t_dec = bars.index[i] + pd.Timedelta(minutes=1)
        t_end = day_end_utc(pd.DatetimeIndex(d.index), minutes_before=5)   # 16:55 NY = close of the 16:54 bar
        ts = np.sort(ev.ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]"))
        a = np.searchsorted(ts, t_dec.tz_localize(None).to_numpy("datetime64[ns]"))
        b = np.searchsorted(ts, t_end.tz_localize(None).to_numpy("datetime64[ns]"))
        f["usd_events_today"] = b - a
        names = ev.event.str.lower()
        big = ev[names.str.contains("nonfarm|cpi|interest rate decision")]
        tb = np.sort(big.ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]"))
        f["big_event_today"] = (np.searchsorted(tb, t_end.tz_localize(None).to_numpy("datetime64[ns]"))
                                - np.searchsorted(tb, t_dec.tz_localize(None).to_numpy("datetime64[ns]"))) > 0

    move = np.where(has_x, c[x] - c[i], np.nan)
    out = f.assign(i=i, x=np.where(has_x, x, -1), ts=bars.index[i], move_atr=move / atr_d1,
                   dir_up=np.where(has_x, (move > 0).astype(float), np.nan),
                   trend_day=np.where(has_x, (np.abs(move) >= TREND_ATR * atr_d1).astype(float), np.nan),
                   atr_d1=atr_d1, atr_h1=atr_h1)
    return out.dropna(subset=["atr_d1", "ret_20d"]).reset_index().rename(columns={"index": "day"})
