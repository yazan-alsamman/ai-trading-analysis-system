"""Can we predict HOW MUCH gold will move today (not the direction)?

Decision at 01:59 NY (end of Asia, before London), the same point as the Phase 4 daily model.
Target: the rest-of-day range (high − low from 02:00 to 16:54 NY) in daily ATRs (ATR of completed days).
Forecasts compared, walk-forward by year (train on years < Y):
  NAIVE-ATR   always the training-period average ratio (i.e. "today ≈ ATR")
  YESTERDAY   yesterday's range ÷ ATR, rescaled by a one-variable fit
  ASIA        the Asia-session range so far, one-variable fit
  LINEAR      ridge regression on all daily features
  AI          LightGBM on all daily features (incl. scheduled USD news today, day of week, regime, Asia range…)
Metrics: correlation with the realised range, R² against NAIVE, rank correlation, and AUC for "big day"
(top 30% of ranges by the training-period threshold). OOS 2019–22 and VALID 2023–26.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import roc_auc_score

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.daily import build_daily
from tsr.data import load_bars
from tsr.features import context_arrays
from tsr.levels import build_levels

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
arr = context_arrays(bars, lv)
D = build_daily(bars, lv, arr, cal)
h, l = bars.high.to_numpy(), bars.low.to_numpy()
D["rng_rest"] = [(h[i + 1:x + 1].max() - l[i + 1:x + 1].min()) for i, x in zip(D.i, D.x)]
D["y"] = np.log(D.rng_rest / D.atr_d1)
D["year"] = D.ts.dt.year.clip(upper=2025)
D["period"] = np.where(D.ts < pd.Timestamp("2019-01-01", tz="UTC"), "train-only",
                       np.where(D.ts < SEL_END, "OOS 2019-22", "VALID 2023-26"))
FEATS = [c for c in D.columns if c not in ("day", "i", "x", "ts", "move_atr", "dir_up", "trend_day", "atr_d1", "atr_h1",
                                           "year", "period", "rng_rest", "y")]
X = D[FEATS].astype(float)
y = D.y.to_numpy()
pred = {k: np.full(len(D), np.nan) for k in ("NAIVE-ATR", "YESTERDAY", "ASIA", "LINEAR", "AI")}
big_thr = np.full(len(D), np.nan)
for Y in range(2019, 2026):
    tr, te = (D.year < Y).to_numpy(), (D.year == Y).to_numpy()
    pred["NAIVE-ATR"][te] = y[tr].mean()
    for name, col in (("YESTERDAY", "prev_range"), ("ASIA", "asia_range")):
        xx = np.log(X[col].clip(lower=1e-3))
        ok = tr & np.isfinite(xx)
        a, b = np.polyfit(xx[ok], y[ok], 1)
        pred[name][te] = a * xx[te] + b
    med = X[tr].median()
    mu, sd = X[tr].fillna(med).mean(), X[tr].fillna(med).std().replace(0, 1)
    pred["LINEAR"][te] = Ridge(alpha=10).fit((X[tr].fillna(med) - mu) / sd, y[tr]).predict((X[te].fillna(med) - mu) / sd)
    pred["AI"][te] = LGBMRegressor(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=40,
                                   subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1).fit(X[tr], y[tr]).predict(X[te])
    big_thr[te] = np.quantile(y[tr], 0.7)

rows = []
for per in ("OOS 2019-22", "VALID 2023-26"):
    m = (D.period == per).to_numpy()
    yt = y[m]
    big = yt >= big_thr[m]
    base_mse = np.mean((yt - pred["NAIVE-ATR"][m]) ** 2)
    for k, pk in pred.items():
        pp = pk[m]
        ok = np.isfinite(pp)
        rows.append({"forecast": k, "period": per, "days": int(ok.sum()),
                     "corr": np.corrcoef(pp[ok], yt[ok])[0, 1] if k != "NAIVE-ATR" else np.nan,
                     "rank_corr": pd.Series(pp[ok]).corr(pd.Series(yt[ok]), method="spearman") if k != "NAIVE-ATR" else np.nan,
                     "R2_vs_naive": 1 - np.mean((yt[ok] - pp[ok]) ** 2) / base_mse,
                     "AUC_big_day": roc_auc_score(big[ok], pp[ok]) if k != "NAIVE-ATR" else 0.5})
res = pd.DataFrame(rows).pivot_table(index="forecast", columns="period", values=["corr", "rank_corr", "R2_vs_naive",
                                                                                "AUC_big_day"], sort=False)
res.columns = [f"{a} {b}" for a, b in res.columns]

# what does the AI forecast look like in practice? realised range by forecast quintile (VALID)
m = (D.period == "VALID 2023-26").to_numpy()
q = pd.qcut(pred["AI"][m], 5, labels=["very quiet", "quiet", "normal", "active", "very active"])
quint = pd.DataFrame({"forecast_bucket": q, "realised_range_in_ATR": np.exp(y[m]),
                      "realised_range_$": D.rng_rest.to_numpy()[m]}).groupby("forecast_bucket", observed=True).agg(
    days=("realised_range_in_ATR", "size"), median_range_ATR=("realised_range_in_ATR", "median"),
    median_range_usd=("realised_range_$", "median"))
imp = pd.Series(LGBMRegressor(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=40, verbose=-1)
                .fit(X, y).booster_.feature_importance("gain"), index=FEATS)
imp = (imp / imp.sum()).sort_values(ascending=False).head(8)
md = ["# Predicting how much gold moves today (decision at 01:59 NY, target = rest-of-day range)\n",
      "R² vs naive = share of the day-to-day variation explained beyond 'today ≈ ATR'. AUC 0.5 = no skill.\n",
      res.round(3).to_markdown(),
      "\n## AI forecast buckets vs what actually happened (VALID 2023–26)\n", quint.round(2).to_markdown(),
      "\n## What drives the forecast (share of gain)\n", imp.round(3).to_frame("share").to_markdown()]
(config.REPORTS / "vol_forecast.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
