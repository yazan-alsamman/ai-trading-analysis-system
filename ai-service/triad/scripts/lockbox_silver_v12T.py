"""ONE-SHOT silver lockbox test: gold v1.2 model transferred to silver (no cost filter).

Pre-registered before seeing any silver lockbox result (2026-11-23):
- Period: silver entries from 2026-01-10 00:00 UTC to the end of the silver data pull.
- Model: the final gold v1.2 LightGBM, trained on all gold dev trades (entries before 2026-01-10).
  This is the same model the gold lockbox used. No silver data is used for training.
- Thresholds: the gold walk-forward OOS score percentiles 2019–2025 (95th → trade, 98th → 2× size),
  identical to the gold lockbox.
- Silver setup: same level breaks with a $0.50 round step, stop 1.5×H1 ATR, no TP, exit 5 min before USD high
  news or 16:55 NY, up to 3 positions. Costs: tsr.costs.SILVER_FXPRO. NO cost filter.
- PASS = R per unit risk > 0 AND max drawdown no worse than −32R.
"""
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.pipeline import PARAMS, apply_v12, build_trades

MARK = config.LOCKBOX_DIR / "USED_silver_v12T.json"
if MARK.exists():
    raise SystemExit(f"Silver lockbox already used: {MARK.read_text()}")
CUT = pd.Timestamp(config.LOCKBOX_START)

cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
cal = cal.drop_duplicates("value_id").sort_values("ts")

# final gold model (dev only)
gi = INSTRUMENTS["XAUUSD"]
gold = load_bars("XAUUSD")
tg, Xg = build_trades(gold, cal_mod.load(), gi["cost"], gi["round_step"], k=1.5)
model = LGBMClassifier(**PARAMS).fit(Xg, (tg.r > 0).astype(int))
wf = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
ref = wf.loc[wf.entry_time < pd.Timestamp("2026-01-01", tz="UTC"), "p_raw"].to_numpy()

# silver, dev + lockbox bars for causal history; only lockbox entries are evaluated
si = INSTRUMENTS["XAGUSD"]
silver = load_bars("XAGUSD", allow_lockbox=True)
ts, Xs = build_trades(silver, cal, si["cost"], si["round_step"], k=1.5)
lock = (ts.entry_time >= CUT).to_numpy()
ts, Xs = ts[lock].reset_index(drop=True), Xs[lock].reset_index(drop=True)
ts["period"] = "SILVER LOCKBOX 2026"
p = model.predict_proba(Xs)[:, 1]
d = apply_v12(ts, p, ref, silver, si["cost"])

eq = d.pnl.cumsum().to_numpy()
dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min())
rpr = float(d.pnl.sum() / d.w.sum())
cost = si["cost"]
est = (cost.effective_spread(silver.spread.to_numpy()[ts.sig_i.to_numpy()]) + cost.slip_market + cost.slip_stop
       + 2 * cost.commission_per_unit_side) / ts.sl_dist
n_days = ts.entry_time.dt.date.nunique()
summary = {
    "verdict": "PASS" if (rpr > 0 and dd >= -32) else "FAIL",
    "period": f"{ts.entry_time.min():%Y-%m-%d} → {ts.entry_time.max():%Y-%m-%d}",
    "trades": int(len(d)), "per_day": len(d) / n_days, "R_per_risk": rpr, "total_R": float(d.pnl.sum()),
    "max_dd_R": dd, "flat_avg_r": float(d.r.mean()), "t_flat": float(d.r.mean() / d.r.std(ddof=1) * np.sqrt(len(d))),
    "win_rate": float((d.r > 0).mean()), "share_2x": float((d.w == 2).mean()),
    "worst_day_R": float(d.groupby(d.entry_time.dt.date).pnl.sum().min()),
    "avg_expected_cost_R_all_breaks": float(est.mean()),
    "all_breaks_no_model_avg_r": float(ts.r.mean()),
}
monthly = d.groupby(d.entry_time.dt.strftime("%Y-%m")).agg(trades=("r", "size"), R=("pnl", "sum"),
                                                          win_rate=("r", lambda r: (r > 0).mean()))
by_size = d.groupby("w").agg(trades=("r", "size"), avg_r=("r", "mean"), win_rate=("r", lambda r: (r > 0).mean()))
MARK.write_text(json.dumps({"used_at": datetime.now(timezone.utc).isoformat(),
                            "spec": "gold v1.2 model on silver, no cost filter", "verdict": summary["verdict"]}, indent=1))
md = ["# Silver lockbox result: gold v1.2 model transferred (one-shot)\n",
      "Pre-registered: PASS = R per unit risk > 0 and max drawdown no worse than −32R. No cost filter.\n",
      "## Summary\n", pd.Series(summary).to_frame("value").to_markdown(),
      "\n## By month\n", monthly.round(3).to_markdown(),
      "\n## By size band (2 = top 2%)\n", by_size.round(3).to_markdown()]
(config.REPORTS / "lockbox_silver_v12T.md").write_text("\n".join(md), encoding="utf-8")
d.to_csv(config.REPORTS / "lockbox_silver_v12T_trades.csv", index=False)
print("\n".join(md))
