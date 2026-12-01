"""Does tick-spread information improve the daily range forecast? (gold)

Forecast (as in the live model): at the close of the 01:59 NY bar, predict log(rest-of-day range ÷ daily ATR).
Base model: ridge on the daily features (tsr/daily.py), trained on 2016–2024 only, scored on 2025-01 → 2026-11-05.
New information, all known by 01:59 NY (from the ticks, Asia session 18:30 → 01:59 NY):
  asia_spread_rel   mean tick spread ÷ its median over the previous 10 days (same window)
  asia_smax_rel     max over the session of (minute max spread ÷ its same-minute baseline)
  asia_spikes       minutes with max spread ≥ 2× baseline
  asia_quotes_rel   number of quote updates ÷ median of the previous 10 days
Test: on the 2025–26 days, walk forward month by month (fit on earlier 2025–26 days only, ≥ 120 days) a small ridge
on [base prediction + new features] vs [base prediction alone]. Score = correlation with the actual outcome,
and the share of "big days" (top 20%) caught in the top-20% forecasts.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from tsr import calendar as cal_mod
from tsr import config
from tsr.daily import build_daily
from tsr.data import load_bars
from tsr.features import context_arrays
from tsr.levels import build_levels
from tsr.ticks import minute_stats, ny_minutes, spread_rel

cal = cal_mod.load()
bars = load_bars("XAUUSD", allow_lockbox=True)          # gold lockbox already spent
lv = build_levels(bars, round_step=25.0)
arr = context_arrays(bars, lv)
D = build_daily(bars, lv, arr, cal)
h, lo = bars.high.to_numpy(), bars.low.to_numpy()
D["rng_rest"] = [(h[i + 1:x + 1].max() - lo[i + 1:x + 1].min()) for i, x in zip(D.i, D.x)]
D["y"] = np.log(D.rng_rest / D.atr_d1)
D["day"] = pd.to_datetime(D["day"])
FEATS = [c for c in D.columns if c not in ("day", "i", "x", "ts", "move_atr", "dir_up", "trend_day", "atr_d1", "atr_h1",
                                           "rng_rest", "y")]
tr = D.ts < pd.Timestamp("2025-01-01", tz="UTC")
te = (D.ts >= pd.Timestamp("2025-01-02", tz="UTC")) & (D.ts < pd.Timestamp("2026-11-06", tz="UTC"))
X = D[FEATS].astype(float)
med = X[tr].median()
mu, sd = X[tr].fillna(med).mean(), X[tr].fillna(med).std().replace(0, 1)
base = Ridge(alpha=10).fit(((X[tr].fillna(med) - mu) / sd), D.y[tr])
D["base_pred"] = base.predict((X.fillna(med) - mu) / sd)

# ---- Asia-session tick features
m = minute_stats()
mins, day = ny_minutes(m.index)
rel = spread_rel(m)
asia = (mins >= 30) & (mins <= 479)
g = pd.DataFrame({"day": day, "s_mean": m.s_mean.to_numpy(), "rel": rel, "spike": rel >= 2, "n": m.n.to_numpy()})[asia]
A = g.groupby("day").agg(s_mean=("s_mean", "mean"), asia_smax_rel=("rel", "max"), asia_spikes=("spike", "sum"),
                         quotes=("n", "sum"), minutes=("n", "size"))
A = A[A.minutes >= 300]
A["asia_spread_rel"] = A.s_mean / A.s_mean.rolling(10, min_periods=5).median().shift(1)
A["asia_quotes_rel"] = A.quotes / A.quotes.rolling(10, min_periods=5).median().shift(1)
NEW = ["asia_spread_rel", "asia_smax_rel", "asia_spikes", "asia_quotes_rel"]
T = D[te].set_index("day").join(A[NEW], how="inner").dropna(subset=NEW + ["y"])
T = T.sort_index()
T["asia_smax_rel"] = np.log(T.asia_smax_rel.clip(lower=0.5))
T["asia_spikes"] = np.log1p(T.asia_spikes)

# ---- walk forward inside 2025–26
months = T.index.to_period("M")
pred_b, pred_n = np.full(len(T), np.nan), np.full(len(T), np.nan)
for mo in months.unique():
    fit = np.asarray(months < mo)
    sc = np.asarray(months == mo)
    if fit.sum() < 120:
        continue
    for cols, out in ((["base_pred"], pred_b), (["base_pred"] + NEW, pred_n)):
        Z = T[cols]
        zm, zs = Z[fit].mean(), Z[fit].std().replace(0, 1)
        r = Ridge(alpha=5).fit((Z[fit] - zm) / zs, T.y[fit])
        out[sc] = r.predict((Z[sc] - zm) / zs)
ok = np.isfinite(pred_b)
y = T.y.to_numpy()[ok]


def score(p):
    big = y >= np.quantile(y, 0.8)
    top = p >= np.quantile(p, 0.8)
    return {"corr": np.corrcoef(p, y)[0, 1], "big_days_caught": (big & top).sum() / big.sum(),
            "mae": np.mean(np.abs(p - y))}


rows = [{"model": "raw base ridge (trained 2016–24, no refit)", **score(T.base_pred.to_numpy()[ok])},
        {"model": "base, recalibrated monthly", **score(pred_b[ok])},
        {"model": "base + Asia spread/quote features", **score(pred_n[ok])}]
corr_single = pd.DataFrame({"feature": NEW,
                            "corr_with_outcome": [np.corrcoef(T[c], T.y)[0, 1] for c in NEW],
                            "corr_with_base_residual": [np.corrcoef(T[c], T.y - T.base_pred)[0, 1] for c in NEW]})
md = ["# Daily range forecast: does tick-spread information help? (gold)\n", __doc__.replace("\n", "  \n"),
      f"Days scored: {ok.sum()} (of {len(T)} with tick data)\n",
      pd.DataFrame(rows).round(3).to_markdown(index=False), "\n## Single features (2025–26 days)\n",
      corr_single.round(3).to_markdown(index=False)]
(config.REPORTS / "vol_spread.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
