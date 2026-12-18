"""ML dataset: one row per M15 bar close (the decision time).

Every feature uses only bars that closed at or before the decision time
(checked by research/tests/test_ml_leakage.py). Prices are normalized by the
daily ATR20 (atr_d, previous 20 days) so 2016 and 2026 are comparable.

Targets
  fwd_h   (close[t+h] - close[t]) / atr_d, h in M15 bars (1 = 15m, 4 = 1h, 16 = 4h)
  y_h     1 if fwd_h > 0
  y_bar   1 if +B is touched before -B within 16 bars (B = 0.15 x atr_d), 0 if -B first,
          NaN if neither or both inside the same bar
Rows whose horizon crosses a gap (weekend / long break) get NaN targets.
"""
import numpy as np
import pandas as pd

HORIZONS = (1, 4, 16)
BARRIER = 0.15
BAR_H = 16


def m15(m1: pd.DataFrame) -> pd.DataFrame:
    pos = pd.Series(np.arange(len(m1)), index=m1.index)
    r = m1.resample("15min", label="left", closed="left")
    b = pd.DataFrame({
        "open": r["open"].first(), "high": r["high"].max(), "low": r["low"].min(), "close": r["close"].last(),
        "tickvol": r["tick_volume"].sum(), "spread_px": r["spread_px"].last(), "atr_d": r["atr_d"].last(),
        "pos": pos.resample("15min", label="left", closed="left").last(), "n": r["close"].count(),
    })
    b = b[b["n"] >= 10].copy()
    b["pos"] = b["pos"].astype(int)
    b["t"] = b.index + pd.Timedelta(minutes=15)          # decision time = bar close
    return b


def _rsi(c: pd.Series, n: int = 14) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def features(b: pd.DataFrame, events: pd.DataFrame | None = None) -> pd.DataFrame:
    f = pd.DataFrame(index=b.index)
    c, h, l, o, atr = b["close"], b["high"], b["low"], b["open"], b["atr_d"]
    for k in (1, 2, 4, 8, 16, 32, 96):
        f[f"ret_{k}"] = (c - c.shift(k)) / atr
    d1 = c.diff() / atr
    f["vol_16"] = d1.rolling(16).std()
    f["vol_96"] = d1.rolling(96).std()
    f["vol_ratio"] = f["vol_16"] / f["vol_96"]
    for k in (16, 96):
        hh, ll = h.rolling(k).max(), l.rolling(k).min()
        f[f"rpos_{k}"] = (c - ll) / (hh - ll).replace(0, np.nan)
    for n in (20, 50, 200):
        f[f"ema_{n}"] = (c - c.ewm(span=n, adjust=False).mean()) / atr
    f["rsi_14"] = _rsi(c)
    rng = (h - l).replace(0, np.nan)
    f["body"] = (c - o) / rng
    f["upwick"] = (h - np.maximum(o, c)) / rng
    f["lowick"] = (np.minimum(o, c) - l) / rng
    f["rng_atr"] = (h - l) / atr
    f["tv_ratio"] = b["tickvol"] / b["tickvol"].rolling(96).mean()
    f["spread_pts"] = b["spread_px"] * 100

    t = b["t"]
    mod = t.dt.hour * 60 + t.dt.minute
    f["hour"] = t.dt.hour
    f["mod_sin"], f["mod_cos"] = np.sin(2 * np.pi * mod / 1440), np.cos(2 * np.pi * mod / 1440)
    f["dow"] = b.index.dayofweek

    day = b.index.normalize()
    g = b.groupby(day)
    f["day_ret"] = (c - g["open"].transform("first")) / atr
    f["day_range"] = (g["high"].cummax() - g["low"].cummin()) / atr
    f["day_pos"] = (c - g["low"].cummin()) / (g["high"].cummax() - g["low"].cummin()).replace(0, np.nan)

    daily = pd.DataFrame({"o": g["open"].first(), "h": g["high"].max(), "l": g["low"].min(), "c": g["close"].last(),
                          "atr": g["atr_d"].first()})
    prev = daily.shift(1)
    dmap = lambda s: s.reindex(day).to_numpy()                      # noqa: E731
    f["pdh"] = (c - dmap(prev["h"])) / atr
    f["pdl"] = (c - dmap(prev["l"])) / atr
    f["pd_ret"] = dmap((prev["c"] - prev["o"]) / prev["atr"])
    f["d_ret5"] = dmap((prev["c"] - daily["c"].shift(6)) / prev["atr"])
    for n in (20, 50):
        ema_prev = daily["c"].ewm(span=n, adjust=False).mean().shift(1)
        f[f"d_ema_{n}"] = (c - dmap(ema_prev)) / atr
    f["atr_rel"] = atr / c
    f["atr_regime"] = dmap(daily["atr"] / daily["atr"].rolling(100, min_periods=20).mean())

    m = b.index.hour * 60 + b.index.minute
    asia = b[(m >= 60) & (m < 480)]
    ah = asia["high"].groupby(asia.index.normalize()).max().reindex(day).to_numpy()
    al = asia["low"].groupby(asia.index.normalize()).min().reindex(day).to_numpy()
    after = m >= 480
    f["asia_h"] = np.where(after, (c - ah) / atr, np.nan)
    f["asia_l"] = np.where(after, (c - al) / atr, np.nan)

    if events is not None and len(events):
        tt = t.to_numpy()
        for cat in ("A", "B"):
            ev = np.sort(events.loc[events["cat"] == cat, "t"].drop_duplicates().to_numpy())
            i = np.searchsorted(ev, tt, side="left")
            nxt = np.where(i < len(ev), ev[np.minimum(i, len(ev) - 1)], np.datetime64("NaT"))
            prv = np.where(i > 0, ev[np.maximum(i - 1, 0)], np.datetime64("NaT"))
            to_next = (nxt - tt) / np.timedelta64(1, "m")
            since = (tt - prv) / np.timedelta64(1, "m")
            f[f"to_{cat}"] = np.clip(np.nan_to_num(to_next, nan=1440), 0, 1440)
            f[f"since_{cat}"] = np.clip(np.nan_to_num(since, nan=1440), 0, 1440)
    return f.replace([np.inf, -np.inf], np.nan)


