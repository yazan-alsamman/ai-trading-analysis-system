"""Do the trial layers overlap with v1.2? (gold, walk-forward OOS 2019–22 and VALID 2023–26)

Layers:
  v1.2      model top 5% (top 2% at 2×), stop 1.5×H1 ATR, no TP, news / 16:55 exits, ≤3 positions
  REV5      the model's bottom 5% breaks REVERSED, same exits, ≤3 positions, 1R
  COMPRESS  NR7 / narrow week / ATR5÷ATR20 ≤ 0.75 breakouts, SL 1×H1 ATR, TP 1.5R, ≤48h (swap), ≤3 positions, 1R
Checks: daily PnL correlation with v1.2; how often a trial trade starts while v1.2 holds a position in the SAME
direction; combined books (trial layers at 0.5R) vs v1.2 alone: R per year, max drawdown, return ÷ DD, worst day.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels, htf_atr
from tsr.pipeline import build_trades, walk_forward
from tsr.portfolio import run_portfolio

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal, cost, gi["round_step"], k=1.5)
p, _ = walk_forward(t, X)
t["p_raw"] = p
t = t.dropna(subset=["p_raw"])
t = t[t.period != "train-only"].reset_index(drop=True)
ref = np.sort(t.loc[t.period == "OOS 2019-22", "p_raw"].to_numpy())
t["pct"] = 100 * (1 - np.searchsorted(ref, t.p_raw.to_numpy(), side="right") / len(ref))

# v1.2 book
c12 = t[t.pct <= 5].assign(w=np.where(t.loc[t.pct <= 5, "pct"] <= 2, 2.0, 1.0))
v12 = run_portfolio(c12, bars, cost, 3, "any").merge(c12[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]),
                                                     on=["entry_idx", "side"])
v12["pnl"] = v12.w * v12.r

# REV5 book
bot = t[t.pct >= 95]
o = bot[["ts", "side", "entry_type", "sl_dist", "tp_r", "time_stop_bars", "force_exit_ts", "period"]].copy()
o["side"] = -o["side"]
rv = simulate(bars, o, cost)
rv = rv[rv.filled]
rev = run_portfolio(rv.assign(p_raw=0.0), bars, cost, 3, "any")
rev["pnl"] = rev.r

# COMPRESS book
lv = build_levels(bars, round_step=gi["round_step"])
atr = htf_atr(bars, "1h", 24).to_numpy()
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
idx, c = bars.index, bars.close.to_numpy()
hours = (mins >= 30) & (mins < 22 * 60)
g = bars.groupby(day)
D = pd.DataFrame({"h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
D["rng"] = D.h - D.l
pc = D.c.shift()
tr = np.maximum(D.rng, np.maximum((D.h - pc).abs(), (D.l - pc).abs()))
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["volc"] = tr.rolling(5).mean() / tr.rolling(20).mean() <= 0.75
P = D.shift(1)
gw = bars.groupby(week)
W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
W["nr4"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
PW = W.shift(1)
ph, pl = P.h.reindex(day).to_numpy(), P.l.reindex(day).to_numpy()


def brk(hi, lo, active, grp):
    up, dn = active & (c > hi), active & (c < lo)
    ev = pd.concat([pd.DataFrame({"i": np.flatnonzero(up), "s": 1}), pd.DataFrame({"i": np.flatnonzero(dn), "s": -1})])
    ev["g"] = grp[ev.i.to_numpy()]
    return ev.sort_values("i").drop_duplicates("g")[["i", "s"]]


ev = pd.concat([brk(ph, pl, hours & (P.nr7.reindex(day).to_numpy() == True), day),  # noqa: E712
                brk(PW.h.reindex(week).to_numpy(), PW.l.reindex(week).to_numpy(),
                    hours & (PW.nr4.reindex(week).to_numpy() == True), week),  # noqa: E712
                brk(ph, pl, hours & (P.volc.reindex(day).to_numpy() == True), day)]).sort_values("i")  # noqa: E712
ev["d"] = day[ev.i.to_numpy()]
ev = ev.drop_duplicates("d")
si, side = ev.i.to_numpy(), ev.s.to_numpy()
k = (si < len(c) - 2) & np.isfinite(atr[si])
o = pd.DataFrame({"ts": idx[si[k]], "side": side[k], "entry_type": "market", "sl_dist": atr[si[k]], "tp_r": 1.5,
                  "force_exit_ts": idx[si[k]] + pd.Timedelta(hours=48)})
ct = simulate(bars, o, cost)
ct = apply_swap(ct[ct.filled], -6.3, 1.6)
ct = ct[ct.entry_time >= pd.Timestamp("2019-01-01", tz="UTC")].copy()
ct["period"] = np.where(ct.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
comp = run_portfolio(ct.assign(p_raw=0.0), bars, cost, 3, "any")
comp["pnl"] = comp.r

books = {"v1.2": v12, "REV5": rev, "COMPRESS": comp}


def daily(d):
    return d.groupby(d.entry_time.dt.date).pnl.sum()


def same_dir_overlap(layer: pd.DataFrame) -> float:
    """Share of the layer's trades that start while v1.2 holds a position in the same direction."""
    hits = 0
    for r in layer.itertuples():
        live = v12[(v12.entry_idx <= r.entry_idx) & (v12.exit_idx >= r.entry_idx) & (v12.side == r.side)]
        hits += len(live) > 0
    return hits / max(len(layer), 1)


