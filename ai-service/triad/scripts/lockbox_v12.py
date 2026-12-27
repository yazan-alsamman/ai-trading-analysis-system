"""ONE-SHOT lockbox test of the frozen v1.2 spec (docs/SYSTEM_SPEC.md). Do not re-run after changes.

Pre-registered before seeing any lockbox result (2026-11-23):
- Period: entries from 2026-01-10 00:00 UTC to the end of the gold file (2026-11-05).
- Model: v1.2 LightGBM trained on ALL dev trades (entries before 2026-01-10), same params/features/label.
- Thresholds: 95th / 98th percentiles of the walk-forward OOS scores 2019–2025 (phase3c base, news exit).
- Rules: up to 3 positions; top 2% → 2R, top 2–5% → 1R; exits = SL / 5 min before USD high news / 16:55 NY.
- Expectation: ≈0.7 trades/day; R per unit risk ≈ +0.20. With ~150 trades the standard error is ≈ ±0.11R,
  so results between ≈ 0 and +0.4 are statistically consistent with the development estimate.
- PASS = R per unit risk > 0 AND max drawdown no worse than −32R (worst seen in development).
- FAIL = R per unit risk ≤ 0 OR drawdown beyond −32R. A FAIL means: do not go live; rethink.
"""
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import context_arrays, event_features, next_news_utc
from tsr.levels import build_levels, htf_atr
from tsr.portfolio import run_portfolio
from tsr.setups import LEVEL_GROUPS, level_events, make_orders

MARK = config.LOCKBOX_DIR / "USED_v1.2.json"
if MARK.exists():
    raise SystemExit(f"Lockbox already used: {MARK.read_text()}")

CUT = pd.Timestamp(config.LOCKBOX_START)
GROUP_CODE = {g: n for n, g in enumerate(LEVEL_GROUPS)}
PARAMS = dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=300,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)

bars = load_bars("XAUUSD", allow_lockbox=True)
cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
cal = cal.drop_duplicates("value_id").sort_values("ts")
lv = build_levels(bars)
atr_h1 = htf_atr(bars, "1h", 24)
arr = context_arrays(bars, lv)
ev = level_events(bars, lv)
ev = ev[ev.kind.str.startswith("break")].copy()
ev["breaks_before"] = ev.sort_values("i").groupby("day").cumcount()
o = make_orders(bars, ev, "break", 1.5 * atr_h1, np.nan, 0)
o = o.merge(ev[["i", "level_col", "kind", "breaks_before"]].rename(columns={"i": "sig_i"}),
            on=["sig_i", "level_col", "kind"], how="left")
sig_ts = bars.index[o.sig_i.to_numpy()]
fe = pd.DatetimeIndex(o.force_exit_ts)
nxt = next_news_utc(cal, sig_ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
X_all = event_features(arr, o.sig_i.to_numpy(), o.side.to_numpy(), o.level.to_numpy(),
                       o.group.map(GROUP_CODE).to_numpy(), o.breaks_before.to_numpy())

t_all = simulate(bars, o, COST)
keep = t_all.filled.to_numpy()
t = t_all[keep].reset_index(drop=True)
X = X_all[keep].reset_index(drop=True)
dev = (t.entry_time < CUT).to_numpy()
lock = ~dev

model = LGBMClassifier(**PARAMS).fit(X[dev], (t.r[dev] > 0).astype(int))
t["p_raw"] = np.nan
t.loc[lock, "p_raw"] = model.predict_proba(X[lock])[:, 1]

wf = pd.read_parquet(config.REPORTS / "phase3c_oos_exit_base.parquet")
wf = wf[wf.entry_time < pd.Timestamp("2026-01-01", tz="UTC")]
thr5, thr2 = wf.p_raw.quantile(0.95), wf.p_raw.quantile(0.98)

L = t[lock].copy()
L["period"] = "LOCKBOX 2026"
L["w"] = np.select([L.p_raw >= thr2, L.p_raw >= thr5], [2.0, 1.0], 0.0)
cand = L[L.w > 0]
d = run_portfolio(cand, bars, COST, max_pos=3, direction="any")
d = d.merge(cand[["entry_idx", "side", "w", "p_raw", "group"]].drop_duplicates(["entry_idx", "side"]),
            on=["entry_idx", "side"])
d["pnl"] = d.w * d.r

n_days = lv.loc[lv.index >= CUT, "day"].nunique()
eq = d.pnl.cumsum().to_numpy()
dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(d) else 0.0
r_per_risk = float(d.pnl.sum() / d.w.sum()) if len(d) else float("nan")
verdict = "PASS" if (r_per_risk > 0 and dd >= -32) else "FAIL"
summary = {
    "verdict": verdict, "trades": int(len(d)), "trading_days": int(n_days), "per_day": len(d) / n_days,
    "R_per_risk": r_per_risk, "total_R": float(d.pnl.sum()), "max_dd_R": dd,
    "flat_avg_r": float(d.r.mean()), "flat_t_stat": float(d.r.mean() / d.r.std(ddof=1) * np.sqrt(len(d))),
    "win_rate": float((d.r > 0).mean()), "share_2x": float((d.w == 2).mean()),
    "worst_day_R": float(d.groupby(d.entry_time.dt.date).pnl.sum().min()),
    "thr_top5": float(thr5), "thr_top2": float(thr2),
}
monthly = d.groupby(d.entry_time.dt.strftime("%Y-%m")).agg(trades=("r", "size"), R=("pnl", "sum"),
                                                          win_rate=("r", lambda r: (r > 0).mean()))
by_size = d.groupby("w").agg(trades=("r", "size"), win_rate=("r", lambda r: (r > 0).mean()), avg_r=("r", "mean"))
by_group = d.groupby("group").agg(trades=("r", "size"), avg_r=("r", "mean"))
base_all = {"all lockbox breaks (no model), avg R": float(L.r.mean()), "count": int(len(L))}

MARK.write_text(json.dumps({"used_at": datetime.now(timezone.utc).isoformat(), "spec": "docs/SYSTEM_SPEC.md v1.2",
                            "verdict": verdict}, indent=1))
md = ["# Lockbox result: v1.2 (one-shot, 2026-01-10 → 2026-11-05)\n",
      "Pre-registered: PASS = R per unit risk > 0 and max drawdown no worse than −32R.\n",
      "## Summary\n", pd.Series(summary).to_frame("value").to_markdown(),
      "\n## Context: every break in the lockbox with no model filter\n", pd.Series(base_all).to_frame("value").to_markdown(),
      "\n## By month\n", monthly.round(3).to_markdown(),
      "\n## By size band (2R = top 2%)\n", by_size.round(3).to_markdown(),
      "\n## By level group\n", by_group.round(3).to_markdown()]
(config.REPORTS / "lockbox_v12.md").write_text("\n".join(md), encoding="utf-8")
d.to_csv(config.REPORTS / "lockbox_v12_trades.csv", index=False)
print("\n".join(md))
