"""Train and save everything the live service needs (gold). Per docs/SYSTEM_SPEC.md the live model is trained on
all history before the current year. Output: models/live_gold.pkl

- v1.2 LightGBM (v1.2 params / features / label), feature order
- thresholds: 95th / 98th percentiles of the walk-forward OOS scores 2019–2025 (top 5% → trade, top 2% → 2×)
- confidence calibration: isotonic map score → P(trade closes in profit), fitted on those OOS scores
- daily range forecast (ridge at 01:59 NY) + bucket cut points and typical ranges per bucket
"""
import pickle
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import Ridge

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.daily import build_daily
from tsr.data import load_bars
from tsr.features import context_arrays
from tsr.levels import build_levels
from tsr.pipeline import PARAMS, build_trades, walk_forward

TRAIN_END = pd.Timestamp("2026-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
bars = load_bars("XAUUSD")
t, X = build_trades(bars, cal, gi["cost"], gi["round_step"], k=1.5)
tr = (t.entry_time < TRAIN_END).to_numpy()
t, X = t[tr].reset_index(drop=True), X[tr].reset_index(drop=True)
p_wf, _ = walk_forward(t, X)
oos = np.isfinite(p_wf) & (t.period != "train-only").to_numpy()
thr5, thr2 = float(np.quantile(p_wf[oos], 0.95)), float(np.quantile(p_wf[oos], 0.98))
thr_bottom2 = float(np.quantile(p_wf[oos], 0.02))     # REV2 observation signal (docs/SYSTEM_SPEC_REV2_SHADOW.md)

# Confidence sizing — OBSERVATION ONLY (S-KELLY-CAP2, reports/v12_extend_and_size*.md). Everything fitted on OOS 2019–22 only,
# exactly as in the research: expected net R per walk-forward score (isotonic), normaliser and scale so the average weight
# of the top-5% candidates equals v1.2's own (2× for the top 2%), weights clipped to 0.25–2R.
m22 = oos & (t.entry_time < pd.Timestamp("2023-01-01", tz="UTC")).to_numpy()
iso_er = IsotonicRegression(out_of_bounds="clip").fit(p_wf[m22], t.r.to_numpy()[m22])
ref22 = np.sort(p_wf[m22])
pct22 = 100 * (1 - np.searchsorted(ref22, p_wf[m22], side="right") / len(ref22))
er22 = iso_er.predict(p_wf[m22])[pct22 <= 5]
size_norm = float(np.clip(er22, 0, None).mean())
w12 = np.where(pct22[pct22 <= 5] <= 2, 2.0, 1.0).mean()
raw = np.clip(er22, 0, None) / size_norm
lo_s, hi_s = 0.1, 20.0
for _ in range(60):
    mid = (lo_s + hi_s) / 2
    lo_s, hi_s = (mid, hi_s) if np.clip(raw * mid, 0.25, 2.0).mean() < w12 else (lo_s, mid)
size_scale = (lo_s + hi_s) / 2
print(f"confidence sizing (observation): norm={size_norm:.4f}, scale={size_scale:.3f}")
iso = IsotonicRegression(out_of_bounds="clip").fit(p_wf[oos], (t.r.to_numpy()[oos] > 0))
model = LGBMClassifier(**PARAMS).fit(X, (t.r > 0).astype(int))
sel = p_wf[oos] >= thr5
print(f"v1.2: {len(t):,} training trades, thr5={thr5:.4f}, thr2={thr2:.4f}, "
      f"calibrated win% of selected (OOS) ≈ {iso.predict(p_wf[oos][sel]).mean():.3f}")

# daily range forecast (ridge), same features as reports/vol_forecast.md
lv = build_levels(bars, round_step=gi["round_step"])
arr = context_arrays(bars, lv)
D = build_daily(bars, lv, arr, cal)
h, lo = bars.high.to_numpy(), bars.low.to_numpy()
D["rng_rest"] = [(h[i + 1:x + 1].max() - lo[i + 1:x + 1].min()) for i, x in zip(D.i, D.x)]
D = D[D.ts < TRAIN_END]
VFEATS = [c for c in D.columns if c not in ("day", "i", "x", "ts", "move_atr", "dir_up", "trend_day", "atr_d1", "atr_h1",
                                            "rng_rest")]
VX = D[VFEATS].astype(float)
vy = np.log(D.rng_rest / D.atr_d1).to_numpy()
med = VX.median()
mu, sd = VX.fillna(med).mean(), VX.fillna(med).std().replace(0, 1)
ridge = Ridge(alpha=10).fit((VX.fillna(med) - mu) / sd, vy)
vpred = ridge.predict((VX.fillna(med) - mu) / sd)
cuts = np.quantile(vpred, [0.2, 0.4, 0.6, 0.8])
bucket = np.searchsorted(cuts, vpred)
recent = (D.ts >= pd.Timestamp("2025-01-01", tz="UTC")).to_numpy()
typical = [float(np.median(np.exp(vy[recent & (bucket == b)]))) for b in range(5)]

art = {"created": datetime.now(timezone.utc).isoformat(), "train_end": str(TRAIN_END),
       "v12": {"model": model, "features": list(X.columns), "thr5": thr5, "thr2": thr2, "thr_bottom2": thr_bottom2,
               "calibration": iso, "stop_atr": 1.5, "max_positions": 3,
               "conf_size": {"iso_er": iso_er, "norm": size_norm, "scale": size_scale, "lo": 0.25, "hi": 2.0}},
       "vol": {"ridge": ridge, "features": VFEATS, "median": med, "mean": mu, "std": sd, "cuts": cuts,
               "typical_range_atr": typical,
               "labels": ["هادي جداً", "هادي", "عادي", "نشيط", "نشيط جداً"]}}
config.ROOT.joinpath("models").mkdir(exist_ok=True)
with open(config.ROOT / "models" / "live_gold.pkl", "wb") as f:
    pickle.dump(art, f)
print("saved models/live_gold.pkl; typical rest-of-day range (×daily ATR) per bucket:", np.round(typical, 2))
