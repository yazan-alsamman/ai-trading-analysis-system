"""NQ step 2 — Nasdaq-specific features for the model. Chosen on OOS 2019–22.

Entries: all Nasdaq level breaks. Exits = step-1 winner (stop 1×H1 ATR, TP 3R, close 5 min before USD high
news / 16:55 NY). Labels follow these exits. Feature sets compared (walk-forward, top 2%, ≤3 positions):
  base            v1.2 context features
  + cash session  minutes from the 09:30 NY cash open, in-cash-session flag, overnight move vs the prior
                  16:00 close and today's opening gap (both side-adjusted, in daily ATRs)
  + cross-asset   DXY moves (against the trade) and Nasdaq-vs-S&P relative strength (15/60/240 min)
Reference: the step-1 plan (model labelled with the old exits, entries re-exited) = +0.244 / +0.257R.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import context_arrays, driver_arrays
from tsr.levels import build_levels
from tsr.mt5feed import load_driver
from tsr.pipeline import build_trades, walk_forward
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
nq = load_bars("NAS100")
ni = INSTRUMENTS["NAS100"]
cost = ni["cost"]
lv = build_levels(nq, round_step=ni["round_step"])
arr = context_arrays(nq, lv)
idx = nq.index
c, o = nq.close.to_numpy(), nq.open.to_numpy()
ny = idx.tz_convert("America/New_York")
nym = np.asarray(ny.hour * 60 + ny.minute)
day = lv["day"].to_numpy()

t, X = build_trades(nq, cal, cost, ni["round_step"], k=1.0, tp_r=3.0)
si, s = t.sig_i.to_numpy(), t.side.to_numpy().astype(float)
ad1 = arr["atr_d1"][si]
prior_close = pd.Series(np.where(nym == 959, c, np.nan)).ffill().shift(1).to_numpy()
# The trading day runs 18:00 → 17:00 NY, so "after today's cash open" must be measured in session minutes:
# 09:30 NY = 930 minutes after the 18:00 reopen. (Using the clock hour leaked the NEXT morning's open into
# evening signals — caught by an impossible first result, t ≈ 17.)
smin = lv["mins"].to_numpy()
open_930 = pd.Series(np.where(nym == 570, o, np.nan)).groupby(day).transform("max").to_numpy()
after_open = smin[si] >= 930
CASH = pd.DataFrame({
    "mins_from_cash_open": smin[si] - 930,
    "in_cash_session": (after_open & (smin[si] < 1320)).astype(int),
    "overnight_move": s * (c[si] - prior_close[si]) / ad1,
    "open_gap": np.where(after_open, s * (open_930[si] - prior_close[si]) / ad1, np.nan),
})
drv = driver_arrays(idx, nq.close, {"DXY": load_driver("DXY")["close"], "SPX": load_driver("#USSPX500")["close"]})
CROSS = pd.DataFrame({f"dxy_against_{n}": -s * drv[f"DXY_z{n}"][si] for n in (15, 60, 240)})
for n in (15, 60, 240):
    CROSS[f"nq_vs_spx_{n}"] = s * (drv[f"gold_z{n}"][si] - drv[f"SPX_z{n}"][si])   # 'gold' key = the main series (NQ)

SETS = {"base": X, "+ cash session": pd.concat([X, CASH], axis=1),
        "+ cash session + cross-asset": pd.concat([X, CASH, CROSS], axis=1)}
rows, yearly = [], {}
for name, F in SETS.items():
    p, _ = walk_forward(t, F)
    tt = t.assign(p_raw=p).dropna(subset=["p_raw"])
    tt = tt[tt.period != "train-only"]
    ref = np.sort(tt.loc[tt.period == "OOS 2019-22", "p_raw"].to_numpy())
    for top in (2, 5):
        pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
        d = run_portfolio(tt[pct <= top], nq, cost, 3, "any")
        if top == 2:
            yearly[name] = d.groupby(d.entry_time.dt.year).r.sum()
        for per, g in d.groupby("period"):
            eq = g.r.cumsum().to_numpy()
            mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
            yrs = 4.0 if per.startswith("OOS") else 3.02
            rows.append({"features": name, "top": f"{top}%", "period": per, "trades": len(g), "avg_r": g.r.mean(),
                         "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g)), "R_year": g.r.sum() / yrs, "max_dd": mdd,
                         "ret_over_dd": g.r.sum() / abs(mdd) if mdd < 0 else np.inf})
    print(name, "done", flush=True)
res = pd.DataFrame(rows).pivot_table(index=["features", "top"], columns="period", sort=False,
                                     values=["trades", "avg_r", "t", "R_year", "max_dd", "ret_over_dd"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# NQ step 2 — Nasdaq-specific features (labels and exits: stop 1 ATR, TP 3R, news exit)\n",
      "Reference (step 1): +0.244 / +0.257R per trade, return ÷ max DD 7.3 / 4.5.\n", res.round(3).to_markdown(),
      "\n## R per year (top 2%)\n", pd.DataFrame(yearly).round(1).to_markdown()]
(config.REPORTS / "nasdaq_features.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
