"""Volume-profile definitions battery — direction screen (no trade rules) on gold.

Profiles from completed days only: P1 = prior day, P3 / P5 = composites of the last 3 / 5 days.
Signals (decided at M30 closes unless stated):
  ACC P{1,3,5} k{1,2,3}   k consecutive M30 closes outside the value area → continue (first per day/side)
  OPEN-DRIVE {LDN,NY}    session opens outside prior value and its first 30 min closes further away → continue
  OPEN-INSIDE FADE       session opens inside value; within 3h a 30-min bar pokes beyond VAH/VAL and closes back
                         inside → fade toward the POC
  NAKED POC {near,far}   an untouched POC from the last 10 days lies 0.5–2 (near) / 1–3 (far) H1 ATR away → move toward it
  LVN {P1,P5}            close enters a low-volume node (< 0.3× median bin) from a ≥ median bin → continue through it
  VALUE MIGRATION        prior day's value fully above / below the day before's → that direction at the LDN / NY open
Benchmarks: random (same hours), v1.2 picks. Pass bar: +1 before −1 clearly > 0.50 in BOTH periods.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.excursion import scan, summarize
from tsr.levels import build_levels, htf_atr
from tsr.profile import day_profiles

START = pd.Timestamp("2019-01-01", tz="UTC")
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
idx = bars.index
PROF = {L: day_profiles(bars, day, L) for L in (1, 3, 5)}

m30 = bars.resample("30min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min",
                                                               "close": "last"}).dropna()
li = idx.searchsorted(m30.index + pd.Timedelta(minutes=30)) - 1
ok = (li > 0) & (li < len(bars) - 2)
m30, li = m30[ok], li[ok]
d30 = day[li]
o30, h30, l30, c30 = (m30[k].to_numpy() for k in ("open", "high", "low", "close"))
ny = m30.index.tz_convert("America/New_York")
nymin = ny.hour * 60 + ny.minute


def pv(L: int, key: str) -> np.ndarray:
    P = PROF[L]
    return np.array([P[d][key] if d in P else np.nan for d in d30])


SIG = {}
same_day = np.r_[False, d30[1:] == d30[:-1]]
for L in (1, 3, 5):
    vah, val = pv(L, "vah"), pv(L, "val")
    pos = np.select([c30 > vah, c30 < val], [1, -1], 0)
    for k in (1, 2, 3):
        run = np.ones(len(pos), bool) & (pos != 0)
        for j in range(1, k):
            run &= np.r_[[False] * j, (pos[j:] == pos[:-j]) & (d30[j:] == d30[:-j])]
        df = pd.DataFrame({"i": li[run], "s": pos[run], "d": d30[run]}).drop_duplicates(["d", "s"])
        SIG[f"ACC P{L} k{k}"] = (df.i.to_numpy(), df.s.to_numpy())

vah1, val1, poc1 = pv(1, "vah"), pv(1, "val"), pv(1, "poc")
for name, start in (("LDN", 180), ("NY", 510)):
    m = nymin == start
    out_up = m & (o30 > vah1) & (c30 > o30) & (c30 > vah1)
    out_dn = m & (o30 < val1) & (c30 < o30) & (c30 < val1)
    SIG[f"OPEN-DRIVE {name}"] = (np.r_[li[out_up], li[out_dn]], np.r_[np.ones(out_up.sum()), -np.ones(out_dn.sum())])
    # open inside value → later rejection of a value edge within 3h → fade toward the POC
    inside_open = pd.Series(m & (o30 <= vah1) & (o30 >= val1), index=range(len(m)))
    open_day = pd.Series(np.where(inside_open, d30, None)).ffill().to_numpy()
    open_min = pd.Series(np.where(inside_open, nymin, np.nan)).ffill().to_numpy()
    win = (open_day == d30) & (nymin > open_min) & (nymin <= open_min + 180)
    rej_up = win & (h30 > vah1) & (c30 < vah1)
    rej_dn = win & (l30 < val1) & (c30 > val1)
    df = pd.concat([pd.DataFrame({"i": li[rej_up], "s": -1, "d": d30[rej_up]}),
                    pd.DataFrame({"i": li[rej_dn], "s": 1, "d": d30[rej_dn]})]).sort_values("i").drop_duplicates(["d", "s"])
    SIG[f"OPEN-INSIDE FADE {name}"] = (df.i.to_numpy(), df.s.to_numpy())

# naked POCs (daily POCs from the last 10 days, untouched since their own day ended)
daily = {d: PROF[1][d]["poc"] for d in PROF[1]}            # POC of the day BEFORE d, known from d's start
days_sorted = sorted(daily)
lo1, hi1 = bars.low.to_numpy(), bars.high.to_numpy()
pos_day = pd.Series(np.arange(len(bars))).groupby(day)
d_first = pos_day.min()
naked_rows = {"near": [], "far": []}
for kk, d in enumerate(days_sorted):
    poc = daily[d]                                         # created by day d-1, valid from d's first bar
    a = int(d_first[d])
    stop = int(d_first[days_sorted[min(kk + 10, len(days_sorted) - 1)]])
    touched = np.flatnonzero((lo1[a:stop] <= poc) & (hi1[a:stop] >= poc))
    end = a + touched[0] if len(touched) else stop        # naked until first touch
    sel = (li >= a) & (li < end)
    if not sel.any():
        continue
    dist = (poc - c30[sel]) / atr[li[sel]]
    for tag, (lo_d, hi_d) in (("near", (0.5, 2.0)), ("far", (1.0, 3.0))):
        hit = np.flatnonzero((np.abs(dist) >= lo_d) & (np.abs(dist) <= hi_d))
        if len(hit):
            j = hit[0]
            naked_rows[tag].append((li[sel][j], int(np.sign(dist[j]))))
for tag, rows_ in naked_rows.items():
    if rows_:
        a_ = np.array(rows_)
        SIG[f"NAKED POC {tag} → toward it"] = (a_[:, 0], a_[:, 1])

for L in (1, 5):
    P = PROF[L]
    share = np.full(len(c30), np.nan)
    share_prev = np.full(len(c30), np.nan)
    for j in range(1, len(c30)):
        d = d30[j]
        if d not in P:
            continue
        e, h = P[d]["edges"], P[d]["hist"]
        med = np.median(h[h > 0]) if (h > 0).any() else np.nan
        for arr_, price in ((share, c30[j]), (share_prev, c30[j - 1])):
            k_ = np.searchsorted(e, price) - 1
            if 0 <= k_ < len(h):
                arr_[j] = h[k_] / med
    m = same_day & (share < 0.3) & (share_prev >= 1.0)
    SIG[f"LVN P{L}: entering a low-volume node → continue"] = (li[m], np.sign(c30[m] - np.r_[c30[0], c30[:-1]][m]))

# value migration (prior day's value vs the day before's)
P1 = PROF[1]
dd = sorted(P1)
mig = {}
for a, b in zip(dd[:-1], dd[1:]):
    prev, cur = P1[a], P1[b]       # cur = profile of day b-1, prev = profile of day b-2
    mig[b] = 1 if cur["val"] > prev["vah"] else (-1 if cur["vah"] < prev["val"] else 0)
migv = np.array([mig.get(d, 0) for d in d30])
for name, start in (("LDN", 180), ("NY", 510)):
    m = (nymin == start) & (migv != 0)
    SIG[f"VALUE MIGRATION at {name} open"] = (li[m], migv[m])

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
                     **{kk: s[kk] for kk in ("n", "drift_240m", "t_240m", "drift_1440m", "+1_before_-1",
                                             "+2_before_-2", "MAE_before_+1_median")}})
res = pd.DataFrame(rows).pivot_table(index="signal", columns="period", sort=False,
                                     values=["n", "per_day", "+1_before_-1", "+2_before_-2", "drift_240m", "t_240m",
                                             "drift_1440m", "MAE_before_+1_median"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res["min_+1"] = res[["+1_before_-1 2019-22", "+1_before_-1 2023-26"]].min(axis=1)
res = res.sort_values("min_+1", ascending=False)
md = ["# Volume-profile definitions battery — direction screen (gold)\n",
      "Sorted by the WORSE period's '+1 ATR before −1 ATR'. Random ≈ 0.50, v1.2 ≈ 0.55.\n",
      res.round(3).to_markdown()]
(config.REPORTS / "vp_screen.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
