"""Phase 3d: how to trade overlapping signals live (one account, sequential decisions).

Input: v1 trades (all level breaks, stop 1.5×H1 ATR, no TP, exit 5 min before USD high news or
16:55 NY) with walk-forward model probabilities (reports/phase3c_oos_exit_base.parquet).

Rules compared (signals arriving on the same bar are taken highest-probability first):
- max_pos N: at most N open positions.
- direction: "any" (long and short may coexist), "same" (ignore signals against open positions),
  "flip" (an opposite signal closes all open positions at that bar's open, then is taken).
Chosen on OOS 2019–22 by total R / |max drawdown|; VALID 2023–26 shown alongside.
"""
import itertools

import numpy as np
import pandas as pd

from tsr import config
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars

bars = load_bars("XAUUSD")
o_ = bars["open"].to_numpy()
spr = COST.effective_spread(bars["spread"])
t_all = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
fit = t_all.period == "OOS 2019-22"
n_days = {"OOS 2019-22": 4 * 260, "VALID 2023-26": 3 * 260}  # approx trading days for per-day rates


def run(t: pd.DataFrame, max_pos: int, direction: str) -> pd.DataFrame:
    t = t.sort_values(["entry_idx", "p_raw"], ascending=[True, False])
    open_pos: list[dict] = []
    done = []
    comm = 2 * COST.commission_per_unit_side
    for row in t.itertuples():
        e = row.entry_idx
        still = []
        for p in open_pos:
            (done if p["exit_idx"] < e else still).append(p)
        open_pos = still
        if direction == "same" and any(p["side"] != row.side for p in open_pos):
            continue
        if direction == "flip" and any(p["side"] != row.side for p in open_pos):
            for p in open_pos:  # close opposite positions at this bar's open
                px = o_[e] - COST.slip_market if p["side"] > 0 else o_[e] + spr[e] + COST.slip_market
                p["r"] = (p["side"] * (px - p["entry_px"]) - comm) / p["risk"]
                p["exit_idx"] = e
                p["flipped"] = True
                done.append(p)
            open_pos = []
        if len(open_pos) >= max_pos:
            continue
        open_pos.append({"entry_idx": e, "exit_idx": row.exit_idx, "side": row.side, "entry_px": row.entry_px,
                         "risk": row.risk, "r": row.r, "period": row.period, "entry_time": row.entry_time,
                         "flipped": False})
    done += open_pos
    return pd.DataFrame(done).sort_values("entry_idx")


def stats(d: pd.DataFrame, per: str) -> dict:
    x = d[d.period == per]
    r = x.r.to_numpy()
    if len(r) == 0:
        return {}
    eq = np.cumsum(r)
    dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
    return {"trades": len(r), "per_day": len(r) / n_days[per], "avg_r": r.mean(),
            "t_stat": r.mean() / r.std(ddof=1) * np.sqrt(len(r)), "total_r": r.sum(), "max_dd_r": dd,
            "ret_over_dd": r.sum() / abs(dd) if dd < 0 else np.inf, "flipped": d.loc[d.period == per, "flipped"].mean()}


rows, keep = [], {}
for q, n, direction in itertools.product([0.8, 0.9, 0.95], [1, 2, 3], ["any", "same", "flip"]):
    thr = t_all.loc[fit, "p_raw"].quantile(q)
    d = run(t_all[t_all.p_raw >= thr], n, direction)
    keep[(q, n, direction)] = d
    for per in n_days:
        rows.append({"top": f"{round(100 * (1 - q))}%", "max_pos": n, "direction": direction, "period": per,
                     **stats(d, per)})
res = pd.DataFrame(rows)
wide = res.pivot_table(index=["top", "max_pos", "direction"], columns="period",
                       values=["avg_r", "per_day", "total_r", "max_dd_r", "ret_over_dd", "t_stat"])
wide.columns = [f"{a} {b}" for a, b in wide.columns]
wide = wide.sort_values("ret_over_dd OOS 2019-22", ascending=False)
best_key = wide.index[0]
qk = {"20%": 0.8, "10%": 0.9, "5%": 0.95}[best_key[0]]
bd = keep[(qk, best_key[1], best_key[2])]
yearly = bd.groupby(bd.entry_time.dt.year).r.agg(trades="size", avg_r="mean", total_r="sum")
md = ["# Phase 3d: trading overlapping signals (v1 entries and exits)\n",
      "Ranked by OOS 2019–22 total R ÷ |max drawdown| (equal risk per trade). per_day ≈ trades per trading day.\n",
      wide.round(3).to_markdown(),
      f"\n## Best by OOS 2019–22: top {best_key[0]}, max {best_key[1]} positions, direction={best_key[2]}\n",
      yearly.round(3).to_markdown()]
(config.REPORTS / "phase3d_portfolio.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
