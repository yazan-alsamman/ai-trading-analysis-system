"""Phase 3h: do DXY / silver / S&P features improve v1.2?

Same entries and exits as v1.2 (level breaks, stop 1.5×H1 ATR, no TP, exit 5 min before USD high
news or 16:55 NY). Walk-forward LightGBM with and without driver features; then the v1.2 rules:
top 5% (top 2% at 2×), up to 3 open positions. Decision on OOS 2019–22 only.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import (context_arrays, driver_arrays, driver_features, event_features, next_news_utc)
from tsr.levels import build_levels, htf_atr
from tsr.mt5feed import load_driver
from tsr.portfolio import run_portfolio
from tsr.setups import LEVEL_GROUPS, level_events, make_orders

TEST_YEARS = list(range(2019, 2026))
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
GROUP_CODE = {g: n for n, g in enumerate(LEVEL_GROUPS)}
PARAMS = dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=300,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)

bars = load_bars("XAUUSD")
lv = build_levels(bars)
atr_h1 = htf_atr(bars, "1h", 24)
arr = context_arrays(bars, lv)
cal = cal_mod.load()
drivers = {"DXY": load_driver("DXY")["close"], "SILVER": load_driver("SILVER")["close"],
           "SPX": load_driver("#USSPX500")["close"]}
darr = driver_arrays(bars.index, bars["close"], drivers)

# sanity: DXY vs gold 60-minute moves should be clearly negatively correlated
g60 = pd.Series(darr["gold_z60"]); d60 = pd.Series(darr["DXY_z60"]); s60 = pd.Series(darr["SILVER_z60"])
sanity = {"corr(gold, DXY) 60m": g60.corr(d60), "corr(gold, silver) 60m": g60.corr(s60),
          "DXY coverage of gold bars": float(np.isfinite(darr["DXY_z60"]).mean())}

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

X_base = event_features(arr, o.sig_i.to_numpy(), o.side.to_numpy(), o.level.to_numpy(),
                        o.group.map(GROUP_CODE).to_numpy(), o.breaks_before.to_numpy())
X_drv = driver_features(darr, o.sig_i.to_numpy(), o.side.to_numpy())
SETS = {
    "base (v1.2)": X_base,
    "base + DXY": pd.concat([X_base, X_drv.filter(like="dxy")], axis=1),
    "base + DXY + silver": pd.concat([X_base, X_drv.filter(regex="dxy|silver")], axis=1),
    "base + DXY + silver + S&P": pd.concat([X_base, X_drv], axis=1),
}

t_all = simulate(bars, o, COST)
keep = t_all.filled.to_numpy()
t = t_all[keep].reset_index(drop=True)
year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
period = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
y = (t.r > 0).astype(int).to_numpy()

rows, imps = [], {}
for name, Xf in SETS.items():
    X = Xf[keep].reset_index(drop=True)
    p = np.full(len(t), np.nan)
    gains = []
    for Y in TEST_YEARS:
        tr, te = year < Y, year == Y
        m = LGBMClassifier(**PARAMS).fit(X[tr], y[tr])
        p[te] = m.predict_proba(X[te])[:, 1]
        gains.append(pd.Series(m.booster_.feature_importance("gain"), index=X.columns))
    imps[name] = pd.concat(gains, axis=1).mean(axis=1)
    tt = t.assign(p_raw=p, period=period).dropna(subset=["p_raw"])
    ref = np.sort(tt.loc[tt.period == "OOS 2019-22", "p_raw"].to_numpy())
    pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
    tt["w"] = np.select([pct <= 2, pct <= 5], [2.0, 1.0], 0.0)
    cand = tt[tt.w > 0]
    d = run_portfolio(cand, bars, COST, max_pos=3, direction="any")
    d = d.merge(cand[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"])
    for per, g in d.groupby("period"):
        pnl = (g.w * g.r).to_numpy()
        eq = np.cumsum(pnl)
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        rows.append({"features": name, "period": per, "trades": len(g), "R_per_risk": pnl.sum() / g.w.sum(),
                     "ret_over_dd": pnl.sum() / abs(dd), "total_R": pnl.sum(), "max_dd_R": dd,
                     "flat_avg_r": g.r.mean(), "t_stat_flat": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g))})
    if name == "base + DXY + silver + S&P":
        yr = d.assign(pnl=d.w * d.r).groupby(d.entry_time.dt.year).agg(trades=("r", "size"), R=("pnl", "sum"))

res = pd.DataFrame(rows).pivot_table(index="features", columns="period", sort=False,
                                     values=["R_per_risk", "ret_over_dd", "total_R", "max_dd_R", "flat_avg_r",
                                             "t_stat_flat", "trades"])
res.columns = [f"{a} {b}" for a, b in res.columns]
imp = imps["base + DXY + silver + S&P"]
imp = (imp / imp.sum()).sort_values(ascending=False).head(15)
md = ["# Phase 3h: driver features (DXY, silver, S&P) under the v1.2 rules\n",
      "## Data sanity\n", pd.Series(sanity).round(3).to_frame("value").to_markdown(),
      "\n## v1.2 rules with each feature set (decide on OOS 2019–22)\n", res.round(3).to_markdown(),
      "\n## Feature importance with all drivers (share of gain, top 15)\n", imp.round(3).to_frame("share").to_markdown(),
      "\n## Yearly (all drivers)\n", yr.round(2).to_markdown()]
(config.REPORTS / "phase3h_drivers.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
