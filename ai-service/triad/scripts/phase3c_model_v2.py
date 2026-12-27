"""Phase 3c: model v2 = Phase 3 features + news (+ drivers when available), new exit plan, news exits.

Exit plan from Phase 3b: stop 1.5×H1 ATR, no TP, close at 16:55 NY.
News exit variant: also close 5 minutes before the next high-importance USD release.
Every choice is made on walk-forward OOS 2019–22; VALID 2023–26 is reported alongside.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import one_at_a_time, simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import (context_arrays, driver_arrays, driver_features, event_features,
                          news_features, next_news_utc)
from tsr.levels import build_levels, htf_atr
from tsr.metrics import summary
from tsr.setups import LEVEL_GROUPS, level_events, make_orders

TEST_YEARS = list(range(2019, 2026))
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
GROUP_CODE = {g: n for n, g in enumerate(LEVEL_GROUPS)}
MODEL = dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=300,
             subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)

bars = load_bars("XAUUSD")
lv = build_levels(bars)
atr_h1 = htf_atr(bars, "1h", 24)
arr = context_arrays(bars, lv)
cal = cal_mod.load()
ev = level_events(bars, lv)
ev = ev[ev.kind.str.startswith("break")].copy()
ev["breaks_before"] = ev.sort_values("i").groupby("day").cumcount()

# ---- drivers (optional)
drv_dir = config.PROCESSED / "drivers"
drivers = {}
for name, file in [("DXY", "DXY_M1.parquet"), ("SILVER", "SILVER_M1.parquet"), ("SPX", "USSPX500_M1.parquet")]:
    if (drv_dir / file).exists():
        drivers[name] = pd.read_parquet(drv_dir / file)["close"]
darr = driver_arrays(bars.index, bars["close"], drivers) if drivers else {}

o = make_orders(bars, ev, "break", 1.5 * atr_h1, np.nan, 0)
o = o.merge(ev[["i", "level_col", "kind", "breaks_before"]].rename(columns={"i": "sig_i"}),
            on=["sig_i", "level_col", "kind"], how="left")
sig_ts = bars.index[o.sig_i.to_numpy()]

X_base = event_features(arr, o.sig_i.to_numpy(), o.side.to_numpy(), o.level.to_numpy(),
                        o.group.map(GROUP_CODE).to_numpy(), o.breaks_before.to_numpy())
X_news = news_features(cal, sig_ts, o.side.to_numpy())
X_drv = driver_features(darr, o.sig_i.to_numpy(), o.side.to_numpy()) if darr else pd.DataFrame(index=o.index)
FEATURE_SETS = {"base": X_base, "base+news": pd.concat([X_base, X_news], axis=1)}
if len(X_drv.columns):
    FEATURE_SETS["base+news+drivers"] = pd.concat([X_base, X_news, X_drv], axis=1)

# ---- two exit plans on the same entries
o_news = o.copy()
nxt = next_news_utc(cal, sig_ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = pd.DatetimeIndex(o.force_exit_ts)
earlier = np.asarray(nxt.notna() & (nxt < fe))
o_news["force_exit_ts"] = fe.where(~earlier, nxt)
EXITS = {"hold to 16:55 NY": simulate(bars, o, COST), "exit 5m before USD high news": simulate(bars, o_news, COST)}

rows, oos_store = [], {}
n_days = {"OOS 2019-22": lv.loc[(lv.index >= pd.Timestamp("2019-01-01", tz="UTC")) & (lv.index < SEL_END), "day"].nunique(),
          "VALID 2023-26": lv.loc[lv.index >= SEL_END, "day"].nunique()}
for exit_name, t_all in EXITS.items():
    keep = t_all.filled.to_numpy()
    t = t_all[keep].reset_index(drop=True)
    year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
    y = (t.r > 0).astype(int).to_numpy()
    for fs_name, X_full in FEATURE_SETS.items():
        X = X_full[keep].reset_index(drop=True)
        p = np.full(len(t), np.nan)
        for Y in TEST_YEARS:
            tr, te = year < Y, year == Y
            p[te] = LGBMClassifier(**MODEL).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        tt = t.assign(p_raw=p).dropna(subset=["p_raw"])
        tt["period"] = np.where(tt.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
        oos_store[(exit_name, fs_name)] = tt
        fit = tt.period == "OOS 2019-22"
        for label, qq in [("all", 0.0), ("top 20%", 0.8), ("top 10%", 0.9)]:
            thr = tt.loc[fit, "p_raw"].quantile(qq) if qq else -np.inf
            for per in n_days:
                sub = tt[(tt.p_raw >= thr) & (tt.period == per)]
                s = summary(sub)
                seq = one_at_a_time(sub)
                rows.append({"exit": exit_name, "features": fs_name, "filter": label, "period": per,
                             "trades": s.trades, "per_day": s.trades / n_days[per], "win_rate": s.win_rate,
                             "avg_r": s.avg_r, "t_stat": s.t_stat, "pf": s.profit_factor, "max_dd_r": s.max_dd_r,
                             "seq_avg_r": summary(seq).avg_r, "seq_per_day": len(seq) / n_days[per]})

res = pd.DataFrame(rows)
wide = res.pivot_table(index=["exit", "features", "filter"], columns="period",
                       values=["avg_r", "t_stat", "per_day", "seq_avg_r", "max_dd_r"])
wide.columns = [f"{a} {b}" for a, b in wide.columns]
best_key = wide.xs("top 20%", level="filter")["avg_r OOS 2019-22"].idxmax()
best = oos_store[best_key]
yearly = best[best.p_raw >= best.loc[best.period == "OOS 2019-22", "p_raw"].quantile(0.8)] \
    .groupby(best.entry_time.dt.year)["r"].agg(["size", "mean"]).rename(columns={"size": "trades", "mean": "avg_r"})

md = ["# Phase 3c: model v2 (news + drivers) with the Phase 3b exit plan\n",
      f"Drivers available: {', '.join(drivers) or 'none'}. Entries: all level breaks; stop 1.5×H1 ATR, no TP.\n",
      "seq_* = one position at a time.\n",
      wide.round(3).to_markdown(),
      f"\n## Best by OOS 2019–22 (top 20%): {best_key}\n", yearly.round(3).to_markdown()]
(config.REPORTS / "phase3c_model_v2.md").write_text("\n".join(md), encoding="utf-8")
for k, v in oos_store.items():
    v.to_parquet(config.REPORTS / f"phase3c_oos_{k[0][:4]}_{k[1].replace('+', '_')}.parquet")
print("\n".join(md))
