"""Batch 3 of gold ideas — direction screen (no trade rules). Daily facts use COMPLETED trading days only.

a NR7-ID           prior day is NR7 AND inside day → first M1 close beyond its high/low today → continue
b H4-NR7           a completed H4 bar is the narrowest of the last 7 H4 bars → first close beyond it within 8h → continue
c H1-NR7           same on H1, within 4h
d VOL CONTRACTION  daily ATR(5)/ATR(20) ≤ 0.75 at the prior close → today's first break of the prior day range → continue
e NARROW ASIA      Asia range (18:00–02:00 NY) ≤ 0.35 daily ATR → first close beyond it after 02:00 NY → continue
f NARROW WEEK      prior week is the narrowest of the last 4 weeks → first break of its range this week → continue
g CLOSE LOCATION   prior day closed in its top/bottom 10% → that direction at 02:59 NY (pre-London)
h WIDE-RANGE DAY   prior day range ≥ 1.8 daily ATR and closed in its top/bottom 25% → that direction at 02:59 NY
i TURTLE SOUP      prior day traded beyond the 20-day high/low but closed back inside → reversal at 02:59 NY
j TWO STRONG DAYS  last two days each moved ≥ 0.7 daily ATR the same way → continue at 02:59 NY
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
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
idx = bars.index
c = bars.close.to_numpy()
ny = idx.tz_convert("America/New_York")
nym = ny.hour * 60 + ny.minute
SIG = {}


def first_break(hi: np.ndarray, lo: np.ndarray, active: np.ndarray, group: np.ndarray, name: str):
    up = active & (c > hi)
    dn = active & (c < lo)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["g"] = group[ev.i.to_numpy()]
    ev = ev.sort_values("i").drop_duplicates("g")
    SIG[name] = (ev.i.to_numpy(), ev.s.to_numpy())


g = bars.groupby(day)
D = pd.DataFrame({"o": g.open.first(), "h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
D["rng"] = D.h - D.l
pc = D.c.shift()
tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
D["atr14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
D["atr5"] = tr.rolling(5).mean()
D["atr20"] = tr.rolling(20).mean()
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["inside"] = (D.h < D.h.shift()) & (D.l > D.l.shift())
D["clv"] = (D.c - D.l) / D.rng.replace(0, np.nan)
D["hi20"] = D.h.shift(1).rolling(20).max()
D["lo20"] = D.l.shift(1).rolling(20).min()
P = D.shift(1)                                  # facts about the PRIOR (completed) day
pr = lambda col: P[col].reindex(day).to_numpy()  # noqa: E731
trade_hours = (mins >= 30) & (mins < 22 * 60)

# a / d: prior-day range breakouts with extra conditions
first_break(pr("h"), pr("l"), trade_hours & (pr("nr7") == True) & (pr("inside") == True), day, "a NR7-ID → breakout")  # noqa: E712
first_break(pr("h"), pr("l"), trade_hours & ((pr("atr5") / pr("atr20")) <= 0.75), day, "d VOL CONTRACTION (ATR5/20 ≤ 0.75) → breakout")

# b / c: intraday NR7 on H4 / H1
for rule, horizon, name in (("4h", 480, "b H4-NR7 → breakout ≤8h"), ("1h", 240, "c H1-NR7 → breakout ≤4h")):
    tf = bars.resample(rule, label="left", closed="left").agg({"high": "max", "low": "min"}).dropna()
    r = tf.high - tf.low
    nr = (r == r.rolling(7).min()) & (r > 0)
    done = tf.index + pd.Timedelta(rule)
    hi = pd.Series(np.where(nr, tf.high, np.nan), index=done)
    lo = pd.Series(np.where(nr, tf.low, np.nan), index=done)
    t_arm = pd.Series(np.where(nr, done, pd.NaT), index=done)
    k = np.searchsorted(done.to_numpy(), idx.to_numpy(), side="right") - 1
    kk = np.clip(k, 0, len(done) - 1)
    hi_a = pd.Series(hi.to_numpy()).ffill().to_numpy()[kk]
    lo_a = pd.Series(lo.to_numpy()).ffill().to_numpy()[kk]
    arm = pd.to_datetime(pd.Series(t_arm.to_numpy()).ffill().to_numpy()[kk], utc=True)
    age = (idx - arm).total_seconds() / 60
    grp = pd.Series(arm).astype("int64").to_numpy()
    first_break(hi_a, lo_a, trade_hours & (k >= 0) & (age >= 0) & (age <= horizon), grp, name)

# e: narrow Asia range → London breakout
asia_rng = arr["ash"] - arr["asl"]
first_break(arr["ash"], arr["asl"], trade_hours & np.isfinite(asia_rng) & (asia_rng <= 0.35 * arr["atr_d1"]) & (mins < 14 * 60),
            day, "e NARROW ASIA (≤0.35 D-ATR) → breakout")

# f: narrow week → breakout of last week's range this week
gw = bars.groupby(week)
W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
W["rng"] = W.h - W.l
W["nr4"] = W.rng == W.rng.rolling(4).min()
PW = W.shift(1)
first_break(PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(),
            trade_hours & (PW.nr4.reindex(week).to_numpy() == True), week, "f NARROW WEEK (NR4) → breakout")  # noqa: E712

# g–j: daily patterns, decided at 02:59 NY
at = np.flatnonzero((nym == 179) & (idx >= START))
def daily_sig(mask: np.ndarray, side: np.ndarray, name: str):
    m = mask[at] & (side[at] != 0)
    SIG[name] = (at[m], side[at][m].astype(int))

clv, rng_, atr14 = pr("clv"), pr("rng"), pr("atr14")
daily_sig(np.ones(len(c), bool), np.select([clv >= 0.9, clv <= 0.1], [1, -1], 0), "g CLOSE LOCATION (top/bottom 10%) → continue")
wide = rng_ >= 1.8 * P.atr14.shift(1).reindex(day).to_numpy()
daily_sig(wide, np.select([clv >= 0.75, clv <= 0.25], [1, -1], 0), "h WIDE-RANGE DAY → continue")
soup_s = np.select([(pr("h") > pr("hi20")) & (pr("c") < pr("hi20")), (pr("l") < pr("lo20")) & (pr("c") > pr("lo20"))], [-1, 1], 0)
daily_sig(np.ones(len(c), bool), soup_s, "i TURTLE SOUP (20-day false break) → reverse")
m1 = (P.c - P.o) / P.atr14
m2 = m1.shift(1)
two = np.select([(m1 >= 0.7) & (m2 >= 0.7), (m1 <= -0.7) & (m2 <= -0.7)], [1, -1], 0)
daily_sig(np.ones(len(c), bool), pd.Series(two, index=P.index).reindex(day).to_numpy(), "j TWO STRONG DAYS → continue")

# benchmarks + the batch-2 winner for reference
first_break(pr("h"), pr("l"), trade_hours & (pr("nr7") == True), day, "(ref) NR7 → breakout")  # noqa: E712
v = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
v = v[v.p_raw >= v.loc[v.period == "OOS 2019-22", "p_raw"].quantile(0.95)]
SIG["(ref) v1.2 picks"] = (v.sig_i.to_numpy(), v.side.to_numpy())
rng = np.random.default_rng(1)
pool = np.flatnonzero(trade_hours & (idx >= START) & (idx < pd.Timestamp("2026-01-09", tz="UTC")))
ri = np.sort(rng.choice(pool, 30000, replace=False))
SIG["(ref) RANDOM"] = (ri, rng.choice([-1, 1], len(ri)))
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
        rows.append({"signal": name, "period": per, "per_week": m.sum() / (208 if per == "2019-22" else 158),
                     **{kk: s[kk] for kk in ("n", "+1_before_-1", "+2_before_-2", "drift_240m", "drift_1440m",
                                             "MAE_before_+1_median")}})
res = pd.DataFrame(rows).pivot_table(index="signal", columns="period", sort=False,
                                     values=["n", "per_week", "+1_before_-1", "+2_before_-2", "drift_240m",
                                             "drift_1440m", "MAE_before_+1_median"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res["min_+1"] = res[["+1_before_-1 2019-22", "+1_before_-1 2023-26"]].min(axis=1)
res = res.sort_values("min_+1", ascending=False)
md = ["# Batch 3 — direction screen (gold)\n", "Random ≈ 0.50, v1.2 ≈ 0.55, NR7 ≈ 0.61–0.63. Sorted by the worse period.\n",
      res.round(3).to_markdown()]
(config.REPORTS / "screen_batch3.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
