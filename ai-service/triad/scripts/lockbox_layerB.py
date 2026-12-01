"""ONE-SHOT 2026 test of Layer B (impulse continuation + model). Do not re-run after changes.

Pre-registered before seeing any 2026 result for this layer (2026-11-23):
- Events: M5 candle with range ≥ 3× the previous day's median M5 range and body ≥ 60% of range; at most one
  per 30 minutes; trade in the candle's direction; market entry at the first M1 bar after the candle closes.
- Exits: stop 2×H1 ATR, no TP, exit after 240 minutes, 5 min before a USD high-impact release, or 16:55 NY.
- Model: LightGBM (v1.2 params) on v1.2 context features + impulse descriptors (ratio, body share, M5 volume
  ratio, minutes since / to USD high news), trained on ALL dev trades (entries before 2026-01-10).
- Selection: score ≥ 95th percentile of the walk-forward scores 2019–2025 (same rule as the gold lockbox).
- Book: up to 3 open positions, any direction, 1R each.
- Period: entries 2026-01-10 → end of the gold data (2026-11-05).
- PASS = average R per trade > 0 AND max drawdown no worse than −17R. FAIL otherwise.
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
from tsr.features import news_features
from tsr.levels import build_levels
from tsr.pipeline import PARAMS, trades_from_events, walk_forward
from tsr.portfolio import run_portfolio

MARK = config.LOCKBOX_DIR / "USED_layerB_impulse.json"
if MARK.exists():
    raise SystemExit(f"Layer B 2026 test already used: {MARK.read_text()}")
CUT = pd.Timestamp(config.LOCKBOX_START)

cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
cal = cal.drop_duplicates("value_id").sort_values("ts")
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD", allow_lockbox=True)
lv = build_levels(bars, round_step=gi["round_step"])

m5 = bars.resample("5min", label="left", closed="left").agg(
    {"open": "first", "high": "max", "low": "min", "close": "last", "tick_volume": "sum"}).dropna()
rng = m5.high - m5.low
base = rng.rolling(288, min_periods=100).median().shift(1)
last_m1 = bars.index.searchsorted(m5.index + pd.Timedelta(minutes=5)) - 1
e = pd.DataFrame({"i": last_m1, "ratio": (rng / base).to_numpy(), "body_frac": ((m5.close - m5.open).abs() / rng).to_numpy(),
                  "dir": np.sign(m5.close - m5.open).to_numpy(), "m5_open": m5.open.to_numpy(),
                  "m5_tv_rel": (m5.tick_volume / m5.tick_volume.rolling(288, min_periods=100).median().shift(1)).to_numpy()},
                 index=m5.index)
e = e[(e.i >= 0) & (e.i < len(bars) - 1) & (e.ratio >= 3.0) & (e.body_frac >= 0.6) & (e.dir != 0)].dropna()
e = e[~e.index.floor("30min").duplicated()]
nf = news_features(cal, bars.index[e.i.to_numpy()], e.dir.to_numpy())
ev = pd.DataFrame({"i": e.i.to_numpy(), "kind": np.where(e.dir > 0, "break_up", "break_down"), "level": e.m5_open.to_numpy(),
                   "group": "IMPULSE", "level_col": "IMPULSE", "ratio": e.ratio.to_numpy(), "body_frac": e.body_frac.to_numpy(),
                   "m5_tv_rel": e.m5_tv_rel.to_numpy(), "news_mins_since": nf.news_mins_since.to_numpy(),
                   "news_mins_to": nf.news_mins_to.to_numpy()})
EXTRA = ["ratio", "body_frac", "m5_tv_rel", "news_mins_since", "news_mins_to"]

t, X = trades_from_events(bars, cal, cost, ev, lv=lv, k=2.0, time_stop=240)
X = pd.concat([X, t[EXTRA].reset_index(drop=True)], axis=1)
dev = (t.entry_time < CUT).to_numpy()
lock = ~dev

td, Xd = t[dev].reset_index(drop=True), X[dev].reset_index(drop=True)
p_wf, _ = walk_forward(td, Xd)
ref = p_wf[(td.entry_time < pd.Timestamp("2026-01-01", tz="UTC")).to_numpy() & np.isfinite(p_wf)]
thr = float(np.quantile(ref, 0.95))
model = LGBMClassifier(**PARAMS).fit(Xd, (td.r > 0).astype(int))

L = t[lock].reset_index(drop=True)
L["p_raw"] = model.predict_proba(X[lock].reset_index(drop=True))[:, 1]
L["period"] = "LAYER B 2026"
cand = L[L.p_raw >= thr]
d = run_portfolio(cand, bars, cost, 3, "any")

eq = d.r.cumsum().to_numpy()
dd = float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()) if len(d) else 0.0
avg = float(d.r.mean()) if len(d) else float("nan")
n_days = lv.loc[(lv.index >= CUT), "day"].nunique()
summary = {"verdict": "PASS" if (avg > 0 and dd >= -17) else "FAIL", "trades": int(len(d)), "per_day": len(d) / n_days,
           "avg_r": avg, "total_R": float(d.r.sum()), "max_dd_R": dd,
           "t": float(d.r.mean() / d.r.std(ddof=1) * np.sqrt(len(d))) if len(d) > 2 else float("nan"),
           "win_rate": float((d.r > 0).mean()), "worst_day_R": float(d.groupby(d.entry_time.dt.date).r.sum().min()),
           "threshold": thr, "all_impulses_no_model_avg_r": float(L.r.mean()), "all_impulses_count": int(len(L))}
monthly = d.groupby(d.entry_time.dt.strftime("%Y-%m")).agg(trades=("r", "size"), R=("r", "sum"),
                                                          win_rate=("r", lambda r: (r > 0).mean()))
v12 = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])
both = pd.concat([d.groupby(d.entry_time.dt.date).r.sum().rename("layerB"),
                  v12.groupby(pd.to_datetime(v12.entry_time, utc=True).dt.date).pnl.sum().rename("v12")], axis=1).fillna(0)
summary["daily_corr_with_v12_2026"] = float(both.corr().iloc[0, 1])
MARK.write_text(json.dumps({"used_at": datetime.now(timezone.utc).isoformat(),
                            "spec": "Layer B impulse continuation + model, top 5%", "verdict": summary["verdict"]}, indent=1))
md = ["# Layer B — 2026 one-shot test (impulse continuation + model)\n",
      "Pre-registered: PASS = avg R per trade > 0 and max drawdown no worse than −17R.\n",
      "## Summary\n", pd.Series(summary).to_frame("value").to_markdown(),
      "\n## By month\n", monthly.round(3).to_markdown()]
(config.REPORTS / "lockbox_layerB.md").write_text("\n".join(md), encoding="utf-8")
d.to_csv(config.REPORTS / "lockbox_layerB_trades.csv", index=False)
print("\n".join(md))
