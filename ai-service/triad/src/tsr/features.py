"""Causal context features for event rows.

Every value describes the market at the CLOSE of the signal bar `i`, using bars ≤ i only.
Higher-timeframe series are stamped onto M1 bars only after their HTF bar has closed.
Directional features are multiplied by the trade side, so "+" always means "in the trade's favour".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .indicators import atr as m1_atr
from .levels import htf_atr

LEVEL_COLS = ["pdh", "pdl", "pwh", "pwl", "ash", "asl", "h4h", "h4l", "rnd_up", "rnd_dn"]


def _htf_close(bars: pd.DataFrame, rule: str) -> pd.Series:
    return bars["close"].resample(rule, label="left", closed="left").last().dropna()


def _stamp(s: pd.Series, rule: str, index: pd.DatetimeIndex) -> np.ndarray:
    s = s.copy()
    s.index = s.index + pd.Timedelta(rule)
    return s.reindex(index, method="ffill").to_numpy()


def context_arrays(bars: pd.DataFrame, lv: pd.DataFrame) -> dict[str, np.ndarray]:
    """Full-length bar arrays that event features are read from."""
    idx = bars.index
    c = bars["close"]
    a = {}
    a["atr_m1"] = m1_atr(bars, 14).to_numpy()
    a["atr_h1"] = htf_atr(bars, "1h", 24).to_numpy()
    # volatility regime: H1 ATR vs its median over the past ~20 trading days (480 H1 bars)
    h1 = bars.resample("1h", label="left", closed="left").agg(
        {"high": "max", "low": "min", "close": "last"}).dropna()
    pc = h1["close"].shift()
    tr = np.maximum(h1["high"] - h1["low"], np.maximum((h1["high"] - pc).abs(), (h1["low"] - pc).abs()))
    h1_atr = tr.ewm(alpha=1 / 24, adjust=False, min_periods=24).mean()
    a["vol_regime"] = _stamp(h1_atr / h1_atr.rolling(480, min_periods=100).median(), "1h", idx)
    a["ema50_h1"] = _stamp(_htf_close(bars, "1h").ewm(span=50, adjust=False).mean(), "1h", idx)
    e4 = _htf_close(bars, "4h").ewm(span=20, adjust=False).mean()
    a["ema20_h4"] = _stamp(e4, "4h", idx)
    a["ema20_h4_prev"] = _stamp(e4.shift(3), "4h", idx)

    # trading-day aggregates known so far
    day = lv["day"].to_numpy()
    g = bars.groupby(day)
    a["day_open"] = g["open"].transform("first").to_numpy()
    a["day_high"] = g["high"].cummax().to_numpy()
    a["day_low"] = g["low"].cummin().to_numpy()
    daily = bars.groupby(day).agg(o=("open", "first"), h=("high", "max"), l=("low", "min"), c=("close", "last"))
    dpc = daily["c"].shift()
    dtr = np.maximum(daily["h"] - daily["l"], np.maximum((daily["h"] - dpc).abs(), (daily["l"] - dpc).abs()))
    prev = pd.DataFrame({"atr_d1": dtr.ewm(alpha=1 / 14, adjust=False, min_periods=5).mean(),
                         "prev_ret": daily["c"] - daily["o"]}).shift(1)  # completed days only
    a["atr_d1"] = prev["atr_d1"].reindex(day).to_numpy()
    a["prev_day_ret"] = prev["prev_ret"].reindex(day).to_numpy()

    for n in (15, 60, 240):
        a[f"close_lag{n}"] = c.shift(n).to_numpy()
    tv = bars["tick_volume"].astype("float64")
    a["tickvol_rel"] = (tv / tv.rolling(60, min_periods=20).mean()).to_numpy()
    a["spread_rel"] = (bars["spread"] / bars["spread"].rolling(1440, min_periods=200).median()).to_numpy()
    for col in LEVEL_COLS + ["mins"]:
        a[col] = lv[col].to_numpy()
    for col in ("open", "high", "low", "close"):
        a[col] = bars[col].to_numpy()
    a["hour"] = idx.hour.to_numpy()
    a["dow"] = lv["day"].dt.day_of_week.to_numpy()
    return a


def driver_arrays(index: pd.DatetimeIndex, gold_close: pd.Series, drivers: dict[str, pd.Series],
                  horizons=(15, 60, 240)) -> dict[str, np.ndarray]:
    """z-scored moves of each driver over each horizon, aligned to gold's M1 bars (≤5 min ffill).
    A move is log-return over n minutes divided by the 1-min return std of the past day × sqrt(n)."""
    out = {}
    series = {"gold": gold_close, **drivers}
    for name, s in series.items():
        s = s.reindex(index, method="ffill", limit=5) if name != "gold" else s
        lr = np.log(s)
        sd = lr.diff().rolling(1440, min_periods=300).std()
        for n in horizons:
            out[f"{name}_z{n}"] = ((lr - lr.shift(n)) / (sd * np.sqrt(n))).to_numpy()
    return out


def news_features(cal: pd.DataFrame, sig_ts: pd.DatetimeIndex, side: np.ndarray,
                  currencies=("USD",), min_importance: int = 3) -> pd.DataFrame:
    """Scheduled times are public in advance, so 'minutes to next event' is causal.
    Released numbers (impact) are used only for events at or before the signal bar's close."""
    ev = cal[cal.currency.isin(currencies) & (cal.importance >= min_importance)]
    ev = ev.groupby("ts").agg(impact=("impact", lambda x: np.sign((x == 1).sum() - (x == 2).sum()))).reset_index()
    t_ev = ev.ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]")
    t = (sig_ts + pd.Timedelta(minutes=1)).tz_convert("UTC").tz_localize(None).to_numpy("datetime64[ns]")  # bar close
    nxt = np.searchsorted(t_ev, t, side="left")  # an event AT the bar close is still "upcoming"
    prv = nxt - 1
    big = 24 * 60.0
    mins_to = np.where(nxt < len(t_ev), (t_ev[np.minimum(nxt, len(t_ev) - 1)] - t) / np.timedelta64(1, "m"), big)
    mins_since = np.where(prv >= 0, (t - t_ev[np.maximum(prv, 0)]) / np.timedelta64(1, "m"), big)
    last_impact = np.where(prv >= 0, ev.impact.to_numpy()[np.maximum(prv, 0)], 0)
    recent = mins_since <= 120
    return pd.DataFrame({
        "news_mins_to": np.minimum(mins_to, big),
        "news_mins_since": np.minimum(mins_since, big),
        # impact 1 = good for USD = bad for gold longs; + means the news favours the trade
        "news_favours": np.where(recent, -last_impact * side, 0),
    })


