"""Phase 3g: position size by model confidence.

1) Does R rise with the model score inside the candidates? (buckets by OOS 2019–22 percentiles)
2) Sizing schemes on top of the v1.1 rules (up to 3 open positions, news/16:55 exits).
   Weight w multiplies the risk of a trade (1.0 = the normal 1R). Compared with scale-free
   metrics: R per unit of risk, return ÷ max drawdown, and a per-trade Sharpe of w·r.
Choices are made on OOS 2019–22; VALID 2023–26 is read alongside.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.portfolio import run_portfolio

bars = load_bars("XAUUSD")
t_all = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
fit = t_all.period == "OOS 2019-22"
ref = np.sort(t_all.loc[fit, "p_raw"].to_numpy())
t_all["pct"] = 100 * (1 - np.searchsorted(ref, t_all.p_raw.to_numpy(), side="right") / len(ref))  # "top x%"

# ---- 1) buckets (independent trades, no portfolio rule)
edges = [0, 1, 2, 3.5, 5, 7.5, 10, 20, 100]
t_all["bucket"] = pd.cut(t_all.pct, edges, labels=[f"top {a}–{b}%" for a, b in zip(edges[:-1], edges[1:])],
                         include_lowest=True)
buckets = t_all.groupby(["bucket", "period"], observed=True).agg(
    trades=("r", "size"), win_rate=("r", lambda r: (r > 0).mean()), avg_r=("r", "mean")).unstack("period")


def weights(pct: pd.Series, scheme: str) -> pd.Series:
    if scheme == "flat top 5% (v1.1)":
        return pd.Series(np.where(pct <= 5, 1.0, 0.0), index=pct.index)
    if scheme == "top 2% ×1.5, 2–5% ×1":
        return pd.Series(np.select([pct <= 2, pct <= 5], [1.5, 1.0], 0.0), index=pct.index)
    if scheme == "top 2% ×2, 2–5% ×1":
        return pd.Series(np.select([pct <= 2, pct <= 5], [2.0, 1.0], 0.0), index=pct.index)
    if scheme == "top 1% ×2, 1–2.5% ×1.5, 2.5–5% ×0.75":
        return pd.Series(np.select([pct <= 1, pct <= 2.5, pct <= 5], [2.0, 1.5, 0.75], 0.0), index=pct.index)
    if scheme == "linear: 2 at top → 0.5 at 5%":
        return pd.Series(np.where(pct <= 5, 2.0 - 1.5 * pct / 5, 0.0), index=pct.index)
    if scheme == "top 5% ×1 + 5–10% ×0.5":
        return pd.Series(np.select([pct <= 5, pct <= 10], [1.0, 0.5], 0.0), index=pct.index)
    if scheme == "top 2% ×1.5, 2–5% ×1, 5–10% ×0.5":
        return pd.Series(np.select([pct <= 2, pct <= 5, pct <= 10], [1.5, 1.0, 0.5], 0.0), index=pct.index)
    raise ValueError(scheme)


SCHEMES = ["flat top 5% (v1.1)", "top 2% ×1.5, 2–5% ×1", "top 2% ×2, 2–5% ×1",
           "top 1% ×2, 1–2.5% ×1.5, 2.5–5% ×0.75", "linear: 2 at top → 0.5 at 5%",
           "top 5% ×1 + 5–10% ×0.5", "top 2% ×1.5, 2–5% ×1, 5–10% ×0.5"]
rows = []
for scheme in SCHEMES:
    w = weights(t_all.pct, scheme)
    cand = t_all[w > 0].assign(w=w[w > 0])
    d = run_portfolio(cand, bars, COST, max_pos=3, direction="any")
    d = d.merge(cand[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"], how="left")
    for per, g in d.groupby("period"):
        pnl = (g.w * g.r).to_numpy()
        eq = np.cumsum(pnl)
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        rows.append({"scheme": scheme, "period": per, "trades": len(g), "avg_w": g.w.mean(),
                     "R_per_risk": pnl.sum() / g.w.sum(), "total_R": pnl.sum(), "max_dd_R": dd,
                     "ret_over_dd": pnl.sum() / abs(dd), "sharpe_per_trade": pnl.mean() / pnl.std(ddof=1),
                     "worst_day_R": pd.Series(pnl).groupby(g.entry_time.dt.date.to_numpy()).sum().min()})
res = pd.DataFrame(rows).pivot_table(index="scheme", columns="period", sort=False,
                                     values=["R_per_risk", "ret_over_dd", "sharpe_per_trade", "total_R", "max_dd_R",
                                             "worst_day_R", "avg_w", "trades"])
res.columns = [f"{a} {b}" for a, b in res.columns]
md = ["# Phase 3g: position size by model confidence\n",
      "## 1) Avg R by model-score bucket (independent trades, v1.1 exits)\n", buckets.round(3).to_markdown(),
      "\n## 2) Sizing schemes (up to 3 open positions)\n",
      "w = risk multiplier per trade. R_per_risk = Σ(w·r)/Σw. ret_over_dd and sharpe_per_trade are scale-free.\n",
      res.round(3).to_markdown()]
(config.REPORTS / "phase3g_sizing.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
