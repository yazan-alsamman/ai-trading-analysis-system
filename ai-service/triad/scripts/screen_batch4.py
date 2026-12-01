"""Batch 4 — INTRADAY / scalping ideas on gold, direction screen (no trade rules). Closed bars only.

A OPENING DRIVE       first 15 min after LDN 03:00 / COMEX 08:20 / NY 08:30 moved ≥ 0.5 H1 ATR → continue
B FIRST-HOUR MOMENTUM first 60 min of LDN / NY moved ≥ 0.5 H1 ATR → continue
C VWAP PULLBACK       session VWAP rising (falling) over 60 min, price above (below) it for 60 min, an M5 bar touches
                      VWAP and closes back on the trend side → continue (one per 2h)
D VOLUME BREAKOUT     M5 close beyond the previous 12 M5 bars' high/low with tick volume ≥ 2× median → continue
E 30-MIN MOMENTUM     last 30 min moved ≥ 1.0 H1 ATR → continue (one per hour)
F LONDON FIX          move 14:00→15:00 London ≥ 0.5 H1 ATR → reverse after the 15:00 fix
G CLOSE DRIFT         at 15:00 NY the day has moved ≥ 0.75 daily ATR → continue into the close
H MICRO ROUNDS        first M1 close through a $5 (or $10) level per level per hour → continue
Targets: 0.5 ATR (scalp) and 1 ATR (intraday). Random ≈ 0.50.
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
tv = bars.tick_volume.to_numpy().astype(float)
ny = idx.tz_convert("America/New_York")
nym = ny.hour * 60 + ny.minute
ld = idx.tz_convert("Europe/London")
ldm = ld.hour * 60 + ld.minute
SIG = {}


def window_move(clock: np.ndarray, start: int, length: int, x: float, name: str, reverse: bool = False):
    """Move from the open of the bar at `start` to the close of the bar at start+length−1 (same trading day)."""
    s_pos = np.flatnonzero(clock == start)
    e_pos = s_pos + length - 1
    ok = (e_pos < len(c)) & (day[np.minimum(e_pos, len(c) - 1)] == day[s_pos])
    ok &= (clock[np.minimum(e_pos, len(c) - 1)] == start + length - 1)
    s_pos, e_pos = s_pos[ok], e_pos[ok]
    mv = (c[e_pos] - o[s_pos]) / atr[e_pos]
    m = np.isfinite(mv) & (np.abs(mv) >= x)
    side = np.sign(mv[m]).astype(int) * (-1 if reverse else 1)
    SIG[name] = (e_pos[m], side)


for nm, clock, st in (("LDN 03:00", nym, 180), ("COMEX 08:20", nym, 500), ("NY 08:30", nym, 510)):
    window_move(clock, st, 15, 0.5, f"A OPENING DRIVE 15m {nm}")
for nm, st in (("LDN", 180), ("NY", 510)):
    window_move(nym, st, 60, 0.5, f"B FIRST-HOUR MOMENTUM {nm}")
window_move(ldm, 14 * 60, 60, 0.5, "F LONDON FIX → reverse after 15:00", reverse=True)

# C: VWAP pullback in trend (session VWAP from the 18:00 NY reopen)
tp = (h + l + c) / 3
vw = pd.Series(tp * tv).groupby(day).cumsum().to_numpy() / pd.Series(tv).groupby(day).cumsum().to_numpy()
m5 = bars.resample("5min", label="left", closed="left").agg({"high": "max", "low": "min", "close": "last",
                                                             "tick_volume": "sum"}).dropna()
li = idx.searchsorted(m5.index + pd.Timedelta(minutes=5)) - 1
ok = (li > 60) & (li < len(c) - 2)
m5, li = m5[ok], li[ok]
vw_now, vw_60 = vw[li], vw[li - 60]
above60 = pd.Series(c > vw).rolling(60).min().to_numpy()[li] == 1
below60 = pd.Series(c < vw).rolling(60).min().to_numpy()[li - 5] == 1
above60b = pd.Series(c > vw).rolling(60).min().to_numpy()[li - 5] == 1
same = day[li] == day[li - 60]
lng = same & (vw_now > vw_60) & above60b & (m5.low.to_numpy() <= vw_now) & (m5.close.to_numpy() > vw_now)
sht = same & (vw_now < vw_60) & below60 & (m5.high.to_numpy() >= vw_now) & (m5.close.to_numpy() < vw_now)
ev = pd.concat([pd.DataFrame({"i": li[lng], "s": 1}), pd.DataFrame({"i": li[sht], "s": -1})]).sort_values("i")
ev = ev[~pd.Series(idx[ev.i.to_numpy()].floor("2h")).duplicated().to_numpy()]
SIG["C VWAP PULLBACK in trend"] = (ev.i.to_numpy(), ev.s.to_numpy())

# D: volume-confirmed M5 breakout of the prior hour
hi12 = m5.high.shift(1).rolling(12).max().to_numpy()
lo12 = m5.low.shift(1).rolling(12).min().to_numpy()
vrel = (m5.tick_volume / m5.tick_volume.rolling(288, min_periods=100).median().shift(1)).to_numpy()
cc = m5.close.to_numpy()
up = (cc > hi12) & (vrel >= 2)
dn = (cc < lo12) & (vrel >= 2)
SIG["D VOLUME BREAKOUT (M5, 1h range, vol ≥ 2×)"] = (np.r_[li[up], li[dn]], np.r_[np.ones(up.sum()), -np.ones(dn.sum())])
up1 = (cc > hi12) & (vrel < 1.2)
dn1 = (cc < lo12) & (vrel < 1.2)
SIG["D (contrast) low-volume breakout"] = (np.r_[li[up1], li[dn1]], np.r_[np.ones(up1.sum()), -np.ones(dn1.sum())])

# E: 30-minute momentum
mv30 = (c - np.r_[np.full(30, np.nan), c[:-30]]) / atr
e_idx = np.flatnonzero(np.isfinite(mv30) & (np.abs(mv30) >= 1.0))
e_idx = e_idx[~pd.Series(idx[e_idx].floor("1h")).duplicated().to_numpy()]
SIG["E 30-MIN MOMENTUM (≥1 ATR) → continue"] = (e_idx, np.sign(mv30[e_idx]).astype(int))

# G: close drift
d_open = arr["day_open"]
at = np.flatnonzero(nym == 15 * 60)
mvd = (c[at] - d_open[at]) / arr["atr_d1"][at]
m = np.isfinite(mvd) & (np.abs(mvd) >= 0.75)
SIG["G CLOSE DRIFT (day ≥ 0.75 D-ATR at 15:00 NY)"] = (at[m], np.sign(mvd[m]).astype(int))

# H: micro round numbers
cp = np.r_[c[0], c[:-1]]
for step in (5.0, 10.0):
    lvl_up = np.floor(c / step) * step                  # level just crossed upward lies in (cp, c]
    cross_up = (cp < lvl_up) & (c >= lvl_up) & (lvl_up > cp)
    lvl_dn = np.ceil(c / step) * step
    cross_dn = (cp > lvl_dn) & (c <= lvl_dn)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(cross_up), "s": 1, "L": lvl_up[cross_up]}),
                    pd.DataFrame({"i": np.flatnonzero(cross_dn), "s": -1, "L": lvl_dn[cross_dn]})])
    ev["hr"] = idx[ev.i.to_numpy()].floor("1h")
    ev = ev.sort_values("i").drop_duplicates(["hr", "L"])
    if len(ev) > 40000:
        ev = ev.sample(40000, random_state=1).sort_values("i")
    SIG[f"H MICRO ROUND ${step:g} break → continue"] = (ev.i.to_numpy(), ev.s.to_numpy())

v = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
v = v[v.p_raw >= v.loc[v.period == "OOS 2019-22", "p_raw"].quantile(0.95)]
SIG["(ref) v1.2 picks"] = (v.sig_i.to_numpy(), v.side.to_numpy())
rng = np.random.default_rng(1)
pool = np.flatnonzero((mins >= 30) & (mins < 22 * 60) & (idx >= START) & (idx < pd.Timestamp("2026-01-09", tz="UTC")))
ri = np.sort(rng.choice(pool, 30000, replace=False))
SIG["(ref) RANDOM"] = (ri, rng.choice([-1, 1], len(ri)))
drift = np.nanmean(scan(bars, ri + 1, np.ones(len(ri)), atr[ri])[0], axis=0)

rows = []
for name, (si, side) in SIG.items():
    si, side = np.asarray(si, dtype=int), np.asarray(side, dtype=int)
    k = (si >= 0) & (si < len(c) - 2) & (side != 0)
    si, side = si[k], side[k]
    k = (mins[si] >= 30) & (mins[si] < 22 * 60) & (idx[si] >= START) & np.isfinite(atr[si])
    si, side = si[k], side[k]
    for per, m in (("2019-22", idx[si] < SEL_END), ("2023-26", idx[si] >= SEL_END)):
        if m.sum() < 30:
            continue
        s = summarize(scan(bars, si[m] + 1, side[m], atr[si[m]], max_bars=1440), drift, side[m])
        rows.append({"signal": name, "period": per, "per_day": m.sum() / (1040 if per == "2019-22" else 790),
                     **{kk: s[kk] for kk in ("n", "+0.5_before_-0.5", "+1_before_-1", "drift_30m", "drift_60m",
                                             "drift_240m", "median_min_to_+0.5", "MAE_before_+0.5_median")}})
res = pd.DataFrame(rows).pivot_table(index="signal", columns="period", sort=False,
                                     values=["n", "per_day", "+0.5_before_-0.5", "+1_before_-1", "drift_30m", "drift_60m",
                                             "drift_240m", "median_min_to_+0.5", "MAE_before_+0.5_median"])
res.columns = [f"{a} {b}" for a, b in res.columns]
res["min_scalp"] = res[["+0.5_before_-0.5 2019-22", "+0.5_before_-0.5 2023-26"]].min(axis=1)
res["min_intraday"] = res[["+1_before_-1 2019-22", "+1_before_-1 2023-26"]].min(axis=1)
res = res.sort_values("min_scalp", ascending=False)
md = ["# Batch 4 — intraday / scalping screen (gold)\n",
      "Scalp = +0.5 ATR before −0.5 ATR; intraday = +1 before −1 (within 1 day). Random ≈ 0.50.\n",
      res.round(3).to_markdown()]
(config.REPORTS / "screen_batch4.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
