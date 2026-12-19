"""NQ step 3 — direction screen of classic Nasdaq setups (no trade rules), closed bars only.

ORB 09:30 (5m / 15m)  first M1 close beyond the cash-open range within 2h → continue
OPEN DRIVE 15m        first 15 min after 09:30 moved ≥ 0.5 H1 ATR → continue
GAP & GO / GAP FILL   09:30 open vs 16:00 prior cash close ≥ 0.5 daily ATR; GO = first 5 min close in the gap direction
                      → continue; FILL = fade the gap at 09:31
NR7 / NR7-ID          prior day narrowest of 7 (and inside) → first close beyond its range → continue
COMPRESS              NR7 ∪ narrow week ∪ ATR5/ATR20 ≤ 0.75 breakouts (as gold)
VP-ACC P3 k3          3 M30 closes outside the 3-day composite value area → continue
Benchmarks: random (same hours) and NQ v1 picks (own model top 2%).
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.excursion import scan, summarize
from tsr.features import context_arrays
from tsr.levels import build_levels, htf_atr
from tsr.pipeline import build_trades, walk_forward
from tsr.profile import day_profiles

START = pd.Timestamp("2019-01-01", tz="UTC")
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
nq = load_bars("NAS100")
ni = INSTRUMENTS["NAS100"]
lv = build_levels(nq, round_step=ni["round_step"])
arr = context_arrays(nq, lv)
atr = htf_atr(nq, "1h", 24).to_numpy()
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
idx = nq.index
o, h, l, c = (nq[k].to_numpy() for k in ("open", "high", "low", "close"))
ny = idx.tz_convert("America/New_York")
nym = ny.hour * 60 + ny.minute
hours = (mins >= 30) & (mins < 22 * 60)
SIG = {}


def first_break(hi, lo, active, grp, name):
    up, dn = active & (c > hi), active & (c < lo)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["g"] = grp[ev.i.to_numpy()]
    ev = ev.sort_values("i").drop_duplicates("g")
    SIG[name] = (ev.i.to_numpy(), ev.s.to_numpy())


# ORB 09:30
for w in (5, 15):
    in_win = (nym >= 570) & (nym < 570 + w)
    g = pd.DataFrame({"h": h, "l": l, "d": day})[in_win].groupby("d").agg(h=("h", "max"), l=("l", "min"), n=("h", "size"))
    g = g[g.n >= w * 0.8]
    hi, lo = g.h.reindex(day).to_numpy(), g.l.reindex(day).to_numpy()
    first_break(hi, lo, (nym >= 570 + w) & (nym < 570 + w + 120), day, f"ORB 09:30 {w}m → continue")
# opening drive + gaps
s_pos = np.flatnonzero(nym == 570)
e15 = s_pos + 14
ok = (e15 < len(c)) & (nym[np.minimum(e15, len(c) - 1)] == 584)
mv = (c[e15[ok]] - o[s_pos[ok]]) / atr[e15[ok]]
m = np.abs(mv) >= 0.5
SIG["OPEN DRIVE 15m 09:30 → continue"] = (e15[ok][m], np.sign(mv[m]).astype(int))
prior_close = pd.Series(np.where(nym == 959, c, np.nan)).ffill().shift(1).to_numpy()   # last 15:59 close before
gap = (o[s_pos] - prior_close[s_pos]) / arr["atr_d1"][s_pos]
big = np.isfinite(gap) & (np.abs(gap) >= 0.5)
gs = np.sign(gap[big]).astype(int)
SIG["GAP FILL (fade ≥0.5 D-ATR gap at 09:30)"] = (s_pos[big], -gs)
e5 = s_pos[big] + 4
go = (c[e5] - o[s_pos[big]]) * gs > 0
SIG["GAP & GO (gap + first 5m in its direction)"] = (e5[go], gs[go])
# daily compression
gD = nq.groupby(day)
D = pd.DataFrame({"h": gD.high.max(), "l": gD.low.min(), "c": gD.close.last()})
D["rng"] = D.h - D.l
pc = D.c.shift()
tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["inside"] = (D.h < D.h.shift()) & (D.l > D.l.shift())
D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
P = D.shift(1)
ph, pl = P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy()
pf = lambda col: P[col].reindex(day).to_numpy() == True  # noqa: E731,E712
first_break(ph, pl, hours & pf("nr7"), day, "NR7 → breakout")
first_break(ph, pl, hours & pf("nr7") & pf("inside"), day, "NR7-ID → breakout")
gw = nq.groupby(week)
W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
PW = W.shift(1)
comp = []
for hi, lo, act, grp in ((ph, pl, hours & pf("nr7"), day),
                         (PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(),
                          hours & (PW.nr4.reindex(week).to_numpy() == True), week),  # noqa: E712
                         (ph, pl, hours & pf("volc"), day)):
    first_break(hi, lo, act, grp, "_tmp")
    comp.append(pd.DataFrame({"i": SIG["_tmp"][0], "s": SIG["_tmp"][1]}))
cmp_ = pd.concat(comp).sort_values("i")
cmp_["d"] = day[cmp_.i.to_numpy()]
cmp_ = cmp_.drop_duplicates("d")
SIG["COMPRESS (NR7∪NWEEK∪VOLC) → breakout"] = (cmp_.i.to_numpy(), cmp_.s.to_numpy())
del SIG["_tmp"]
# VP-ACC P3 k3
PROF = day_profiles(nq, day, 3)
m30 = nq.resample("30min", label="left", closed="left").agg({"close": "last"}).dropna()
li = idx.searchsorted(m30.index + pd.Timedelta(minutes=30)) - 1
ok = (li > 0) & (li < len(c) - 2)
m30, li = m30[ok], li[ok]
d30, c30 = day[li], m30.close.to_numpy()
vah = np.array([PROF[x]["vah"] if x in PROF else np.nan for x in d30])
val = np.array([PROF[x]["val"] if x in PROF else np.nan for x in d30])
pos = np.select([c30 > vah, c30 < val], [1, -1], 0)
run = pos != 0
for j in (1, 2):
    run &= np.r_[[False] * j, (pos[j:] == pos[:-j]) & (d30[j:] == d30[:-j])]
df = pd.DataFrame({"i": li[run], "s": pos[run], "d": d30[run]}).drop_duplicates(["d", "s"])
SIG["VP-ACC P3 k3 → continue"] = (df.i.to_numpy(), df.s.to_numpy())

# benchmarks
t, X = build_trades(nq, cal, ni["cost"], ni["round_step"], k=1.5)
p, _ = walk_forward(t, X)
oos = (t.period == "OOS 2019-22").to_numpy()
thr = np.nanquantile(p[oos], 0.98)
mtop = np.nan_to_num(p, nan=-1) >= thr
SIG["(ref) NQ v1 picks (own model top 2%)"] = (t.sig_i.to_numpy()[mtop], t.side.to_numpy()[mtop])
rng = np.random.default_rng(1)
pool = np.flatnonzero(hours & (idx >= START) & (idx < pd.Timestamp("2026-01-09", tz="UTC")))
ri = np.sort(rng.choice(pool, 30000, replace=False))
SIG["(ref) RANDOM"] = (ri, rng.choice([-1, 1], len(ri)))
drift = np.nanmean(scan(nq, ri + 1, np.ones(len(ri)), atr[ri], max_bars=1440)[0], axis=0)

rows = []
for name, (si, side) in SIG.items():
    si, side = np.asarray(si, dtype=int), np.asarray(side, dtype=int)
    k = (si >= 0) & (si < len(c) - 2) & (side != 0)
    si, side = si[k], side[k]
    k = (mins[si] >= 30) & (mins[si] < 22 * 60) & (idx[si] >= START) & np.isfinite(atr[si])
    si, side = si[k], side[k]
    for per, m in (("2019-22", idx[si] < SEL_END), ("2023-26", idx[si] >= SEL_END)):
        if m.sum() < 20:
            continue
        s = summarize(scan(nq, si[m] + 1, side[m], atr[si[m]], max_bars=1440), drift, side[m])
        rows.append({"signal": name, "period": per, "per_week": m.sum() / (208 if per == "2019-22" else 158),
                     **{kk: s[kk] for kk in ("n", "+0.5_before_-0.5", "+1_before_-1", "+2_before_-2", "drift_240m",
                                             "MAE_before_+1_median")}})
res = pd.DataFrame(rows).pivot_table(index="signal", columns="period", sort=False,
                                     values=["n", "per_week", "+0.5_before_-0.5", "+1_before_-1", "+2_before_-2",
                                             "drift_240m", "MAE_before_+1_median"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res["min_+1"] = res[["+1_before_-1 2019-22", "+1_before_-1 2023-26"]].min(axis=1)
res = res.sort_values("min_+1", ascending=False)
md = ["# Nasdaq classic setups — direction screen\n", "Random ≈ 0.50. Sorted by the worse period's +1 before −1.\n",
      res.round(3).to_markdown()]
(config.REPORTS / "screen_nasdaq.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
