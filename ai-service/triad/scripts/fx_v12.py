"""FX majors under the v1.2 pipeline: (1) gold model transferred as-is, (2) each pair's own model.

Walk-forward everywhere. Judged on OOS 2019–22 with VALID 2023–26 alongside. FX lockboxes untouched.
USDSEK is excluded (spread ≈ 100% of its H1 ATR).
"""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import build_from_driver, load_bars
from tsr.pipeline import apply_v12, build_trades, period_stats, score_with, walk_forward

PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF"]
DAYS = {"OOS 2019-22": 1040, "VALID 2023-26": 790}
cal = cal_mod.load()

gi = INSTRUMENTS["XAUUSD"]
gold = load_bars("XAUUSD")
tg, Xg = build_trades(gold, cal, gi["cost"], gi["round_step"], k=1.5)
pg, models_g = walk_forward(tg, Xg)
ref_gold = pg[(tg.period == "OOS 2019-22").to_numpy()]

rows, unf = [], []
for sym in PAIRS:
    print(build_from_driver(sym, sym), flush=True)
    bars = load_bars(sym)
    inst = INSTRUMENTS[sym]
    c = inst["cost"]
    ts, Xs = build_trades(bars, cal, c, inst["round_step"], k=1.5)
    ts["cost_r"] = (c.effective_spread(bars.spread.to_numpy()[ts.entry_idx.to_numpy()]) + c.slip_market
                    + c.slip_stop + 2 * c.commission_per_unit_side) / ts.risk
    for per, g in ts[ts.period != "train-only"].groupby("period"):
        unf.append({"pair": sym, "period": per, "breaks": len(g), "avg_r": g.r.mean(), "cost_r": g.cost_r.mean(),
                    "gross_edge_r": (g.r + g.cost_r).mean()})
    oos = (ts.period == "OOS 2019-22").to_numpy()
    p_tr = score_with(models_g, ts, Xs)
    p_own, _ = walk_forward(ts, Xs)
    for name, (p, ref) in {"gold model": (p_tr, ref_gold), "own model": (p_own, p_own[oos])}.items():
        d = apply_v12(ts, p, ref, bars, c)
        st = period_stats(d[d.period != "train-only"], DAYS)
        for per, r in st.iterrows():
            rows.append({"pair": sym, "model": name, "period": per, **r.to_dict()})
    print(sym, "done", flush=True)

res = pd.DataFrame(rows).pivot_table(index=["pair", "model"], columns="period", sort=False,
                                     values=["R_per_risk", "total_R", "max_dd_R", "per_day", "t_flat"])
res.columns = [f"{a} {b}" for a, b in res.columns]
unf = pd.DataFrame(unf).pivot_table(index="pair", columns="period", sort=False,
                                    values=["avg_r", "cost_r", "gross_edge_r", "breaks"])
unf.columns = [f"{a} {b}" for a, b in unf.columns]
md = ["# FX majors under the v1.2 pipeline\n",
      "Costs: MT5 history spread (Standard-like) + 0.1 pip, slippage 0.1 / 0.3 pip, no extra commission. "
      "Round levels at 00/50 pips. Stop 1.5×H1 ATR, no TP, exit before USD high news or 16:55 NY.\n",
      "## All breaks, no model\n", unf.round(3).to_markdown(),
      "\n## v1.2 rules (top 5%, top 2% at 2×, up to 3 positions)\n", res.round(3).to_markdown()]
(config.REPORTS / "fx_v12.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