def next_news_utc(cal: pd.DataFrame, after: pd.DatetimeIndex, currencies=("USD",),
                  min_importance: int = 3) -> pd.DatetimeIndex:
    sel = cal.loc[cal.currency.isin(currencies) & (cal.importance >= min_importance), "ts"]
    ev = np.sort(sel.dt.tz_convert("UTC").dt.tz_localize(None).unique().astype("datetime64[ns]"))
    a = after.tz_convert("UTC").tz_localize(None).to_numpy("datetime64[ns]")
    j = np.searchsorted(ev, a, side="right")
    out = np.where(j < len(ev), ev[np.minimum(j, len(ev) - 1)], np.datetime64("NaT", "ns"))
    return pd.DatetimeIndex(out).tz_localize("UTC")


def driver_features(d: dict[str, np.ndarray], i: np.ndarray, side: np.ndarray) -> pd.DataFrame:
    s = side.astype("float64")
    f = {}
    for n in (15, 60, 240):
        if f"DXY_z{n}" in d:
            f[f"dxy_against_{n}"] = -s * d[f"DXY_z{n}"][i]        # + = dollar moving in gold's favour
        if f"SILVER_z{n}" in d:
            f[f"silver_lead_{n}"] = s * (d[f"SILVER_z{n}"][i] - d[f"gold_z{n}"][i])
        if f"SPX_z{n}" in d:
            f[f"spx_{n}"] = s * d[f"SPX_z{n}"][i]
    return pd.DataFrame(f)


def event_features(a: dict[str, np.ndarray], i: np.ndarray, side: np.ndarray, level: np.ndarray,
                   group_code: np.ndarray, breaks_before: np.ndarray) -> pd.DataFrame:
    s = side.astype("float64")
    c, o, h, l = a["close"][i], a["open"][i], a["high"][i], a["low"][i]
    ah1, am1, ad1 = a["atr_h1"][i], a["atr_m1"][i], a["atr_d1"][i]
    f = pd.DataFrame({
        "group": group_code, "side": side, "hour": a["hour"][i], "dow": a["dow"][i], "mins": a["mins"][i],
        "vol_regime": a["vol_regime"][i],
        "m1_vs_h1_atr": am1 / ah1,
        "h1_vs_d1_atr": ah1 / ad1,
        "day_range_rel": (a["day_high"][i] - a["day_low"][i]) / ad1,
        "day_move": s * (c - a["day_open"][i]) / ad1,
        "prev_day_ret": s * a["prev_day_ret"][i] / ad1,
        "trend_h1": s * (c - a["ema50_h1"][i]) / ah1,
        "trend_h4": s * (c - a["ema20_h4"][i]) / ad1,
        "slope_h4": s * (a["ema20_h4"][i] - a["ema20_h4_prev"][i]) / ah1,
        "break_strength": s * (c - level) / am1,
        "break_body": s * (c - o) / np.maximum(h - l, 1e-9),
        "tickvol_rel": a["tickvol_rel"][i],
        "spread_rel": a["spread_rel"][i],
        "breaks_before": breaks_before,
    })
    for n in (15, 60, 240):
        f[f"mom_{n}"] = s * (c - a[f"close_lag{n}"][i]) / ah1
    pdh, pdl = a["pdh"][i], a["pdl"][i]
    pos = (c - pdl) / np.maximum(pdh - pdl, 1e-9)
    f["pos_in_prev_day"] = np.where(s > 0, pos, 1 - pos)
    # room: distance to the nearest known level ahead of the trade, in H1 ATRs (capped)
    lv_mat = np.column_stack([a[col][i] for col in LEVEL_COLS])
    ahead = (lv_mat - c[:, None]) * s[:, None]
    ahead[~(ahead > 0)] = np.inf
    f["room"] = np.minimum(ahead.min(axis=1) / ah1, 5.0)
    return f
