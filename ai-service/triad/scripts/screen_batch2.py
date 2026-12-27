"""Batch 2 of new gold ideas — direction screen (no trade rules). All signals use closed bars only.

A  LDN→NY continuation : at 08:29 NY, London move (03:00→now) ≥ x × daily ATR → continue
B  ASIA→LDN continuation: at 02:59 NY, Asia move (18:00→now) ≥ x × daily ATR → continue
C  NR7 / INSIDE DAY next-day breakout: first M1 close beyond the prior day's high/low → continue
D  MTF alignment at LDN (03:00) / NY (08:30) open: H1 (close vs EMA50), H4 (EMA20 slope), D1 (close vs SMA20) agree
E  Wyckoff on M15: ABSORPTION (tick vol ≥ 2.5× median, range ≤ 0.6× median) → against the prior hour's move;
   CLIMAX (vol ≥ 3×, range ≥ 2×) → against the climax bar
F  SMT divergence gold vs silver on M15: gold prints a new day high (low), silver does not → reversal
G  MA pullback in trend: H4 EMA20 rising & price above H1 EMA50, M15 closes back above its EMA20 after a close below → long (mirror)
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.excursion import scan, summarize
from tsr.features import context_arrays
from tsr.levels import build_levels, htf_atr

START = pd.Timestamp("2019-01-01", tz="UTC")
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
arr = context_arrays(bars, lv)
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
idx = bars.index
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
ny = idx.tz_convert("America/New_York")
nym = ny.hour * 60 + ny.minute
atr_d1 = arr["atr_d1"]
SIG = {}

# A / B: session continuation
def session_cont(start_min: int, at_min: int, x: float, name: str):
    at = np.flatnonzero(nym == at_min)
    # price at the session start (open of the bar at start_min on the same trading day)
    st = pd.Series(np.where(nym == start_min, o, np.nan)).groupby(day).transform("max").to_numpy()
    mv = (c[at] - st[at]) / atr_d1[at]
    m = np.isfinite(mv) & (np.abs(mv) >= x)
    SIG[name] = (at[m], np.sign(mv[m]).astype(int))

for x in (0.5, 1.0):
    session_cont(180, 8 * 60 + 29, x, f"A LDN→NY continuation (move ≥ {x} D-ATR)")
    session_cont(18 * 60, 2 * 60 + 59, x, f"B ASIA→LDN continuation (move ≥ {x} D-ATR)")

# C: NR7 / inside day → next-day breakout of that day's range
g = bars.groupby(day)
D = pd.DataFrame({"h": g.high.max(), "l": g.low.min()})
D["rng"] = D.h - D.l
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["inside"] = (D.h < D.h.shift()) & (D.l > D.l.shift())
prev = D.shift(1)
for flag in ("nr7", "inside"):
    ph, pl, pf = (prev[k].reindex(day).to_numpy() for k in ("h", "l", flag))
    pf = pf.astype(bool) & np.isfinite(ph)
    up = pf & (c > ph) & (mins >= 30)
    dn = pf & (c < pl) & (mins >= 30)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["d"] = day[ev.i.to_numpy()]
    ev = ev.sort_values("i").drop_duplicates("d")          # first break of the day
    SIG[f"C {flag.upper()} → next-day breakout"] = (ev.i.to_numpy(), ev.s.to_numpy())

# D: multi-timeframe alignment at session opens
dc = bars.groupby(day).close.last()
sma20 = dc.rolling(20).mean()
d1 = np.sign(dc - sma20).shift(1).reindex(day).to_numpy()
h1s = np.sign(c - arr["ema50_h1"])
h4s = np.sign(arr["ema20_h4"] - arr["ema20_h4_prev"])
for name, at_min in (("LDN", 180), ("NY", 510)):
    at = np.flatnonzero(nym == at_min) - 1      # decide at the close of the bar before the open
    al = (h1s[at] == h4s[at]) & (h4s[at] == d1[at]) & (h1s[at] != 0)
    SIG[f"D MTF aligned at {name} open"] = (at[al], h1s[at][al].astype(int))

# E: Wyckoff absorption / climax on M15
m15 = bars.resample("15min", label="left", closed="left").agg(
    {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}).dropna()
li = idx.searchsorted(m15.index + pd.Timedelta(minutes=15)) - 1
ok = (li > 0) & (li < len(bars) - 2)
m15, li = m15[ok], li[ok]
rng15 = (m15.high - m15.low)
vr = (m15.tick_volume / m15.tick_volume.rolling(96, min_periods=40).median().shift(1)).to_numpy()
rr = (rng15 / rng15.rolling(96, min_periods=40).median().shift(1)).to_numpy()
prior = (m15.close - m15.close.shift(4)).to_numpy()
absorb = (vr >= 2.5) & (rr <= 0.6) & (prior != 0)
SIG["E ABSORPTION → against prior hour"] = (li[absorb], -np.sign(prior[absorb]).astype(int))
clim = (vr >= 3) & (rr >= 2) & (m15.close != m15.open).to_numpy()
SIG["E CLIMAX → against the climax bar"] = (li[clim], -np.sign((m15.close - m15.open).to_numpy()[clim]).astype(int))

# F: SMT divergence gold vs silver (M15, new day high/low)
sv = load_bars("XAGUSD")
s15 = sv.resample("15min", label="left", closed="left").agg({"high": "max", "low": "min"}).reindex(m15.index)
d15 = day[li]
gh = m15.high.groupby(d15).cummax().to_numpy()
gl = m15.low.groupby(d15).cummin().to_numpy()
gh_prev = pd.Series(gh).groupby(d15).shift(1).to_numpy()
gl_prev = pd.Series(gl).groupby(d15).shift(1).to_numpy()
sh = s15.high.groupby(d15).cummax().to_numpy()
sl_ = s15.low.groupby(d15).cummin().to_numpy()
sh_prev = pd.Series(sh).groupby(d15).shift(1).to_numpy()
sl_prev = pd.Series(sl_).groupby(d15).shift(1).to_numpy()
new_gh = m15.high.to_numpy() > gh_prev
new_gl = m15.low.to_numpy() < gl_prev
s_conf_h = s15.high.to_numpy() > sh_prev
s_conf_l = s15.low.to_numpy() < sl_prev
smt_bear = new_gh & ~s_conf_h & np.isfinite(sh_prev)
smt_bull = new_gl & ~s_conf_l & np.isfinite(sl_prev)
ev = pd.concat([pd.DataFrame({"i": li[smt_bear], "s": -1, "d": d15[smt_bear]}),
                pd.DataFrame({"i": li[smt_bull], "s": 1, "d": d15[smt_bull]})]).sort_values("i")
SIG["F SMT divergence gold vs silver → reversal (all)"] = (ev.i.to_numpy(), ev.s.to_numpy())
ev1 = ev.drop_duplicates(["d", "s"])
SIG["F SMT divergence → reversal (first per day/side)"] = (ev1.i.to_numpy(), ev1.s.to_numpy())
both_conf = (new_gh & s_conf_h)
SIG["F (contrast) gold+silver both new high → continue"] = (li[both_conf], np.ones(both_conf.sum(), int))

# G: MA pullback in trend (M15 EMA20 reclaim)
e20 = m15.close.ewm(span=20, adjust=False).mean().to_numpy()
cc = m15.close.to_numpy()
cprev = np.r_[cc[0], cc[:-1]]
eprev = np.r_[e20[0], e20[:-1]]
tr_up = (h4s[li] > 0) & (c[li] > arr["ema50_h1"][li])
tr_dn = (h4s[li] < 0) & (c[li] < arr["ema50_h1"][li])
long_ = tr_up & (cprev < eprev) & (cc > e20)
short_ = tr_dn & (cprev > eprev) & (cc < e20)
ev = pd.concat([pd.DataFrame({"i": li[long_], "s": 1}), pd.DataFrame({"i": li[short_], "s": -1})]).sort_values("i")
ev = ev[~pd.Series(idx[ev.i.to_numpy()].floor("2h")).duplicated().to_numpy()]
SIG["G MA pullback in trend (M15 EMA20 reclaim)"] = (ev.i.to_numpy(), ev.s.to_numpy())

# benchmarks
v = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
v = v[v.p_raw >= v.loc[v.period == "OOS 2019-22", "p_raw"].quantile(0.95)]
SIG["v1.2 picks (reference edge)"] = (v.sig_i.to_numpy(), v.side.to_numpy())
rng = np.random.default_rng(1)
pool = np.flatnonzero((mins >= 30) & (mins < 22 * 60) & (idx >= START) & (idx < pd.Timestamp("2026-01-09", tz="UTC")))
ri = np.sort(rng.choice(pool, 30000, replace=False))
SIG["RANDOM (same hours, random side)"] = (ri, rng.choice([-1, 1], len(ri)))
drift = np.nanmean(scan(bars, ri + 1, np.ones(len(ri)), atr[ri])[0], axis=0)

rows = []
for name, (si, side) in SIG.items():
    si, side = np.asarray(si, dtype=int), np.asarray(side, dtype=int)
    k = (si >= 0) & (si < len(bars) - 2) & (side != 0)
    si, side = si[k], side[k]
    k = (mins[si] >= 30) & (mins[si] < 22 * 60) & (idx[si] >= START) & np.isfinite(atr[si])
    si, side = si[k], side[k]
    for per, m in (("2019-22", idx[si] < SEL_END), ("2023-26", idx[si] >= SEL_END)):
        if m.sum() < 20:
            continue
        s = summarize(scan(bars, si[m] + 1, side[m], atr[si[m]]), drift, side[m])
        rows.append({"signal": name, "period": per, "per_day": m.sum() / (1040 if per == "2019-22" else 790),
                     **{kk: s[kk] for kk in ("n", "+1_before_-1", "+2_before_-2", "drift_240m", "t_240m",
                                             "drift_1440m", "MAE_before_+1_median")}})
res = pd.DataFrame(rows).pivot_table(index="signal", columns="period", sort=False,
                                     values=["n", "per_day", "+1_before_-1", "+2_before_-2", "drift_240m", "t_240m",
                                             "drift_1440m", "MAE_before_+1_median"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res["min_+1"] = res[["+1_before_-1 2019-22", "+1_before_-1 2023-26"]].min(axis=1)
res = res.sort_values("min_+1", ascending=False)
md = ["# Batch 2 — direction screen (gold)\n", "Random ≈ 0.50, v1.2 ≈ 0.55. Sorted by the worse period.\n",
      res.round(3).to_markdown()]
(config.REPORTS / "screen_batch2.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
