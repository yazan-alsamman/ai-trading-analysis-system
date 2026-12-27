"""BTC-TRIAD Phase 3: BREAKOUT-B rule brain (registration in docs/BTC_TRIAD.md). 18 variants on 2017–2025,
registered selection rule, random-time placebo. Lockbox never loaded.
Usage: python scripts/btc_triad_p3.py
"""
import itertools

import numpy as np
import pandas as pd

from tsr import btc_triad as bt
from tsr.backtest import apply_swap, simulate
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

bars = load_bars("BTCUSD")
cost = INSTRUMENTS["BTCUSD"]["cost"]
h = bt.h1_frame(bars)
h = h[h.index < pd.Timestamp("2026-01-01", tz="UTC")]
fam = bt.families(h)
RNG = np.random.default_rng(23)
CAP = 3


def entries(name: str) -> pd.Series:
    if name == "D7":
        return fam["S_DAYEXT7"]
    if name == "PW":
        return fam["L_PW"]
    s = fam["S_DAYEXT7"].copy()
    pw = fam["L_PW"]
    uk = h.index.floor("1D")
    both = pd.DataFrame({"s": s.where(s != 0, pw), "d": uk})
    # one entry per side per day: keep the first hour of each (day, side)
    out = pd.Series(0, index=h.index)
    nz = both[both.s != 0]
    first = ~nz.duplicated(subset=["d", "s"])
    out[nz.index[first]] = nz.s[first]
    return out


def gate(sig: pd.Series, g: str) -> pd.Series:
    if g == "none":
        return sig
    if g == "ema50":
        up, dn = h.dclose > h.dema50, h.dclose < h.dema50
    else:
        up, dn = h.dema20 > h.dema50, h.dema20 < h.dema50
    return sig.where(((sig > 0) & up) | ((sig < 0) & dn), 0)


def sim(idx, side, stop, swap_mult=1.0):
    x = h.iloc[idx]
    o = pd.DataFrame({"ts": x.ts.to_numpy(), "side": side, "atr": x.atr.to_numpy(), "spread": x.spread.to_numpy()})
    od = pd.DataFrame({"ts": o.ts, "side": o.side.astype(int), "entry_type": "market", "sl_dist": stop * o.atr,
                       "tp_r": np.nan, "force_exit_ts": o.ts + pd.Timedelta(hours=72)})
    t = simulate(bars, od, cost)
    t = t[t.filled]
    t = apply_swap(t, bt.SWAP_L * swap_mult, bt.SWAP_S * swap_mult)
    return t


def cap(t: pd.DataFrame) -> pd.DataFrame:
    keep = []
    open_ = {1: [], -1: []}
    for i, r in t.sort_values("entry_time").iterrows():
        s = int(r.side)
        open_[s] = [x for x in open_[s] if x > r.entry_time]
        if len(open_[s]) < CAP:
            open_[s].append(r.exit_time)
            keep.append(i)
    return t.loc[keep]


def book(t: pd.DataFrame) -> dict:
    t = t.sort_values("entry_time")
    cum = t.r.cumsum()
    dd = (cum - cum.cummax()).min()
    yr = t.groupby(t.entry_time.dt.year).r.sum()
    daily = t.groupby(t.exit_time.dt.floor("1D")).r.sum().reindex(
        pd.date_range("2017-01-15", "2025-12-31", freq="D", tz="UTC"), fill_value=0)
    return {"n": len(t), "R": t.r.mean(), "t": t.r.mean() / t.r.std(ddof=1) * np.sqrt(len(t)), "totR": t.r.sum(),
            "maxDD": dd, "ret_dd": t.r.sum() / abs(dd), "yrs_pos": int((yr > 0).sum()), "n_yrs": len(yr),
            "sharpe": daily.mean() / daily.std() * np.sqrt(365), "R_long": t.r[t.side > 0].mean(),
            "R_short": t.r[t.side < 0].mean(), "n_short": int((t.side < 0).sum())}, yr


years = h.index.year
pools = {y: np.flatnonzero(years == y) for y in np.unique(years)}
plc_cache = {}
rows, yrs = [], {}
for ent, g, stop in itertools.product(["D7", "PW", "D7+PW"], ["none", "ema50", "ema2050"], [0.5, 1.0]):
    sig = gate(entries(ent), g)
    idx = np.flatnonzero(sig.to_numpy() != 0)
    side = sig.to_numpy()[idx]
    t = sim(idx, side, stop)
    tc = cap(t)
    b, yr = book(tc)
    # placebo: 300 reps of random times (same year counts, same side mix), uncapped R/trade
    key = (ent, g, stop)
    yc = pd.Series(years[idx]).value_counts()
    n_rep = 300
    pidx = np.concatenate([RNG.choice(pools[y], n * n_rep) for y, n in yc.items()])
    pside = RNG.choice(side, len(pidx))
    rep = np.concatenate([np.tile(np.arange(n_rep), n) for y, n in yc.items()])
    pt = sim(pidx, pside, stop)
    prep = pd.Series(rep[pt.index.to_numpy()], index=pt.index)
    q = pt.r.groupby(prep).mean()
    b.update({"entry": ent, "gate": g, "stop": stop, "R_uncapped": t.r.mean(), "plc_q95": q.quantile(0.95),
              "plc_mean": q.mean()})
    tt = cap(sim(idx, side, stop, swap_mult=2.0))
    b["R_swap2x"], b["totR_swap2x"] = tt.r.mean(), tt.r.sum()
    rows.append(b)
    yrs[f"{ent}/{g}/s{stop}"] = yr
    print(key, round(b["R"], 3), round(b["ret_dd"], 2), b["yrs_pos"])

res = pd.DataFrame(rows)
res["eligible"] = (res.R_uncapped > res.plc_q95) & (res.yrs_pos >= 7) & (res.R_long > 0) & (res.R_short > 0)
simple = {"D7": 0, "PW": 0, "D7+PW": 1}
res["complexity"] = res.entry.map(simple) + (res.gate != "none").astype(int)
el = res[res.eligible].sort_values(["ret_dd", "complexity"], ascending=[False, True])
chosen = el.iloc[0] if len(el) else None
cols = ["entry", "gate", "stop", "n", "n_short", "R", "t", "totR", "maxDD", "ret_dd", "sharpe", "yrs_pos", "R_long",
        "R_short", "R_uncapped", "plc_q95", "plc_mean", "R_swap2x", "eligible"]
yt = pd.DataFrame(yrs).round(1)
md = ["# BTC-TRIAD Phase 3: BREAKOUT-B rule brain\n",
      "Registered in docs/BTC_TRIAD.md before the run. 2017–2025 (all already seen in P1/P2; no clean test inside). "
      "Cap 3 open per side, 72h, no TP. Swap placeholder −30/−10 %/yr (R_swap2x = double). Lockbox untouched.\n",
      f"## Registered selection: **{'NONE eligible → FAIL' if chosen is None else chosen.entry + ' / ' + chosen.gate + ' / s' + str(chosen.stop)}**\n",
      "## All variants\n", res.sort_values("ret_dd", ascending=False)[cols].round(3).to_markdown(index=False),
      "\n## Total R per year (capped book)\n", yt.to_markdown()]
(config.REPORTS / "btc_triad_p3.md").write_text("\n".join(md), encoding="utf-8")
print(res.sort_values("ret_dd", ascending=False)[cols].round(3).to_string())
print(yt.to_string())
print("CHOSEN:", None if chosen is None else chosen[cols].to_dict())
