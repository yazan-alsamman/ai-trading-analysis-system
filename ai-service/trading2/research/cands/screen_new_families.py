"""Descriptive screen (NOT a trial) of six NEW candidate families, same geometry/costs as screen_candidates.py.

ORB      first M1 close outside the first-15-min range of the London 08:00, NY 08:30 and NY 09:30 opens, within 90 min;
         first per side per open. Natural side = breakout side.
STRETCH  |close - day VWAP| >= 2.5 sigma (sigma = expanding std of close - VWAP within the trading day, >= 60 bars),
         then the first bar closing back inside 2.5 sigma; natural side = toward VWAP; 30-min cool-down per side.
RETEST   after a LEVEL break, the first bar touching the level again 15-180 min later while every close since the break
         stayed on the break side, closing on the break side; natural side = break side.
POSTNEWS USD importance-3 release at T: first close beyond the [T, T+15 min) range during T+20 .. T+90 min, first per side.
USDLEAD  EURUSD 5-min log change >= 2 sigma (rolling 2000-bar std of 5-min changes) while gold's 5-min |change| <= 0.5
         sigma; natural side = sign of EURUSD move (weaker USD -> gold up); 30-min cool-down per side.
FIX      5 min after the London AM (10:30) and PM (15:00) fix; natural side = direction of the move fix-30 .. fix+5 min.
Also: overlap = share of a family's candidates with an existing candidate (six SWARM families + REJECT), same side,
within +-5 bars.

Run:  D:/trading_senior/.venv/Scripts/python.exe research/cands/screen_new_families.py
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
from screen_candidates import OUT, ZERO, orders, reject_events, summarize  # noqa: E402
from run_t4 import COST, CUT  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.setups import level_events  # noqa: E402


def _cool(i, s, gap):
    o = np.argsort(i, kind="stable"); i, s = i[o], s[o]
    out = []
    for sd in (1, -1):
        last = -10 ** 9
        for j in i[s == sd]:
            if j - last >= gap:
                out.append((j, sd)); last = j
    return out


def fam_orb(bars, b):
    idx = bars.index; c, h, l = bars.close.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy()
    out = []
    for tz, hh, mm in (("Europe/London", 8, 0), ("America/New_York", 8, 30), ("America/New_York", 9, 30)):
        loc = idx.tz_convert(tz)
        starts = np.flatnonzero((loc.hour == hh) & (loc.minute == mm))
        for a in starts:
            e = a + 15
            if e + 90 >= len(c) or idx[e] - idx[a] != pd.Timedelta(minutes=15):
                continue
            hi, lo = h[a:e].max(), l[a:e].min()
            w = np.arange(e, e + 90)
            for sd, m in ((1, c[w] > hi), (-1, c[w] < lo)):
                k = np.flatnonzero(m)
                if len(k):
                    out.append((w[k[0]], sd))
    F = pd.DataFrame(out, columns=["i", "trig"])
    return F[b["okm"][F.i.to_numpy()]].assign(family="ORB")


def fam_stretch(bars, b):
    c = bars.close.to_numpy(); v = np.maximum(bars.tick_volume.to_numpy().astype(float), 1.0)
    tp = (bars.high.to_numpy() + bars.low.to_numpy() + c) / 3
    day = pd.Series(b["day"])
    vw = (pd.Series(tp * v).groupby(day).cumsum() / pd.Series(v).groupby(day).cumsum()).to_numpy()
    dev = c - vw
    g = pd.Series(dev).groupby(day)
    sig = g.transform(lambda x: x.expanding(60).std()).to_numpy()
    z = dev / sig
    zp = np.r_[np.nan, z[:-1]]
    with np.errstate(invalid="ignore"):
        up_back = (zp >= 2.5) & (z < 2.5)          # was stretched up, closes back -> short
        dn_back = (zp <= -2.5) & (z > -2.5)
    ok = b["okm"] & np.r_[False, day.to_numpy()[1:] == day.to_numpy()[:-1]]
    i = np.r_[np.flatnonzero(up_back & ok), np.flatnonzero(dn_back & ok)]
    s = np.r_[-np.ones((up_back & ok).sum(), int), np.ones((dn_back & ok).sum(), int)]
    return pd.DataFrame(_cool(i, s, 30), columns=["i", "trig"]).assign(family="STRETCH")


def fam_retest(bars, b):
    c, h, l = bars.close.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy()
    ev = level_events(bars, b["lv"]); ev = ev[ev.kind.str.startswith("break")]
    out = []
    N = len(c)
    for i0, L, kind in zip(ev.i.to_numpy(), ev.level.to_numpy(), ev.kind.to_numpy()):
        sd = 1 if kind == "break_up" else -1
        e = min(i0 + 181, N)
        seg = np.arange(i0 + 1, e)
        touch = (l[seg] <= L) if sd > 0 else (h[seg] >= L)
        k = np.flatnonzero(touch)
        if not len(k) or k[0] < 14:
            continue
        j = seg[k[0]]
        side_ok = (c[i0 + 1:j + 1] > L).all() if sd > 0 else (c[i0 + 1:j + 1] < L).all()
        if side_ok:
            out.append((j, sd))
    F = pd.DataFrame(out, columns=["i", "trig"]).drop_duplicates(["i", "trig"])
    return F[b["okm"][F.i.to_numpy()]].assign(family="RETEST")


def fam_postnews(bars, b, cal):
    idx = bars.index; c, h, l = bars.close.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy()
    ts = pd.DatetimeIndex(cal.loc[(cal.currency == "USD") & (cal.importance >= 3), "ts"].dt.tz_convert("UTC").unique())
    ts = ts[(ts >= idx[0]) & (ts < idx[-1] - pd.Timedelta(hours=2))]
    out = []
    for T in ts:
        a = idx.searchsorted(T); e = a + 15
        if e + 75 >= len(c) or idx[e] - idx[a] != pd.Timedelta(minutes=15):
            continue
        hi, lo = h[a:e].max(), l[a:e].min()
        w = np.arange(a + 20, a + 90)
        for sd, m in ((1, c[w] > hi), (-1, c[w] < lo)):
            k = np.flatnonzero(m)
            if len(k):
                out.append((w[k[0]], sd))
    F = pd.DataFrame(out, columns=["i", "trig"]).drop_duplicates(["i", "trig"])
    return F[b["okm"][F.i.to_numpy()]].assign(family="POSTNEWS")


def fam_usdlead(bars, b):
    eu = load_bars("EURUSD", allow_lockbox=True)
    eu = eu[~eu.index.duplicated()].close.reindex(bars.index).ffill(limit=2)
    ge = np.log(bars.close); el = np.log(eu)
    g5, e5 = (ge - ge.shift(5)).to_numpy(), (el - el.shift(5)).to_numpy()
    sg = pd.Series(g5).rolling(2000, min_periods=500).std().shift(1).to_numpy()
    se = pd.Series(e5).rolling(2000, min_periods=500).std().shift(1).to_numpy()
    with np.errstate(invalid="ignore"):
        m = b["okm"] & (np.abs(e5) >= 2 * se) & (np.abs(g5) <= 0.5 * sg)
    i = np.flatnonzero(m); s = np.sign(e5[i]).astype(int)
    return pd.DataFrame(_cool(i, s, 30), columns=["i", "trig"]).assign(family="USDLEAD")


def fam_fix(bars, b):
    idx = bars.index; c = bars.close.to_numpy()
    loc = idx.tz_convert("Europe/London")
    out = []
    for hh, mm in ((10, 30), (15, 0)):
        for a in np.flatnonzero((loc.hour == hh) & (loc.minute == mm)):
            j, p = a + 5, a - 30
            if p < 0 or j >= len(c) or idx[j] - idx[p] != pd.Timedelta(minutes=35):
                continue
            d = c[j] - c[p]
            if d != 0:
                out.append((j, int(np.sign(d))))
    F = pd.DataFrame(out, columns=["i", "trig"])
    return F[b["okm"][F.i.to_numpy()]].assign(family="FIX")


def overlap(F_new, F_old, win=5):
    res = {}
    for fam, g in F_new.groupby("family"):
        hit = np.zeros(len(g), bool)
        for sd in (1, -1):
            old = np.sort(F_old.i.to_numpy()[F_old.trig.to_numpy() == sd])
            m = g.trig.to_numpy() == sd
            x = g.i.to_numpy()[m]
            k = np.searchsorted(old, x - win)
            near = (k < len(old)) & (old[np.minimum(k, len(old) - 1)] <= x + win)
            hit[np.flatnonzero(m)] = near
        res[fam] = hit.mean()
    return pd.Series(res, name="overlap")


def main():
    t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < CUT)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    F_old = pd.concat([intraf.families(bars, b), reject_events(bars, b)], ignore_index=True)
    parts = [fam_orb(bars, b), fam_stretch(bars, b), fam_retest(bars, b), fam_postnews(bars, b, cal),
             fam_usdlead(bars, b), fam_fix(bars, b)]
    F = pd.concat(parts, ignore_index=True)[["i", "trig", "family"]]
    print(F.family.value_counts().to_string(), f"({time.time()-t0:.0f}s)", flush=True)
    ov = overlap(F, F_old)
    o = orders(bars, b, cal, F)
    t = simulate(bars, o, COST)
    t["r0"] = simulate(bars, o, ZERO).r.to_numpy()
    t = t[t.filled].reset_index(drop=True)
    t[["family", "rel", "var", "i", "side", "entry_time", "exit_time", "reason", "r", "r0", "risk"]].to_parquet(
        f"{OUT}/screen_new_trades.parquet")
    S = summarize(t)
    S0 = pd.read_csv(f"{OUT}/screen_summary.csv")
    S = pd.concat([S, S0[S0.family == "CONTROL"]], ignore_index=True)
    S.to_csv(f"{OUT}/screen_new_summary.csv", index=False)
    lines = [f"=== new-family screen {pd.Timestamp.now()}  (descriptive, not a trial)",
             "overlap with existing candidates (same side, +-5 bars):", ov.round(3).to_string()]
    for rel in ("nat", "opp"):
        v = S[(S["var"] == "VEOD") & (S.rel == rel)].pivot(index="family", columns="period",
                                                           values=["per_day", "gross", "net", "win", "t_day"])
        lines += [f"\n--- VEOD side={rel} ---", v.round(3).to_string()]
    v = t[(t["var"] == "VEOD") & (t.rel == "nat")]
    lines += ["\n--- gross R by year, VEOD, natural side ---",
              v.groupby(["family", v.entry_time.dt.year]).r0.mean().unstack().round(3).to_string()]
    txt = "\n".join(lines) + f"\n(total {time.time()-t0:.0f}s)"
    print(txt)
    open(f"{OUT}/screen_new_result.txt", "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
