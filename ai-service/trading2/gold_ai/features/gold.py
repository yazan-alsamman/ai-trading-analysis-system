"""Gold-only features v1 (definitions in features/registry.py). BUY view; SELL via registry.mirror."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.bars import asof, build_tf
from ..data.calendar import news_events

CAP = 720.0


def _rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _adx(b: pd.DataFrame, n: int = 14) -> tuple[pd.Series, pd.Series]:
    up = b["high"].diff()
    dn = -b["low"].diff()
    pdm = up.where((up > dn) & (up > 0), 0.0)
    mdm = dn.where((dn > up) & (dn > 0), 0.0)
    prev = b["close"].shift(1)
    tr = pd.concat([b["high"] - b["low"], (b["high"] - prev).abs(), (b["low"] - prev).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1 / n, adjust=False).mean() / atr
    mdi = 100 * mdm.ewm(alpha=1 / n, adjust=False).mean() / atr
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    return dx.ewm(alpha=1 / n, adjust=False).mean(), pdi - mdi


def _atr(b: pd.DataFrame, n: int = 14) -> pd.Series:
    prev = b["close"].shift(1)
    tr = pd.concat([b["high"] - b["low"], (b["high"] - prev).abs(), (b["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def _candle(tf: pd.DataFrame) -> pd.DataFrame:
    rng = (tf["high"] - tf["low"]).replace(0, np.nan)
    return pd.DataFrame({
        "body": (tf["close"] - tf["open"]) / rng,
        "uwick": (tf["high"] - tf[["open", "close"]].max(axis=1)) / rng,
        "lwick": (tf[["open", "close"]].min(axis=1) - tf["low"]) / rng,
        "range": tf["high"] - tf["low"],
        "avail_utc": tf["avail_utc"]}, index=tf.index)


def _minutes_to(events: np.ndarray, t: np.ndarray, forward: bool) -> np.ndarray:
    events = np.sort(events)
    if forward:
        p = np.searchsorted(events, t, side="left")
        ok = p < len(events)
        out = np.full(len(t), CAP)
        out[ok] = (events[p[ok]] - t[ok]) / 60e9
    else:
        p = np.searchsorted(events, t, side="right") - 1
        ok = p >= 0
        out = np.full(len(t), CAP)
        out[ok] = (t[ok] - events[p[ok]]) / 60e9
    return np.minimum(out, CAP)


def gold_features(b: pd.DataFrame, g: pd.DataFrame) -> pd.DataFrame:
    """b: sampler.prepare_bars output (M1, UTC). g: decision grid (i, t_dec, sigma15, ny_mod)."""
    i = g["i"].to_numpy()
    t_dec = pd.DatetimeIndex(g["t_dec"])
    sig = g["sigma15"].to_numpy(np.float64)
    c, h, l, o = b["close"], b["high"], b["low"], b["open"]
    dc = c.diff()
    F: dict[str, np.ndarray] = {}
    at = lambda s: s.to_numpy(np.float64)[i]  # noqa: E731

    # A. price
    for n in (1, 5, 15, 30, 60, 120, 240):
        F[f"ret_{n}"] = at(c - c.shift(n)) / (sig * np.sqrt(n / 15))
    s = np.sign(dc)
    grp = (s != s.shift()).cumsum()
    F["streak"] = at(s * (s.groupby(grp).cumcount() + 1))
    for n in (60, 240):
        hi, lo = h.rolling(n).max(), l.rolling(n).min()
        F[f"pos_{n}"] = at((c - lo) / (hi - lo).replace(0, np.nan))
        F[f"dhi_{n}"] = at(hi - c) / sig
        F[f"dlo_{n}"] = at(c - lo) / sig
        if n == 60:
            F["range_60"] = at(hi - lo) / sig
    for tf in ("M5", "M15"):
        cd = asof(t_dec, _candle(build_tf(b, tf)), ["body", "uwick", "lwick", "range"])
        k = tf.lower()
        F[f"{k}_body"], F[f"{k}_uwick"], F[f"{k}_lwick"] = cd["body"].to_numpy(), cd["uwick"].to_numpy(), cd["lwick"].to_numpy()
        F[f"{k}_range"] = cd["range"].to_numpy() / sig

    # B. volatility
    m15 = build_tf(b, "M15")
    m15["atr"] = _atr(m15)
    m15["atr_med"] = m15["atr"].rolling(20 * 92, min_periods=200).median()
    F["vol_regime"] = sig / asof(t_dec, m15, ["atr_med"])["atr_med"].to_numpy()
    F["rv_ratio"] = at(np.sqrt((dc ** 2).rolling(30).mean()) / np.sqrt((dc ** 2).rolling(240).mean()))
    h1 = build_tf(b, "H1")
    h1["atr"] = _atr(h1)
    F["h1_atr_rel"] = asof(t_dec, h1, ["atr"])["atr"].to_numpy() / (sig * 2)
    F["cost_sigma"] = at(b["spread_px"]) / sig
    F["spread_rel"] = at(b["spread_px"] / b["spread_px"].rolling(1440).mean())
    tv = b["tick_volume"].astype(float)
    F["tickvol_rel"] = at(tv.rolling(15).sum() / (tv.rolling(240).sum() / 16))

    # D. day structure (NY trading day) -- also feeds dayrange_rel and ema_d1
    td = b["tday"]
    day_open = o.groupby(td).transform("first")
    run_hi, run_lo = h.groupby(td).cummax(), l.groupby(td).cummin()
    daily = pd.DataFrame({"hi": h.groupby(td).max(), "lo": l.groupby(td).min(), "cl": c.groupby(td).last()})
    daily["rng"] = daily.hi - daily.lo
    prev = daily.shift(1)
    prev["rng20"] = daily["rng"].rolling(20).mean().shift(1)
    prev["ema20"] = daily["cl"].ewm(span=20, adjust=False).mean().shift(1)
    tdi = td.to_numpy()[i]
    pv = prev.reindex(tdi)
    ci = at(c)
    F["day_ret"] = (ci - at(day_open)) / sig
    F["day_pos"] = (ci - at(run_lo)) / (at(run_hi) - at(run_lo) + 1e-12)
    F["d_prev_hi"] = (pv["hi"].to_numpy() - ci) / sig
    F["d_prev_lo"] = (ci - pv["lo"].to_numpy()) / sig
    F["d_prev_close"] = (ci - pv["cl"].to_numpy()) / sig
    F["day_gap"] = (at(day_open) - pv["cl"].to_numpy()) / sig
    F["dayrange_rel"] = (at(run_hi) - at(run_lo)) / pv["rng20"].to_numpy()

    # C. trend and momentum
    for tf, n in (("M5", 20), ("M5", 50), ("H1", 20), ("H1", 50), ("H4", 20)):
        x = build_tf(b, tf) if tf != "H1" else h1
        x = x.copy()
        x["ema"] = x["close"].ewm(span=n, adjust=False).mean()
        x["slope"] = x["ema"] - x["ema"].shift(3)
        a = asof(t_dec, x, ["ema", "slope"])
        F[f"ema_{tf.lower()}_{n}"] = (ci - a["ema"].to_numpy()) / sig
        if n == 20 and tf in ("M5", "H1"):
            F[f"slope_{tf.lower()}_20"] = a["slope"].to_numpy() / sig
    F["ema_d1_20"] = (ci - pv["ema20"].to_numpy()) / sig
    for tf in ("M5", "H1"):
        x = build_tf(b, tf) if tf != "H1" else h1
        x = x.assign(rsi=_rsi(x["close"]))
        F[f"rsi_{tf.lower()}"] = (asof(t_dec, x, ["rsi"])["rsi"].to_numpy() - 50) / 50
    adx, di = _adx(m15)
    a = asof(t_dec, m15.assign(adx=adx, di=di), ["adx", "di"])
    F["adx_m15"], F["di_m15"] = a["adx"].to_numpy() / 100, a["di"].to_numpy() / 100
    F["eff_60"] = at((c - c.shift(60)).abs() / dc.abs().rolling(60).sum())
    F["mtf_agree"] = np.sign(F["ret_15"]) + np.sign(F["ret_60"]) + np.sign(F["ret_240"]) + np.sign(F["day_ret"])

    # E. statistics
    for n in (60, 240):
        F[f"ac1_{n}"] = at(dc.rolling(n).corr(dc.shift(1)))
    F["skew_240"] = at(dc.rolling(240).skew())
    F["kurt_240"] = at(dc.rolling(240).kurt())
    F["vr5_240"] = at((c - c.shift(5)).rolling(240).var() / (5 * dc.rolling(240).var()))

    # F. time
    mod = b["ny_mod"].to_numpy(np.float64)[g["j"].to_numpy()]   # NY minute of the entry bar (known at t_dec)
    F["tod_sin"], F["tod_cos"] = np.sin(2 * np.pi * mod / 1440), np.cos(2 * np.pi * mod / 1440)
    F["mins_since_open"] = (mod - 1080) % 1440
    F["tdow"] = b["tdow"].to_numpy()[g["j"].to_numpy()].astype(np.float64)
    ev = news_events()
    tt = t_dec.as_unit("ns").asi8
    ea = ev.loc[ev["cat"] == "A", "time"].dt.as_unit("ns").astype("int64").to_numpy()
    eb = ev.loc[ev["cat"] == "B", "time"].dt.as_unit("ns").astype("int64").to_numpy()
    F["to_news_a"], F["since_news_a"] = _minutes_to(ea, tt, True), _minutes_to(ea, tt, False)
    F["to_news_b"] = _minutes_to(eb, tt, True)

    out = pd.DataFrame(F, index=g.index).astype(np.float32)
    return out.replace([np.inf, -np.inf], np.nan)