over = []
for name in ("REV5", "COMPRESS"):
    for per in ("OOS 2019-22", "VALID 2023-26"):
        a, b = books["v1.2"], books[name]
        a, b = a[a.period == per], b[b.period == per]
        both = pd.concat([daily(a).rename("v12"), daily(b).rename("x")], axis=1).fillna(0)
        over.append({"layer": name, "period": per, "trades": len(b), "daily_corr_with_v12": both.corr().iloc[0, 1],
                     "same_day_as_v12_share": both[(both.x != 0)].v12.ne(0).mean(),
                     "starts_while_v12_same_dir_open": same_dir_overlap(b)})
over = pd.DataFrame(over).pivot_table(index="layer", columns="period",
                                      values=["trades", "daily_corr_with_v12", "same_day_as_v12_share",
                                              "starts_while_v12_same_dir_open"])
over.columns = [f"{a} {b}" for a, b in over.columns]

combos = {"v1.2 alone": {"v1.2": 1.0}, "v1.2 + REV5 ×0.5": {"v1.2": 1.0, "REV5": 0.5},
          "v1.2 + COMPRESS ×0.5": {"v1.2": 1.0, "COMPRESS": 0.5},
          "v1.2 + REV5 ×0.5 + COMPRESS ×0.5": {"v1.2": 1.0, "REV5": 0.5, "COMPRESS": 0.5}}
rows = []
for cname, wts in combos.items():
    for per in ("OOS 2019-22", "VALID 2023-26"):
        s = sum((daily(books[n][books[n].period == per]) * w for n, w in wts.items()), pd.Series(dtype=float)).fillna(0)
        s = pd.concat([daily(books[n][books[n].period == per]) * w for n, w in wts.items()], axis=1).fillna(0).sum(axis=1).sort_index()
        eq = s.cumsum().to_numpy()
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        yrs = 4.0 if per.startswith("OOS") else 3.02
        rows.append({"combo": cname, "period": per, "R_year": s.sum() / yrs, "max_dd": mdd, "ret_over_dd": s.sum() / abs(mdd),
                     "worst_day": s.min(), "daily_sharpe": s.mean() / s.std() * np.sqrt(252)})
comb = pd.DataFrame(rows).pivot_table(index="combo", columns="period", values=["R_year", "max_dd", "ret_over_dd",
                                                                               "worst_day", "daily_sharpe"], sort=False)
comb.columns = [f"{a} {b}" for a, b in comb.columns]
md = ["# Trial layers vs v1.2 — overlap and combined effect (gold)\n", "## Overlap with v1.2\n", over.round(3).to_markdown(),
      "\n## Combined books (trial layers at 0.5R)\n", comb.round(3).to_markdown()]
(config.REPORTS / "layer_overlap.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
