"""Zones v1 (owner direction 2026-12-11): confluence zones, touch events, and two trades per touch.

Levels (each usable only once complete): previous day high/low/close, previous week high/low,
today's Asia (18:00-03:00 NY) and London (03:00-08:00 NY) high/low, the last 3 H4 and H1 swing
highs/lows (5-bar fractals), and round numbers. Every hour the levels are clustered (gap <= 0.3 ATR_H1);
a cluster with >= 2 sources is a zone.

A touch = the first minute that reaches a zone from outside (price came from above or below).
Decision at the close of that minute, entry at the next minute's open. Two trades per touch:
  bounce: trade away from the zone (came from above -> buy); stop just beyond the far side of the zone.
  break:  trade through the zone (came from above -> sell); stop just beyond the near side of the zone.
Stop buffer 0.1 ATR_H1. Target = the next level cluster in the trade direction that is at least
0.5 ATR_H1 past the zone (fallback 2R if none within 4 ATR_H1). Exit: stop, target, or the day's
forced exit (16:45 NY, Friday 16:30). Stop first when both hit in one minute. Costs: bar spread + safety,
commission 0.07/oz round trip. r = (side*(exit-fill) - commission) / |fill - stop|.

v2 (owner choice "bigger zones, bigger stop"): only previous day, previous week and H4 swing levels
(last 4 within 10 days), clusters with gap <= 0.5 ATR_H1, a single strong level already counts as a zone,
stop buffer 0.2 ATR_H1 with a minimum risk of 1 ATR_H1, targets >= 1 ATR_H1 past the zone within 6 ATR_H1.

Run: python -m gold_ai.experiments.zones_build v2 -> gold_ai/datasets/zones_v2/trades.parquet
"""
from __future__ import annotations

import time

import numba
import numpy as np
import pandas as pd

from ..data.bars import build_tf, load_m1
from ..labeling.sampler import prepare_bars
from ..settings import PKG, costs

DATASETS = PKG / "datasets"
OUT = DATASETS / "zones_v1"
KEY = "OPEN-SEMI-HOLDOUT"
PURPOSE = "ZONES v1: monthly walk-forward through 2026-11-05 (owner approved 2026-12-11)"
SRC = ["PDH", "PDL", "PDC", "PWH", "PWL", "ASH", "ASL", "LDH", "LDL", "H4H", "H4L", "H1H", "H1L", "RND"]
BIT = {s: 1 << i for i, s in enumerate(SRC)}
CLUSTER, BUF, MIN_TGT, FALLBACK_R, TGT_RANGE = 0.3, 0.1, 0.5, 2.0, 4.0
MIN_RISK, MIN_RR, CONF_MIN = 0.5, 0.5, 30
DEDUP_MIN = 120
ALL_SRC = set(SRC)
CONFIGS = {
    "v1": dict(cluster=0.3, buf=0.1, min_tgt=0.5, fallback_r=2.0, tgt_range=4.0, min_risk=0.5, min_rr=0.5,
               min_src=2, use=ALL_SRC, h4_days=5, h4_last=3),
    "v2": dict(cluster=0.5, buf=0.2, min_tgt=1.0, fallback_r=2.0, tgt_range=6.0, min_risk=1.0, min_rr=0.5,
               min_src=1, use={"PDH", "PDL", "PDC", "PWH", "PWL", "H4H", "H4L"}, h4_days=10, h4_last=4),
}
ASIA_END, LON_END, ROLL = 180, 480, 1020          # NY minutes of day


def wilder_atr_h1(b: pd.DataFrame, n: int = 24) -> pd.Series:
    """ATR(24) of completed UTC hours, indexed by the time it becomes usable (hour open + 1h)."""
    h = b[["open", "high", "low", "close"]].resample("1h").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = h["close"].shift()
    tr = np.maximum(h["high"] - h["low"], np.maximum((h["high"] - pc).abs(), (h["low"] - pc).abs()))
    a = tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    a.index = a.index + pd.Timedelta(hours=1)
    return a.dropna()


