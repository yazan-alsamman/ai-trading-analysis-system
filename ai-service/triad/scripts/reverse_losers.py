"""User question: can we learn WHY gold breaks lose and trade the opposite of the predicted losers?

The v1.2 walk-forward model already scores every break by P(win). Its lowest scores are the predicted losers.
1) Net and gross R of the bottom 2 / 5 / 10 / 20% of breaks (as traded in their own direction).
2) The same entries REVERSED (opposite side, same stop 1.5×H1 ATR, no TP, news / 16:55 exits, same costs), as a book.
3) Why the model expects a loss: mean feature contributions (SHAP-style, LightGBM pred_contrib) for the bottom
   5% vs the top 5%, and how the raw feature values differ.
OOS 2019–22 and VALID 2023–26.
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.pipeline import build_trades
from tsr.portfolio import run_portfolio

cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal, cost, gi["round_step"], k=1.5)
year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
y = (t.r > 0).astype(int).to_numpy()
from lightgbm import LGBMClassifier  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402
p = np.full(len(t), np.nan)
contrib = np.full((len(t), X.shape[1] + 1), np.nan)
for Y in range(2019, 2026):
    tr, te = year < Y, year == Y
    m = LGBMClassifier(**PARAMS).fit(X[tr], y[tr])
    p[te] = m.predict_proba(X[te])[:, 1]
    contrib[te] = m.booster_.predict(X[te], pred_contrib=True)
t["p_raw"] = p
keep = np.isfinite(p) & (t.period != "train-only").to_numpy()
t, X, contrib = t[keep].reset_index(drop=True), X[keep].reset_index(drop=True), contrib[keep]
ref = np.sort(t.loc[t.period == "OOS 2019-22", "p_raw"].to_numpy())
t["pct_from_top"] = 100 * (1 - np.searchsorted(ref, t.p_raw.to_numpy(), side="right") / len(ref))
spr = cost.effective_spread(bars.spread.to_numpy()[t.entry_idx.to_numpy()])
t["cost_r"] = (spr + cost.slip_market + cost.slip_stop + 2 * cost.commission_per_unit_side) / t.risk

rows = []
for label, mask in [("ALL breaks", np.ones(len(t), bool))] + \
        [(f"bottom {b}% (predicted losers)", (t.pct_from_top >= 100 - b).to_numpy()) for b in (20, 10, 5, 2)] + \
        [("top 5% (v1.2 picks)", (t.pct_from_top <= 5).to_numpy())]:
    sub = t[mask]
    rev_o = sub[["ts", "side", "entry_type", "sl_dist", "tp_r", "time_stop_bars", "force_exit_ts", "period"]].copy()
    rev_o["side"] = -rev_o["side"]
    rev = simulate(bars, rev_o, cost)
    rev = rev[rev.filled]
    book = run_portfolio(rev.assign(p_raw=0.0), bars, cost, 3, "any") if "bottom" in label else None
    for per in ("OOS 2019-22", "VALID 2023-26"):
        g = sub[sub.period == per]
        rv = rev[rev.period == per]
        row = {"group": label, "period": per, "n": len(g), "win_rate": (g.r > 0).mean(), "own_net_r": g.r.mean(),
               "own_gross_r": (g.r + g.cost_r).mean(), "REVERSED_net_r": rv.r.mean(),
               "REVERSED_t": rv.r.mean() / rv.r.std(ddof=1) * np.sqrt(len(rv))}
        if book is not None:
            bk = book[book.period == per]
            row["REVERSED_book_R_year"] = bk.r.sum() / (4.0 if per.startswith("OOS") else 3.02)
        rows.append(row)
res = pd.DataFrame(rows).pivot_table(index="group", columns="period", sort=False,
                                     values=["n", "win_rate", "own_net_r", "own_gross_r", "REVERSED_net_r", "REVERSED_t",
                                             "REVERSED_book_R_year"])
res.columns = [f"{a} {b}" for a, b in res.columns]

cols = list(X.columns)
bot = (t.pct_from_top >= 95).to_numpy()
top = (t.pct_from_top <= 5).to_numpy()
why = pd.DataFrame({"push_toward_LOSS (bottom 5%)": contrib[bot, :-1].mean(axis=0),
                    "push_toward_WIN (top 5%)": contrib[top, :-1].mean(axis=0),
                    "feature mean, bottom 5%": X[bot].mean().to_numpy(),
                    "feature mean, top 5%": X[top].mean().to_numpy(),
                    "feature mean, all": X.mean().to_numpy()}, index=cols)
why = why.reindex(why["push_toward_LOSS (bottom 5%)"].sort_values().index).head(10)
md = ["# Trading the opposite of predicted losers (gold level breaks)\n",
      "own_* = the break traded in its own direction; REVERSED = same entry time, opposite side, same exits and costs.\n",
      res.round(3).to_markdown(),
      "\n## Why the model expects a loss (mean contribution to the log-odds; negative = toward a loss)\n",
      why.round(3).to_markdown()]
(config.REPORTS / "reverse_losers.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