def targets(b: pd.DataFrame) -> pd.DataFrame:
    y = pd.DataFrame(index=b.index)
    c, atr, t = b["close"].to_numpy(), b["atr_d"].to_numpy(), b.index.to_numpy()
    n = len(b)
    for hz in HORIZONS:
        fwd = np.full(n, np.nan)
        ok = np.zeros(n, bool)
        ok[: n - hz] = (t[hz:] - t[: n - hz]) <= np.timedelta64(hz * 15 + 75, "m")
        fwd[: n - hz] = (c[hz:] - c[: n - hz]) / atr[: n - hz]
        fwd[~ok] = np.nan
        y[f"fwd_{hz}"] = fwd
        y[f"y_{hz}"] = np.where(np.isnan(fwd), np.nan, (fwd > 0).astype(float))
    hi, lo = b["high"].to_numpy(), b["low"].to_numpy()
    up, dn = c + BARRIER * atr, c - BARRIER * atr
    lab = np.full(n, np.nan)
    first_up = np.full(n, BAR_H + 1)
    first_dn = np.full(n, BAR_H + 1)
    for j in range(BAR_H, 0, -1):
        hj = np.r_[hi[j:], np.full(j, np.nan)]
        lj = np.r_[lo[j:], np.full(j, np.nan)]
        gap_ok = np.r_[(t[j:] - t[:-j]) <= np.timedelta64(j * 15 + 75, "m"), np.zeros(j, bool)]
        first_up = np.where(gap_ok & (hj >= up), j, first_up)
        first_dn = np.where(gap_ok & (lj <= dn), j, first_dn)
    lab[first_up < first_dn] = 1.0
    lab[first_dn < first_up] = 0.0
    y["y_bar"] = lab
    return y


def build(m1: pd.DataFrame, events: pd.DataFrame | None = None) -> pd.DataFrame:
    b = m15(m1)
    out = pd.concat([b[["t", "pos", "close", "atr_d"]], features(b, events), targets(b)], axis=1)
    mod = out["t"].dt.hour * 60 + out["t"].dt.minute
    return out[(mod >= 60) & (mod <= 23 * 60)]          # decisions only inside trading hours