def fractals(bars: pd.DataFrame, avail: pd.Series) -> dict:
    """5-bar swing highs/lows. A swing at bar k is known when bar k+2 is complete."""
    hi, lo = bars["high"].to_numpy(), bars["low"].to_numpy()
    av = avail.to_numpy()
    k = np.arange(2, len(bars) - 2)
    sh = (hi[k] > hi[k - 1]) & (hi[k] > hi[k - 2]) & (hi[k] > hi[k + 1]) & (hi[k] > hi[k + 2])
    sl = (lo[k] < lo[k - 1]) & (lo[k] < lo[k - 2]) & (lo[k] < lo[k + 1]) & (lo[k] < lo[k + 2])
    t = bars.index.to_numpy()
    out = {}
    for name, m, v in (("H", sh, hi), ("L", sl, lo)):
        kk = k[m]
        out[name] = (av[kk + 2], t[kk], v[kk])
    return out


def recent(fr: tuple, h: np.datetime64, window: np.timedelta64, last: int = 3) -> np.ndarray:
    av, t0, v = fr
    i = np.searchsorted(av, h, side="right")
    s = slice(max(0, i - 12), i)
    keep = t0[s] >= h - window
    return v[s][keep][-last:]


def cluster(vals: np.ndarray, srcs: np.ndarray, gap: float) -> list[tuple[float, float, int, int]]:
    """Sorted levels -> clusters (lo, hi, n distinct sources, source bitmask)."""
    o = np.argsort(vals)
    vals, srcs = vals[o], srcs[o]
    out, start = [], 0
    for i in range(1, len(vals) + 1):
        if i == len(vals) or vals[i] - vals[i - 1] > gap:
            mask = int(np.bitwise_or.reduce(srcs[start:i]))
            out.append((float(vals[start]), float(vals[i - 1]), bin(mask).count("1"), mask))
            start = i
    return out


def round_step(px: float) -> float:
    return 10.0 if px < 2500 else 25.0 if px < 4000 else 50.0


@numba.njit(cache=True)
def simulate(o, h, l, spr, t, flat, j, side, stop, tgt):
    """Walks M1 bid bars from entry bar j. Returns exit index, exit price, reason (0 stop, 1 target, 2 time)."""
    n = len(o)
    for i in range(j, n):
        if i > j and t[i] >= flat:
            return i, (o[i] if side > 0 else o[i] + spr[i]), 2
        if side > 0:
            if i > j and o[i] <= stop:
                return i, o[i], 0
            if l[i] <= stop:
                return i, stop, 0
            if i > j and o[i] >= tgt:
                return i, o[i], 1
            if h[i] >= tgt:
                return i, tgt, 1
        else:
            ao, ah, al = o[i] + spr[i], h[i] + spr[i], l[i] + spr[i]
            if i > j and ao >= stop:
                return i, ao, 0
            if ah >= stop:
                return i, stop, 0
            if i > j and ao <= tgt:
                return i, ao, 1
            if al <= tgt:
                return i, tgt, 1
    return -1, np.nan, -1


