"""VP-ACC as a trade: two consecutive M30 closes outside the prior day's value area → trade away from value.

Value area (70% of tick volume around the POC) of the PRIOR trading day only. First signal per day per side.
Market entry at the next bar. Exits like v1.2: stop k×H1 ATR, no TP (or 2R), 5 min before USD high news, 16:55 NY.
Then the v1.2-style walk-forward model + book (up to 3 positions). Both periods shown; daily correlation with v1.2.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.pipeline import trades_from_events, walk_forward
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
day = lv["day"].to_numpy()
idx = bars.index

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
    acc, total = vol[poc], vol.sum()
    while acc < 0.7 * total:
        left = vol[lo_k - 1] if lo_k > 0 else -1
        right = vol[hi_k + 1] if hi_k < 60 else -1
        if right >= left:
            hi_k += 1
            acc += vol[hi_k]
        else:
            lo_k -= 1
            acc += vol[lo_k]
    prof[d] = (lo + (poc + 0.5) * step, lo + (hi_k + 1) * step, lo + lo_k * step, (hi - lo))
P = pd.DataFrame(prof, index=["poc", "vah", "val", "range"]).T.sort_index().shift(1)
poc, vah, val, prng = (P[k].reindex(day).to_numpy() for k in ("poc", "vah", "val", "range"))

m30 = bars.resample("30min", label="left", closed="left").agg({"close": "last"}).dropna()
last_m1 = idx.searchsorted(m30.index + pd.Timedelta(minutes=30)) - 1
ok = (last_m1 > 0) & (last_m1 < len(bars) - 1)
m30, last_m1 = m30[ok], last_m1[ok]
cc = m30.close.to_numpy()
pos = np.select([cc > vah[last_m1], cc < val[last_m1]], [1, -1], 0)
prev_pos = np.r_[0, pos[:-1]]
d30 = day[last_m1]
same_day = np.r_[False, d30[1:] == d30[:-1]]
m = same_day & (pos != 0) & (prev_pos == pos)
ev = pd.DataFrame({"i": last_m1[m], "s": pos[m], "d": d30[m]}).drop_duplicates(["d", "s"])
si = ev.i.to_numpy()
ev = pd.DataFrame({"i": si, "kind": np.where(ev.s > 0, "break_up", "break_down"),
                   "level": np.where(ev.s > 0, vah[si], val[si]), "group": "VPACC", "level_col": "VPACC",
                   "va_width_rel": ((vah - val) / prng)[si], "dist_poc": np.abs(bars.close.to_numpy()[si] - poc[si]),
                   "prior_range": prng[si]})
EXTRA = ["va_width_rel", "dist_poc", "prior_range"]

v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()
rows, corr = [], {}
for k, tp_r in [(1.5, np.nan), (1.5, 2.0), (2.0, np.nan)]:
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=k, tp_r=tp_r)
    atr_sig = t.sl_dist.to_numpy() / k
    X = pd.concat([X, t[EXTRA].reset_index(drop=True)], axis=1)
    X["dist_poc"] = X["dist_poc"] / atr_sig
    X["prior_range"] = X["prior_range"] / atr_sig
    p, _ = walk_forward(t, X)
    oos = (t.period == "OOS 2019-22").to_numpy()
    ref = np.sort(p[oos & np.isfinite(p)])
    tag = f"k{k} {'no TP' if np.isnan(tp_r) else f'TP {tp_r:g}R'}"
    for top in (100, 50, 25, 10):
        tt = t.assign(p_raw=p if top < 100 else 0.0)
        if top < 100:
            tt = tt.dropna(subset=["p_raw"])
            pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
            tt = tt[pct <= top]
        d = run_portfolio(tt, bars, cost, 3, "any")
        if top == 25:
            both = pd.concat([d.groupby(d.entry_time.dt.date).r.sum().rename("vp"), v12_daily.rename("v12")], axis=1).fillna(0)
            corr[tag] = both.corr().iloc[0, 1]
        for per, g in d[d.period != "train-only"].groupby("period"):
            eq = g.r.cumsum().to_numpy()
            mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
            yrs = 4.0 if per.startswith("OOS") else 3.02
            rows.append({"exits": tag, "top": f"{top}%", "period": per, "trades": len(g), "per_day": len(g) / (yrs * 260),
                         "avg_r": g.r.mean(), "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)),
                         "R_year": g.r.sum() / yrs, "max_dd": mdd, "win_rate": (g.r > 0).mean()})
res = pd.DataFrame(rows).pivot_table(index=["exits", "top"], columns="period", sort=False,
                                     values=["trades", "per_day", "avg_r", "t", "R_year", "max_dd", "win_rate"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# VP-ACC: acceptance outside the prior day's value area → continuation (gold)\n",
      f"Events: {len(ev):,} (≈1.1/day). Book: up to 3 positions. 100% = all events, no model.\n",
      res.round(3).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (top 25%)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown()]
(config.REPORTS / "layer_vp_acc.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
