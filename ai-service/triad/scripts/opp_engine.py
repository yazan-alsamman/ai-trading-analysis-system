"""OPP-1 — Opportunity Engine v0 (spec: research_v3/experiments/registered/OPP-1.md).

Stage `build`: M5 decision bars + causal H1/M15/D1 context -> candidates of 3 brains (TC, LR, VE) -> M1 simulation
(actual side and opposite side for placebo A) -> features.  Output: data/processed/opp1_candidates.parquet
Stage `eval` lives in scripts/opp_engine_eval.py.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from tsr import data  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW, CostModel  # noqa: E402

OUT = ROOT / "data" / "processed" / "opp1_candidates.parquet"
COST2 = CostModel(spread_mult=2.0, spread_add=0.10, min_spread=0.16, commission_per_lot_side=7.0)
NY = "America/New_York"

BRAINS = {"TC": dict(tp=2.5, tstop=360), "LR": dict(tp=2.0, tstop=180), "VE": dict(tp=3.0, tstop=360)}
SL_MIN, SL_MAX = 0.6, 1.5


def load_m1() -> pd.DataFrame:
    dev = pd.read_parquet(data.dev_path("XAUUSD"))
    lb = pd.read_parquet(data.lockbox_path("XAUUSD"))   # 2026 = known history (lockbox spent 2026-11-23)
    return pd.concat([dev, lb]).sort_index()


def trading_day(ts: pd.DatetimeIndex) -> np.ndarray:
    """NY trading day 18:00 -> 17:00 (the day rolls at 17:00 NY)."""
    return (ts.tz_convert(NY).tz_localize(None) + pd.Timedelta(hours=7)).normalize().to_numpy()


def resample(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    g = m1.resample(rule, label="left", closed="left")
    b = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
                      "close": g["close"].last(), "spread": g["spread"].median()})
    last = pd.Series(m1.index, index=m1.index).resample(rule, label="left", closed="left").max()
    b["last_ts"] = last
    b = b.dropna(subset=["close"])
    b["close_time"] = b.index + pd.Timedelta(rule)
    return b


def atr(b: pd.DataFrame, n: int) -> pd.Series:
    pc = b.close.shift(1)
    tr = np.maximum(b.high - b.low, np.maximum((b.high - pc).abs(), (b.low - pc).abs()))
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def h1_context(m1: pd.DataFrame) -> pd.DataFrame:
    h = resample(m1, "1h")
    c = h.close
    out = pd.DataFrame(index=pd.DatetimeIndex(h.close_time))
    out.index.name = "t"
    A = atr(h, 14)
    ema = c.ewm(span=50, adjust=False).mean()
    out["A"] = A.values
    out["h1c"] = c.values
    out["ema50"] = ema.values
    out["ema_slope"] = (ema - ema.shift(5)).values
    out["ER"] = ((c - c.shift(12)).abs() / c.diff().abs().rolling(12).sum()).values
    out["VR"] = (A / A.shift(1).rolling(240).median()).values
    # fractal highs/lows (2 left / 2 right), confirmed at the close of bar i+2
    hi, lo = h.high, h.low
    fh = (hi > hi.shift(1)) & (hi > hi.shift(2)) & (hi > hi.shift(-1)) & (hi > hi.shift(-2))
    fl = (lo < lo.shift(1)) & (lo < lo.shift(2)) & (lo < lo.shift(-1)) & (lo < lo.shift(-2))
    out["frac_hi"] = hi.where(fh).shift(2).ffill().values   # known from the close of bar i+2
    out["frac_lo"] = lo.where(fl).shift(2).ffill().values
    return out.reset_index()


def m15_context(m1: pd.DataFrame) -> pd.DataFrame:
    q = resample(m1, "15min")
    e20 = q.close.ewm(span=20, adjust=False).mean()
    e50 = q.close.ewm(span=50, adjust=False).mean()
    return pd.DataFrame({"t": pd.DatetimeIndex(q.close_time), "m15_tr": np.sign(e20 - e50).values,
                         "m15_gap": (e20 - e50).values})


def day_context(m1: pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame({"day": trading_day(m1.index), "high": m1.high.values, "low": m1.low.values,
                      "close": m1.close.values})
    D = d.groupby("day").agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    pc = D.close.shift(1)
    tr = np.maximum(D.high - D.low, np.maximum((D.high - pc).abs(), (D.low - pc).abs()))
    a14 = tr.rolling(14).mean()
    res = pd.DataFrame({"pdh": D.high.shift(1), "pdl": D.low.shift(1), "d1atr": a14.shift(1),
                        "d1ratio": (a14 / tr.rolling(100).mean()).shift(1)}, index=D.index)
    return res


@njit(cache=True)
def _lr_short(o, h, l, c, L, A, day):
    """Sweep above level L then bearish M5 close back below it within 3 bars -> short at that close.
    Returns (signal bar index, sweep extreme). One per level value per day."""
    n = len(c)
    sig = np.full(n, False)
    ext_out = np.full(n, np.nan)
    used_lvl = np.nan
    used_day = -1
    s0 = -1
    ext = 0.0
    lvl = np.nan
    for i in range(1, n):
        Li = L[i]
        if np.isnan(Li) or np.isnan(A[i]):
            s0 = -1
            continue
        if s0 >= 0:  # inside an open sweep window
            if Li != lvl or day[i] != day[s0] or i - s0 > 3:
                s0 = -1
            else:
                ext = max(ext, h[i])
                if ext > lvl + 1.0 * A[i]:
                    s0 = -1
                elif c[i] < lvl and c[i] < o[i]:
                    sig[i] = True
                    ext_out[i] = ext
                    used_lvl = lvl
                    used_day = day[i]
                    s0 = -1
                continue
        if day[i] == used_day and Li == used_lvl:
            continue
        # fresh sweep: previous bar below the level, this bar takes it by >= 0.1 A and <= 1.0 A
        if h[i - 1] < Li and h[i] >= Li + 0.1 * A[i] and h[i] <= Li + 1.0 * A[i]:
            lvl = Li
            s0 = i
            ext = h[i]
            if c[i] < Li and c[i] < o[i]:
                sig[i] = True
                ext_out[i] = ext
                used_lvl = Li
                used_day = day[i]
                s0 = -1
    return sig, ext_out


@njit(cache=True)
def _cooldown(idx, side, gap):
    keep = np.full(len(idx), False)
    last = np.array([-10**9, -10**9])
    for k in range(len(idx)):
        j = 0 if side[k] > 0 else 1
        if idx[k] - last[j] >= gap:
            keep[k] = True
            last[j] = idx[k]
    return keep


def build_m5(m1: pd.DataFrame) -> pd.DataFrame:
    b = resample(m1, "5min").reset_index(names="label")
    b = b.sort_values("close_time")
    h1 = h1_context(m1).sort_values("t")
    b = pd.merge_asof(b, h1, left_on="close_time", right_on="t", direction="backward").drop(columns="t")
    q = m15_context(m1).sort_values("t")
    b = pd.merge_asof(b, q, left_on="close_time", right_on="t", direction="backward").drop(columns="t")
    b["day"] = trading_day(pd.DatetimeIndex(b.label))
    dc = day_context(m1)
    b = b.join(dc, on="day")
    g = b.groupby("day")
    b["day_hi"] = g.high.cummax()
    b["day_lo"] = g.low.cummin()
    # Asia high/low of the UTC date (00:00-07:00 UTC), usable from 07:00 UTC until the trading day ends
    lab = pd.DatetimeIndex(b.label)
    udate = lab.tz_localize(None).normalize()
    asia = b[lab.hour < 7].groupby(udate[lab.hour < 7]).agg(ah=("high", "max"), al=("low", "min"))
    b["udate"] = udate
    b = b.join(asia, on="udate")
    ok = (lab.hour >= 7) & (b.day.to_numpy() == udate.to_numpy())
    b.loc[~ok, ["ah", "al"]] = np.nan
    # M5 ATR ratio for VE (up to the previous bar)
    a5 = atr(b.set_index("label")[["open", "high", "low", "close"]], 12)
    a5l = atr(b.set_index("label")[["open", "high", "low", "close"]], 288)
    b["m5_ratio"] = (a5 / a5l).shift(1).to_numpy()
    ny = lab.tz_convert(NY)
    b["hour_ny"] = (ny.hour + ny.minute / 60).to_numpy()
    b["year"] = pd.DatetimeIndex(b.day).year
    return b.reset_index(drop=True)


def candidates(b: pd.DataFrame) -> pd.DataFrame:
    o, h, l, c, A = (b[k].to_numpy() for k in ["open", "high", "low", "close", "A"])
    hr = b.hour_ny.to_numpy()
    window_ok = ~((hr >= 15.92) & (hr < 18.0))      # bar closes before 16:00 NY or after 18:00 NY
    rows = []

    # ---- TC
    up = (b.h1c > b.ema50) & (b.ema_slope > 0) & (b.ER >= 0.30)
    dn = (b.h1c < b.ema50) & (b.ema_slope < 0) & (b.ER >= 0.30)
    hh24, ll6 = b.high.rolling(24).max(), b.low.rolling(6).min()
    ll24, hh6 = b.low.rolling(24).min(), b.high.rolling(6).max()
    bull = (b.close > b.open) & (b.close > b.high.shift(1))
    bear = (b.close < b.open) & (b.close < b.low.shift(1))
    L = up & (hh24 - ll6 >= 0.6 * b.A) & (ll6 > b.ema50) & bull
    S = dn & (hh6 - ll24 >= 0.6 * b.A) & (hh6 < b.ema50) & bear
    for side, m, stop in [(1, L, ll6 - 0.1 * b.A), (-1, S, hh6 + 0.1 * b.A)]:
        i = np.flatnonzero(m.to_numpy() & window_ok)
        rows.append(pd.DataFrame({"i": i, "side": side, "brain": "TC", "slpx": stop.to_numpy()[i]}))
    tc = pd.concat(rows[-2:]).sort_values("i")
    tc = tc[_cooldown(tc.i.to_numpy(), tc.side.to_numpy(), 6)]

    # ---- LR
    day = b.day.to_numpy().astype("datetime64[D]").astype(np.int64)
    lr = []
    for name, hi_lvl, lo_lvl in [("PD", "pdh", "pdl"), ("ASIA", "ah", "al"), ("FRAC", "frac_hi", "frac_lo")]:
        sig, ext = _lr_short(o, h, l, c, b[hi_lvl].to_numpy(), A, day)
        i = np.flatnonzero(sig & window_ok)
        lr.append(pd.DataFrame({"i": i, "side": -1, "brain": "LR", "slpx": ext[i] + 0.1 * A[i], "lvl": name}))
        sig, ext = _lr_short(-o, -l, -h, -c, -b[lo_lvl].to_numpy(), A, day)
        i = np.flatnonzero(sig & window_ok)
        lr.append(pd.DataFrame({"i": i, "side": 1, "brain": "LR", "slpx": -ext[i] - 0.1 * A[i], "lvl": name}))
    lr = pd.concat(lr)

    # ---- VE
    bh, bl = b.high.shift(1).rolling(12).max(), b.low.shift(1).rolling(12).min()
    comp = ((bh - bl) <= 0.6 * b.A) & (b.m5_ratio <= 0.7)
    body = (b.close - b.open).abs() >= 0.5 * (b.high - b.low)
    L = comp & (b.close > bh + 0.05 * b.A) & (b.close > b.open) & body
    S = comp & (b.close < bl - 0.05 * b.A) & (b.close < b.open) & body
    ve = pd.concat([pd.DataFrame({"i": np.flatnonzero(L.to_numpy() & window_ok), "side": 1}),
                    pd.DataFrame({"i": np.flatnonzero(S.to_numpy() & window_ok), "side": -1})]).sort_values("i")
    keep, last = [], -10**9
    for k in ve.i.to_numpy():
        keep.append(k - last >= 12)
        if keep[-1]:
            last = k
    ve = ve[np.array(keep, bool)]
    ve["brain"] = "VE"
    ve["slpx"] = np.where(ve.side > 0, bl.to_numpy()[ve.i], bh.to_numpy()[ve.i])

    cand = pd.concat([tc, lr, ve], ignore_index=True)
    cand["lvl"] = cand["lvl"].fillna("")
    i = cand.i.to_numpy()
    dist = (c[i] - cand.slpx.to_numpy()) * cand.side.to_numpy()
    stop_A = dist / A[i]
    cand["stop_A_raw"] = stop_A
    cand = cand[(stop_A <= SL_MAX) & np.isfinite(stop_A)].copy()
    i = cand.i.to_numpy()
    cand["stop_A"] = np.maximum(cand.stop_A_raw, SL_MIN)
    cand["sl_dist"] = cand.stop_A * A[i]
    return cand.sort_values("i").reset_index(drop=True)


def features(b: pd.DataFrame, cand: pd.DataFrame) -> pd.DataFrame:
    i = cand.i.to_numpy()
    s = cand.side.to_numpy()
    g = lambda k: b[k].to_numpy()[i]  # noqa: E731
    A = g("A")
    f = pd.DataFrame(index=cand.index)
    f["brain_id"] = cand.brain.map({"TC": 0, "LR": 1, "VE": 2}).to_numpy()
    f["side"] = s
    # regime / context group
    f["ER"] = g("ER")
    f["VR"] = g("VR")
    f["slope_s"] = s * g("ema_slope") / A
    f["dist_ema_s"] = s * (g("close") - g("ema50")) / A
    f["m15_tr_s"] = s * g("m15_tr")
    f["m15_gap_s"] = s * g("m15_gap") / A
    f["d1ratio"] = g("d1ratio")
    rng = g("day_hi") - g("day_lo")
    f["day_used"] = rng / g("d1atr")
    pos = np.where(rng > 0, (g("close") - g("day_lo")) / np.where(rng > 0, rng, 1), 0.5)
    f["range_pos_s"] = np.where(s > 0, pos, 1 - pos)
    # trade / candle / location group
    f["stop_A"] = cand.stop_A.to_numpy()
    f["hour_ny"] = g("hour_ny")
    br = np.maximum(g("high") - g("low"), 1e-9)
    f["body_s"] = s * (g("close") - g("open")) / br
    f["cloc_s"] = np.where(s > 0, (g("close") - g("low")) / br, (g("high") - g("close")) / br)
    f["bar_A"] = br / A
    f["spread_A"] = g("spread") / A
    f["pdh_s"] = s * (g("close") - g("pdh")) / A
    f["pdl_s"] = s * (g("close") - g("pdl")) / A
    f["A_usd"] = A
    return f


REGIME_FEATS = ["ER", "VR", "slope_s", "dist_ema_s", "m15_tr_s", "m15_gap_s", "d1ratio", "day_used", "range_pos_s"]


def regime_label(f: pd.DataFrame) -> np.ndarray:
    er, vr, sl = f.ER.to_numpy(), f.VR.to_numpy(), f.slope_s.to_numpy()
    lab = np.where(vr >= 1.5, "VOL", np.where(er >= 0.35, "TREND", np.where(er < 0.20, "RANGE", "TRANS")))
    side = np.where(sl > 0, "_with", "_against")
    return np.where(np.isin(lab, ["TREND", "TRANS", "VOL"]), np.char.add(lab.astype(str), side), lab)


def day_end(ts: pd.Series) -> pd.Series:
    """16:55 NY of the trading day that contains ts."""
    ny = pd.DatetimeIndex(ts).tz_convert(NY)
    d = (ny.tz_localize(None) + pd.Timedelta(hours=7)).normalize()
    end = (d + pd.Timedelta(hours=16, minutes=55)).tz_localize(NY, ambiguous="NaT", nonexistent="shift_forward")
    return pd.Series(end.tz_convert("UTC"), index=ts.index)


def sim(m1: pd.DataFrame, b: pd.DataFrame, cand: pd.DataFrame, side: np.ndarray, cost) -> pd.DataFrame:
    o = pd.DataFrame({"ts": b.last_ts.to_numpy()[cand.i.to_numpy()], "side": side,
                      "sl_dist": cand.sl_dist.to_numpy(),
                      "tp_r": cand.brain.map({k: v["tp"] for k, v in BRAINS.items()}).to_numpy(),
                      "time_stop_bars": cand.brain.map({k: v["tstop"] for k, v in BRAINS.items()}).to_numpy()})
    o["force_exit_ts"] = day_end(o.ts)
    t = simulate(m1, o, cost)
    return t


def file_sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def main():
    m1 = load_m1()
    m1 = m1[m1.index < pd.Timestamp("2026-11-05 22:00", tz="UTC")]
    print("M1", m1.index[0], m1.index[-1], len(m1))
    b = build_m5(m1)
    print("M5", len(b))
    cand = candidates(b)
    f = features(b, cand)
    cand = pd.concat([cand, f.drop(columns=["side", "stop_A"])], axis=1)
    cand["regime"] = regime_label(f)
    cand["day"] = b.day.to_numpy()[cand.i.to_numpy()]
    cand["year"] = pd.DatetimeIndex(cand.day).year
    cand["ts"] = b.last_ts.to_numpy()[cand.i.to_numpy()]
    cand["session"] = np.select([cand.hour_ny >= 18, cand.hour_ny < 3, cand.hour_ny < 8], ["ASIA", "ASIA", "LDN"], "NY")
    s = cand.side.to_numpy()
    t1 = sim(m1, b, cand, s, GOLD_FXPRO_RAW)
    t0 = sim(m1, b, cand, -s, GOLD_FXPRO_RAW)
    t2 = sim(m1, b, cand, s, COST2)
    cand["filled"] = t1.filled.to_numpy()
    cand["r"] = t1.r.to_numpy()
    cand["r_gross"] = t1.r_gross.to_numpy()
    cand["r_opp"] = t0.r.to_numpy()
    cand["r_cost2"] = t2.r.to_numpy()
    cand["reason"] = t1.reason.to_numpy()
    cand["exit_time"] = t1.exit_time.to_numpy()
    cand["mfe_r"] = t1.mfe_r.to_numpy()
    cand = cand[cand.filled & cand.r.notna()].reset_index(drop=True)
    cand.to_parquet(OUT)
    b[["label", "last_ts", "day", "hour_ny", "A"]].to_parquet(ROOT / "data" / "processed" / "opp1_m5.parquet")
    print("candidates", len(cand), "sha", file_sha(Path(__file__)))
    print(cand.groupby(["brain", "year"]).r.agg(["size", "mean"]).unstack(0).round(3))


if __name__ == "__main__":
    main()