def build(cfg: dict, market: str = "GOLD", bars: pd.DataFrame | None = None) -> pd.DataFrame:
    CLUSTER, BUF, MIN_TGT, FALLBACK_R, TGT_RANGE, MIN_RISK, MIN_RR = (cfg[k] for k in (
        "cluster", "buf", "min_tgt", "fallback_r", "tgt_range", "min_risk", "min_rr"))
    USE, MIN_SRC = cfg["use"], cfg["min_src"]
    if market == "GOLD":
        c = costs()
        comm_frac, comm_fix = 0.0, c["commission_lot_rt"] / c["contract_oz"]
        max_spr = c["max_spread_pts"] * c["point"]
        b = bars if bars is not None else prepare_bars(load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE))
    else:
        from .markets import load_market
        b, comm_frac, comm_fix, max_spr = load_market(market, KEY, PURPOSE + " (multi-market)")
    t = b.index
    o, hh, ll, cc = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    spr = b["spread_px"].to_numpy(np.float64)
    tns = t.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    mod = b["ny_mod"].to_numpy()
    tday = b["tday"].to_numpy()
    ok_entry = (~b["entry_ban"].to_numpy()) & (~b["news_block"].to_numpy()) & (spr <= max_spr)

    atr = wilder_atr_h1(b)
    atr_t, atr_v = atr.index.as_unit("ns").asi8, atr.to_numpy()

    day = b.groupby("tday").agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    days = day.index.to_numpy()
    asia_m = (mod >= 1080) | (mod < ASIA_END)
    lon_m = (mod >= ASIA_END) & (mod < LON_END)
    asia = b[asia_m].groupby("tday").agg(high=("high", "max"), low=("low", "min")).reindex(day.index)
    lon = b[lon_m].groupby("tday").agg(high=("high", "max"), low=("low", "min")).reindex(day.index)
    wk = day.index - pd.to_timedelta(day.index.dayofweek, unit="D")
    week = day.groupby(wk).agg(high=("high", "max"), low=("low", "min"))
    prev_wk = week.shift(1).reindex(wk)
    D = {"pdh": day.high.shift(1).to_numpy(), "pdl": day.low.shift(1).to_numpy(), "pdc": day.close.shift(1).to_numpy(),
         "pwh": prev_wk.high.to_numpy(), "pwl": prev_wk.low.to_numpy(),
         "ash": asia.high.to_numpy(), "asl": asia.low.to_numpy(), "ldh": lon.high.to_numpy(), "ldl": lon.low.to_numpy()}

    m1 = b[["open", "high", "low", "close", "tick_volume", "spread_f", "srv"]]
    h4 = build_tf(m1, "H4")
    fr4 = fractals(h4, h4["avail_utc"])
    h1 = b[["high", "low"]].resample("1h").agg({"high": "max", "low": "min"}).dropna()
    fr1 = fractals(h1, pd.Series(h1.index + pd.Timedelta(hours=1), index=h1.index))
    for d in (fr4, fr1):
        for k in d:
            d[k] = (pd.DatetimeIndex(d[k][0]).tz_convert("UTC").as_unit("ns").asi8.view("M8[ns]"),
                    pd.DatetimeIndex(d[k][1]).tz_convert("UTC").as_unit("ns").asi8.view("M8[ns]"), d[k][2])

    hour_start = np.flatnonzero(np.r_[True, (tns[1:] // 3_600_000_000_000) != (tns[:-1] // 3_600_000_000_000)])
    hour_end = np.r_[hour_start[1:], len(b)]
    rows, last_touch = [], {}
    for s, e in zip(hour_start, hour_end):
        if s == 0:
            continue
        hns = tns[s] - tns[s] % 3_600_000_000_000
        ai = np.searchsorted(atr_t, hns, side="right") - 1
        if ai < 0:
            continue
        a = atr_v[ai]
        px = cc[s - 1]
        td = tday[s]
        di = np.searchsorted(days, td)
        if di == 0:
            continue
        lv, sr = [], []
        hm = mod[s] - mod[s] % 60
        use = [("pdh", "PDH"), ("pdl", "PDL"), ("pdc", "PDC"), ("pwh", "PWH"), ("pwl", "PWL")]
        if ASIA_END <= hm < ROLL:
            use += [("ash", "ASH"), ("asl", "ASL")]
        if LON_END <= hm < ROLL:
            use += [("ldh", "LDH"), ("ldl", "LDL")]
        for col, name in use:
            v = D[col][di]
            if np.isfinite(v) and name in USE:
                lv.append(v); sr.append(BIT[name])
        hd = np.datetime64(int(hns), "ns")
        for fr, win, last, hb, lb in ((fr4, np.timedelta64(cfg["h4_days"], "D"), cfg["h4_last"], "H4H", "H4L"),
                                      (fr1, np.timedelta64(2, "D"), 3, "H1H", "H1L")):
            if hb not in USE:
                continue
            for v in recent(fr["H"], hd, win, last):
                lv.append(v); sr.append(BIT[hb])
            for v in recent(fr["L"], hd, win, last):
                lv.append(v); sr.append(BIT[lb])
        if "RND" in USE:
            st = round_step(px)
            for v in np.arange(np.ceil((px - TGT_RANGE * a) / st) * st, px + TGT_RANGE * a, st):
                lv.append(v); sr.append(BIT["RND"])
        if not lv:
            continue
        cl = cluster(np.asarray(lv, float), np.asarray(sr, np.int64), CLUSTER * a)
        zones = [z for z in cl if z[2] >= MIN_SRC and px - TGT_RANGE * a < (z[0] + z[1]) / 2 < px + TGT_RANGE * a]
        if not zones:
            continue
        prev_c = cc[s - 1:e - 1]
        for zlo, zhi, nsrc, mask in zones:
            for appr, hit in ((-1, (prev_c > zhi) & (ll[s:e] <= zhi)), (1, (prev_c < zlo) & (hh[s:e] >= zlo))):
                w = np.flatnonzero(hit)
                if not len(w):
                    continue
                k = s + w[0]
                key = (td, appr)
                prev = [x for x in last_touch.get(key, []) if tns[k] - x[2] < DEDUP_MIN * 60_000_000_000
                        and zlo - CLUSTER * a <= x[1] and zhi + CLUSTER * a >= x[0]]
                last_touch.setdefault(key, []).append((zlo, zhi, tns[k]))
                if prev:
                    continue
                ups = [z for z in cl if z[0] >= zhi + MIN_TGT * a]
                dns = [z for z in cl if z[1] <= zlo - MIN_TGT * a]
                up_lv = ups[0][0] if ups else np.nan
                dn_lv = dns[-1][1] if dns else np.nan
                kind, m = None, -1
                for q in range(k, min(k + CONF_MIN, len(b))):
                    if tday[q] != td:
                        break
                    back = cc[q] > zhi if appr < 0 else cc[q] < zlo
                    thru = cc[q] < zlo if appr < 0 else cc[q] > zhi
                    if back or thru:
                        kind, m = ("bounce" if back else "break"), q
                        break
                if kind is None:
                    continue
                j = m + 1
                if j >= len(b) or tns[j] - tns[m] != 60_000_000_000 or not ok_entry[j] or tns[j] >= flat[j] - 15 * 60_000_000_000:
                    continue
                side = -appr if kind == "bounce" else appr
                fill = o[j] + spr[j] if side > 0 else o[j]
                if kind == "bounce":
                    stop = (min(zlo, ll[k:m + 1].min()) - BUF * a) if side > 0 else (max(zhi, hh[k:m + 1].max()) + BUF * a)
                else:
                    stop = (zhi + BUF * a) if side < 0 else (zlo - BUF * a)
                risk = side * (fill - stop)
                floored = risk < MIN_RISK * a
                if floored:
                    stop, risk = fill - side * MIN_RISK * a, MIN_RISK * a
                nxt = up_lv if side > 0 else dn_lv
                has_next = bool(np.isfinite(nxt) and 0 < side * (nxt - fill) <= TGT_RANGE * a)
                tgt = nxt if has_next else fill + side * FALLBACK_R * risk
                if side * (tgt - fill) < MIN_RR * risk:
                    continue
                xi, xpx, why = simulate(o, hh, ll, spr, tns, flat[j], j, side, stop, tgt)
                if xi < 0:
                    continue
                rows.append({
                    "k": k, "m": m, "j": j, "xi": xi, "t_dec": t[m] + pd.Timedelta(minutes=1), "tday": td,
                    "kind": kind, "side": side, "appr": appr, "zlo": zlo, "zhi": zhi, "n_src": nsrc,
                    "mask": mask, "atr": a, "fill": fill, "stop": stop, "tgt": tgt, "has_next": has_next,
                    "floored": floored, "risk": risk, "exit_px": xpx, "why": int(why),
                    "r": (side * (xpx - fill) - comm_fix - comm_frac * fill) / risk,
                })
    return pd.DataFrame(rows), b


def main(name: str = "v1", market: str = "GOLD") -> None:
    t0 = time.time()
    out = DATASETS / (f"zones_{name}" if market == "GOLD" else f"zones_{name}_{market}")
    out.mkdir(parents=True, exist_ok=True)
    tr, _ = build(CONFIGS[name], market)
    tr.to_parquet(out / "trades.parquet")
    print(f"{len(tr)} trades, {tr.groupby(['k']).ngroups} touches, {time.time() - t0:.0f}s")
    print(tr.groupby("kind").agg(n=("r", "size"), r=("r", "mean"), win=("why", lambda x: (x == 1).mean()),
                                 stop=("why", lambda x: (x == 0).mean()), rr=("risk", "mean")))


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else "v1", sys.argv[2] if len(sys.argv) > 2 else "GOLD")
