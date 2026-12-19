"""Direction screens (no trade rules) for two new gold ideas, with tsr/excursion.py.

Idea 4 — FAILED-BREAKOUT TRAP: a level break (the v1.2 event set) that closes back on the other side of the
level within N minutes → predict the OPPOSITE of the break (trapped breakout traders).
Idea 3 — VOLUME PROFILE (auction market theory), from tick volume per trading day:
  prior-day POC / VAH / VAL (value area = 70% of the day's tick volume around the POC).
  VP-80%  : after trading outside the prior value area, an M30 close back inside → predict a move to the other edge
  VP-ACC  : two consecutive M30 closes outside the prior value area → predict continuation away from value
  VP-POC  : first touch of the prior POC from above/below → predict a bounce (POC as support/resistance)
Benchmarks: random (same hours) and the v1.2 picks. Unit = H1 ATR. Dev 2019 → 2026-01-09.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.excursion import scan, summarize
from tsr.levels import build_levels, htf_atr
from tsr.setups import level_events

START = pd.Timestamp("2019-01-01", tz="UTC")
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
idx = bars.index
c = bars.close.to_numpy()
SIG = {}

# ---- idea 4: failed breakouts
ev = level_events(bars, lv)
br = ev[ev.kind.str.startswith("break")]
for N in (5, 15, 30):
    out_i, out_s = [], []
    for r in br.itertuples():
        s = 1 if r.kind == "break_up" else -1
        seg = c[r.i + 1: r.i + 1 + N]
        back = np.flatnonzero(s * (seg - r.level) < 0)
        if len(back):
            out_i.append(r.i + 1 + back[0])
            out_s.append(-s)
    SIG[f"FAILED BREAK within {N}m → reverse"] = (np.array(out_i), np.array(out_s))
    if N == 15:
        held_i = br.i.to_numpy()
        SIG["(for comparison) every level break → continue"] = (held_i, np.where(br.kind == "break_up", 1, -1))

# ---- idea 3: volume profile
tp = ((bars.high + bars.low + bars.close) / 3).to_numpy()
tv = bars.tick_volume.to_numpy().astype(float)
prof = {}
for d, g in pd.Series(np.arange(len(bars))).groupby(day):
    ii = g.to_numpy()
    lo, hi = tp[ii].min(), tp[ii].max()
    step = max((hi - lo) / 60, 1e-6)
    b = ((tp[ii] - lo) / step).astype(int).clip(0, 60)
    vol = np.bincount(b, weights=tv[ii], minlength=61)
    poc = int(vol.argmax())
    lo_k = hi_k = poc
    acc = vol[poc]
    total = vol.sum()
    while acc < 0.7 * total:
        left = vol[lo_k - 1] if lo_k > 0 else -1
        right = vol[hi_k + 1] if hi_k < 60 else -1
        if right >= left:
            hi_k += 1
            acc += vol[hi_k]
        else:
            lo_k -= 1
            acc += vol[lo_k]
    prof[d] = (lo + (poc + 0.5) * step, lo + (hi_k + 1) * step, lo + lo_k * step)
P = pd.DataFrame(prof, index=["poc", "vah", "val"]).T.sort_index().shift(1)   # prior day only
poc, vah, val = (P[k].reindex(day).to_numpy() for k in ("poc", "vah", "val"))

m30 = bars.resample("30min", label="left", closed="left").agg({"close": "last"}).dropna()
last_m1 = idx.searchsorted(m30.index + pd.Timedelta(minutes=30)) - 1
ok = (last_m1 > 0) & (last_m1 < len(bars) - 1)
m30, last_m1 = m30[ok], last_m1[ok]
cc = m30.close.to_numpy()
h_, l_, p_ = vah[last_m1], val[last_m1], poc[last_m1]
d30 = day[last_m1]
pos = np.select([cc > h_, cc < l_], [1, -1], 0)              # +1 above value, −1 below, 0 inside
prev_pos = np.r_[0, pos[:-1]]
same_day = np.r_[False, d30[1:] == d30[:-1]]
# VP-80%: previous M30 close outside, this one back inside (same day) → toward the other edge
m = same_day & (prev_pos != 0) & (pos == 0)
SIG["VP-80%: back inside prior value → rotate to other edge"] = (last_m1[m], -prev_pos[m])
# VP-ACC: two consecutive M30 closes outside on the same side (first such per day/side)
m = same_day & (pos != 0) & (prev_pos == pos)
acc_df = pd.DataFrame({"i": last_m1[m], "s": pos[m], "d": d30[m]}).drop_duplicates(["d", "s"])
SIG["VP-ACC: accepted outside prior value → continue"] = (acc_df.i.to_numpy(), acc_df.s.to_numpy())
# VP-POC: first M1 touch of the prior POC per day from either side → bounce
lo1, hi1 = bars.low.to_numpy(), bars.high.to_numpy()
cprev = np.r_[c[0], c[:-1]]
touch_dn = (cprev > poc) & (lo1 <= poc)      # coming from above → bounce up
touch_up = (cprev < poc) & (hi1 >= poc)      # coming from below → bounce down
t_df = pd.concat([pd.DataFrame({"i": np.flatnonzero(touch_dn), "s": 1}),
                  pd.DataFrame({"i": np.flatnonzero(touch_up), "s": -1})])
t_df["d"] = day[t_df.i.to_numpy()]
t_df = t_df.sort_values("i").drop_duplicates("d")
SIG["VP-POC: first touch of prior POC → bounce"] = (t_df.i.to_numpy(), t_df.s.to_numpy())

# ---- benchmarks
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
    k = (si >= 0) & (si < len(bars) - 2)
    si, side = si[k], side[k]
    k = (mins[si] >= 30) & (mins[si] < 22 * 60) & (idx[si] >= START) & np.isfinite(atr[si])
    si, side = si[k], side[k]
    for per, m in (("2019-22", idx[si] < SEL_END), ("2023-26", idx[si] >= SEL_END)):
        s = summarize(scan(bars, si[m] + 1, side[m], atr[si[m]]), drift, side[m])
        rows.append({"signal": name, "period": per, "per_day": m.sum() / (1040 if per == "2019-22" else 790),
                     **{kk: s[kk] for kk in ("n", "drift_60m", "drift_240m", "t_240m", "drift_1440m", "right_240m",
                                             "+1_before_-1", "+2_before_-2", "MAE_before_+1_median")}})
res = pd.DataFrame(rows).pivot_table(index="signal", columns="period", sort=False,
                                     values=["n", "per_day", "drift_240m", "t_240m", "drift_1440m", "right_240m",
                                             "+1_before_-1", "+2_before_-2", "MAE_before_+1_median"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# Direction screens: failed-breakout trap and volume profile (gold)\n",
      "Pass bar: '+1 before −1' clearly above 0.50 and positive drift in BOTH periods (v1.2 ≈ 0.55 / +0.18 ATR).\n",
      res.round(3).to_markdown()]
(config.REPORTS / "screen_gold_ideas.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
