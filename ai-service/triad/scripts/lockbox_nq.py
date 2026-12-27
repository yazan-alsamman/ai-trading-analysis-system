"""ONE-SHOT Nasdaq lockbox test of the frozen NQ v1.1 spec (docs/SYSTEM_SPEC_NQ.md). Do not re-run after changes.

Pre-registered: entries 2026-01-10 → end of the Nasdaq data. Model (v1.2 params, v1.2 features, label = net R > 0
under the v1.2 exits) trained on ALL Nasdaq dev events before 2026-01-10. Threshold = 98th percentile of the
walk-forward OOS scores 2019–2025. Selected entries are then traded with stop 1×H1 ATR, TP 3R, close 5 min before
USD high news / 16:55 NY; up to 3 positions, 1R each.
PASS = average R per trade > 0 AND max drawdown no worse than −20R.
"""
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import htf_atr
from tsr.pipeline import PARAMS, build_trades, walk_forward
from tsr.portfolio import run_portfolio

MARK = config.LOCKBOX_DIR / "USED_nq_v11.json"
if MARK.exists():
    raise SystemExit(f"Nasdaq lockbox already used: {MARK.read_text()}")
CUT = pd.Timestamp(config.LOCKBOX_START)
cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
cal = cal.drop_duplicates("value_id").sort_values("ts")
ni = INSTRUMENTS["NAS100"]
cost = ni["cost"]
nq = load_bars("NAS100", allow_lockbox=True)
atr = htf_atr(nq, "1h", 24).to_numpy()

t, X = build_trades(nq, cal, cost, ni["round_step"], k=1.5)          # v1.2 exits define the label
dev = (t.entry_time < CUT).to_numpy()
td, Xd = t[dev].reset_index(drop=True), X[dev].reset_index(drop=True)
p_wf, _ = walk_forward(td, Xd)
ref = p_wf[(td.entry_time < pd.Timestamp("2026-01-01", tz="UTC")).to_numpy() & np.isfinite(p_wf)]
thr = float(np.quantile(ref, 0.98))
model = LGBMClassifier(**PARAMS).fit(Xd, (td.r > 0).astype(int))

L = t[~dev].reset_index(drop=True)
L["p_raw"] = model.predict_proba(X[~dev].reset_index(drop=True))[:, 1]
sel = L[L.p_raw >= thr].reset_index(drop=True)
o = sel[["ts", "side", "entry_type", "sig_i", "p_raw", "force_exit_ts"]].copy()   # force_exit_ts already news-adjusted
o["sl_dist"] = 1.0 * atr[sel.sig_i.to_numpy()]
o["tp_r"] = 3.0
tt = simulate(nq, o, cost)
tt = tt[tt.filled].copy()
tt["period"] = "NASDAQ LOCKBOX 2026"
d = run_portfolio(tt, nq, cost, 3, "any")

eq = d.r.cumsum().to_numpy()
dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(d) else 0.0
avg = float(d.r.mean()) if len(d) else float("nan")
n_days = L.entry_time.dt.date.nunique()
summary = {"verdict": "PASS" if (len(d) and avg > 0 and dd >= -20) else "FAIL",
           "period": f"{L.entry_time.min():%Y-%m-%d} → {L.entry_time.max():%Y-%m-%d}",
           "trades": int(len(d)), "per_week": len(d) / (n_days / 5), "avg_r": avg, "total_R": float(d.r.sum()),
           "max_dd_R": dd, "win_rate": float((d.r > 0).mean()),
           "t": float(d.r.mean() / d.r.std(ddof=1) * np.sqrt(len(d))) if len(d) > 2 else float("nan"),
           "tp_hit_share": float((d.reason == "tp").mean()) if "reason" in d else float("nan"),
           "worst_day_R": float(d.groupby(d.entry_time.dt.date).r.sum().min()) if len(d) else 0.0,
           "threshold": thr, "all_breaks_no_model_avg_r_(v1.2 exits)": float(L.r.mean())}
monthly = d.groupby(d.entry_time.dt.strftime("%Y-%m")).agg(trades=("r", "size"), R=("r", "sum"),
                                                          win_rate=("r", lambda r: (r > 0).mean()))
MARK.write_text(json.dumps({"used_at": datetime.now(timezone.utc).isoformat(), "spec": "docs/SYSTEM_SPEC_NQ.md v1.1",
                            "verdict": summary["verdict"]}, indent=1))
md = ["# Nasdaq lockbox result: NQ v1.1 (one-shot)\n",
      "Pre-registered: PASS = avg R per trade > 0 and max drawdown no worse than −20R.\n",
      "## Summary\n", pd.Series(summary).to_frame("value").to_markdown(),
      "\n## By month\n", monthly.round(3).to_markdown()]
(config.REPORTS / "lockbox_nq_v11.md").write_text("\n".join(md), encoding="utf-8")
d.to_csv(config.REPORTS / "lockbox_nq_v11_trades.csv", index=False)
print("\n".join(md))
