"""Gold: opening-range breakouts and post-news drift, with v1.2 exits (stop 1.5×H1 ATR, no TP,
close 5 min before the next USD high-impact release or at 16:55 NY).

Step 1: raw edge with no model. Step 2: walk-forward model per setup + top-X% selection.
Step 3: combine with v1.2 under one position rule. Choices on OOS 2019–22; VALID 2023–26 alongside.
The gold lockbox is already used, so the final check for anything adopted here is paper trading.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import build_levels
from tsr.pipeline import (PARAMS, apply_v12, build_trades, period_stats, trades_from_events, walk_forward)
from tsr.portfolio import run_portfolio
from tsr.setups_extra import news_events, orb_events

DAYS = {"OOS 2019-22": 1040, "VALID 2023-26": 790, "train-only": 780}
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])

# ---- 0) regression check: refactored pipeline must reproduce v1.2
tg, Xg = build_trades(bars, cal, cost, gi["round_step"], k=1.5)
pg, _ = walk_forward(tg, Xg)
v12 = apply_v12(tg, pg, pg[(tg.period == "OOS 2019-22").to_numpy()], bars, cost)
check = period_stats(v12[v12.period != "train-only"], DAYS)

# ---- 1) raw edge
SETUPS = {f"ORB {s} {w}m": orb_events(bars, s, w) for s in ("LDN", "NY") for w in (15, 30)}
SETUPS.update({f"NEWS +{w}m": news_events(bars, cal, w) for w in (5, 15)})
CODES = {name: n for n, name in enumerate(SETUPS)}
trades, feats, raw = {}, {}, []
for name, ev in SETUPS.items():
    t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=1.5)
    spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
    t["cost_r"] = (spr + cost.slip_market + cost.slip_stop + 2 * cost.commission_per_unit_side) / t.risk
    if name.startswith("NEWS"):
        X = X.assign(news_favours=(t.side * -t.usd_impact).to_numpy(), n_events=t.n_events.to_numpy(),
                     lead_id=t.lead_id.astype("category").cat.codes.to_numpy())
    trades[name], feats[name] = t, X
    subsets = {"all": t}
    if name.startswith("NEWS"):
        fav = t.side * -t.usd_impact
        subsets.update({"move agrees with data": t[fav > 0], "move against data": t[fav < 0]})
    for sub, g0 in subsets.items():
        for per, g in g0.groupby("period"):
            raw.append({"setup": name, "subset": sub, "period": per, "trades": len(g), "per_day": len(g) / DAYS[per],
                        "win_rate": (g.r > 0).mean(), "avg_r": g.r.mean(), "cost_r": g.cost_r.mean(),
                        "gross_edge_r": (g.r + g.cost_r).mean(),
                        "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g))})
raw = pd.DataFrame(raw)
raw_w = raw[raw.period != "train-only"].pivot_table(index=["setup", "subset"], columns="period", sort=False,
                                                    values=["trades", "avg_r", "gross_edge_r", "cost_r", "t"])
raw_w.columns = [f"{a} {b}" for a, b in raw_w.columns]

# ---- 2) walk-forward model per setup, select top X% by OOS 2019–22 percentiles
small = {**PARAMS, "min_child_samples": 100}
rows, picks = [], {}
for name, t in trades.items():
    X = feats[name]
    year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
    y = (t.r > 0).astype(int).to_numpy()
    p = np.full(len(t), np.nan)
    for Y in range(2019, 2026):
        tr, te = year < Y, year == Y
        if tr.sum() > 200 and te.any():
            p[te] = LGBMClassifier(**small).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
    t = t.assign(p_raw=p)
    oos = t.period == "OOS 2019-22"
    for top in (100, 50, 25):
        thr = t.loc[oos, "p_raw"].quantile(1 - top / 100) if top < 100 else -np.inf
        sel = t[(t.p_raw >= thr) & t.p_raw.notna()]
        if top == 25:
            picks[name] = sel
        for per, g in sel.groupby("period"):
            rows.append({"setup": name, "top": f"{top}%", "period": per, "trades": len(g), "per_day": len(g) / DAYS[per],
                         "avg_r": g.r.mean(), "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g))})
mod = pd.DataFrame(rows).pivot_table(index=["setup", "top"], columns="period", sort=False,
                                     values=["trades", "per_day", "avg_r", "t"])
mod.columns = [f"{a} {b}" for a, b in mod.columns]

md = ["# Gold: ORB and post-news setups (v1.2 exits)\n",
      "## 0) Regression check: v1.2 reproduced by the refactored pipeline (expect +0.213 / +0.196)\n",
      check.round(3).to_markdown(),
      "\n## 1) Raw edge, no model\n", raw_w.round(3).to_markdown(),
      "\n## 2) Walk-forward model per setup (top X% by OOS 2019–22 score percentiles)\n", mod.round(3).to_markdown()]
(config.REPORTS / "gold_orb_news.md").write_text("\n".join(md), encoding="utf-8")
pd.to_pickle({"trades": trades, "picks": picks, "v12": v12}, config.REPORTS / "gold_orb_news.pkl")
print("\n".join(md))
