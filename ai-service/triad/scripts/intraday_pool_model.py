"""The v1.2 method on the batch-4 intraday events: pool them, let a walk-forward model rank them.

Pool (each ≈ random on its own): opening drives (LDN / COMEX / NY), first-hour momentum (LDN / NY),
VWAP pullback, volume breakout, 30-min momentum, close drift, $10 round breaks. One event per bar.
Features: v1.2 context features + event family code. Two exit profiles:
  INTRADAY  stop 1.5×H1 ATR, no TP, close 5 min before USD high news / 16:55 NY (v1.2 exits)
  SCALP     stop 1×H1 ATR, TP 1R, time stop 120 min (+ news / 16:55)
Selection: top X% by OOS 2019–22 score percentiles; book up to 3 positions; correlation with v1.2.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.pipeline import trades_from_events, walk_forward
from tsr.portfolio import run_portfolio

src = open("scripts/screen_batch4.py", encoding="utf-8").read().split("v = pd.read_parquet")[0]
exec(compile(src, "screen_batch4", "exec"))                      # builds SIG, bars, lv, day, mins, idx, c

cal = cal_mod.load()
cost = INSTRUMENTS["XAUUSD"]["cost"]
KEEP = [k for k in SIG if not k.startswith(("D (contrast)", "H MICRO ROUND $5"))]
FAM = {k: n for n, k in enumerate(KEEP)}
parts = []
for k in KEEP:
    si, side = SIG[k]
    parts.append(pd.DataFrame({"i": np.asarray(si, dtype=int), "side": np.asarray(side, dtype=int), "fam": FAM[k]}))
E = pd.concat(parts).query("side != 0")
E = E[(E.i > 0) & (E.i < len(c) - 2)].sort_values(["i", "fam"]).drop_duplicates("i")
ev = pd.DataFrame({"i": E.i.to_numpy(), "kind": np.where(E.side > 0, "break_up", "break_down"),
                   "level": c[E.i.to_numpy()], "group": "POOL", "level_col": "POOL", "fam": E.fam.to_numpy()})
print("pooled events:", len(ev), {k: int((E.fam == v).sum()) for k, v in FAM.items()}, flush=True)

v12 = pd.read_pickle(config.REPORTS / "gold_orb_news.pkl")["v12"]
v12_daily = v12.groupby(v12.entry_time.dt.date).pnl.sum()
rows, corr, fam_mix = [], {}, {}
for prof, kw in {"INTRADAY": dict(k=1.5), "SCALP": dict(k=1.0, tp_r=1.0, time_stop=120)}.items():
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, **kw)
    X["fam"] = t.fam.to_numpy()
    p, _ = walk_forward(t, X)
    oos = (t.period == "OOS 2019-22").to_numpy()
    ref = np.sort(p[oos & np.isfinite(p)])
    for top in (100, 10, 5, 2):
        tt = t.assign(p_raw=p if top < 100 else 0.0)
        if top < 100:
            tt = tt.dropna(subset=["p_raw"])
            pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
            tt = tt[pct <= top]
        d = run_portfolio(tt, bars, cost, 3, "any")
        if top == 5:
            both = pd.concat([d.groupby(d.entry_time.dt.date).r.sum().rename("pool"), v12_daily.rename("v12")], axis=1).fillna(0)
            corr[prof] = both.corr().iloc[0, 1]
            sel = tt[tt.period != "train-only"]
            fam_mix[prof] = sel.fam.map({v: k for k, v in FAM.items()}).value_counts(normalize=True).round(3)
        for per, g in d[d.period != "train-only"].groupby("period"):
            eq = g.r.cumsum().to_numpy()
            mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
            yrs = 4.0 if per.startswith("OOS") else 3.02
            rows.append({"exits": prof, "top": f"{top}%", "period": per, "trades": len(g), "per_day": len(g) / (yrs * 260),
                         "win": (g.r > 0).mean(), "avg_r": g.r.mean(), "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)),
                         "R_year": g.r.sum() / yrs, "max_dd": mdd})
    print(prof, "done", flush=True)
res = pd.DataFrame(rows).pivot_table(index=["exits", "top"], columns="period", sort=False,
                                     values=["trades", "per_day", "win", "avg_r", "t", "R_year", "max_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# The v1.2 method on pooled intraday events (gold)\n", f"Pooled events: {len(ev):,}.\n", res.round(3).to_markdown(),
      "\n## Daily-PnL correlation with v1.2 (top 5%)\n", pd.Series(corr).round(3).to_frame("corr").to_markdown(),
      "\n## Which event families the model picks (top 5%)\n", pd.DataFrame(fam_mix).to_markdown()]
(config.REPORTS / "intraday_pool_model.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
