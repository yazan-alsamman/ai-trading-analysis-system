"""Model 2 — EXPANSION: will gold move ≥ 2 × H1 ATR (either way) in the next 2 hours? (learning tool → rules; 2026-11-25)

DECISIONS: every 30 minutes from 02:00 to 13:00 New York (M30 closes), 2016–2025.
FEATURES (past-only, no direction): time; volatility state (ATR ratios, regime, ranges of the last 30/60/120/240 min, compression
  ratios, day range so far, Asia range); distance to the day's high/low and to the nearest v1.2 levels; trend strength (absolute);
  tick volume and spread ratios; USD news timing (minutes to the next high-impact release, events in the next 2 h).
LABEL: within the next 120 minutes (before 16:55 NY) price reaches decision close ± 2 × H1 ATR on either side.
TRADE used for statistics (direction-free, wide): buy stop at close + 0.5 A and sell stop at close − 0.5 A (one cancels the other,
  live 120 min); SL = the other order's level (risk 1 A); no TP; closed 5 min before high USD news or at 16:55 NY; Raw costs.
STEPS: walk-forward LightGBM 2019–2025 (from 2016); explanation on learning years 2016–2022 (SHAP, depth-3 tree, error profile).
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.explain import dependence, distill_tree, error_profile, shap_summary
from tsr.features import LEVEL_COLS, context_arrays, next_news_utc
from tsr.levels import build_levels, day_end_utc
from tsr.pipeline import PARAMS

RAW = INSTRUMENTS["XAUUSD"]["cost"]
cal = cal_mod.load()
bars = load_bars("XAUUSD")
idx = bars.index
lv = build_levels(bars, 25.0)
arr = context_arrays(bars, lv)
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
A = arr["atr_h1"]
N = len(bars)
year = idx.year.to_numpy()

# decision bars: the M1 bar closing each half hour 02:00–13:00 NY
dec = np.flatnonzero((mins >= 480) & (mins <= 1140) & ((mins + 1) % 30 == 0) & np.isfinite(A) & (year <= 2025))
end_i = idx.searchsorted(day_end_utc(day[dec]), side="left") - 1
dec = dec[(end_i > dec + 10)]
end_i = idx.searchsorted(day_end_utc(day[dec]), side="left") - 1
H = np.minimum(dec + 120, end_i)
hs, ls = pd.Series(h), pd.Series(l)


def rng(n):
    return (hs.rolling(n).max() - ls.rolling(n).min()).to_numpy()


r30, r60, r120, r240 = rng(30), rng(60), rng(120), rng(240)
a = A[dec]
X = pd.DataFrame({"mins": mins[dec], "dow": arr["dow"][dec], "hour": idx[dec].hour,
                  "h1_vs_d1": a / arr["atr_d1"][dec], "m1_vs_h1": arr["atr_m1"][dec] / a, "vol_regime": arr["vol_regime"][dec],
                  "rng30": r30[dec] / a, "rng60": r60[dec] / a, "rng120": r120[dec] / a, "rng240": r240[dec] / a,
                  "compress_60_240": r60[dec] / r240[dec], "compress_30_120": r30[dec] / r120[dec],
                  "day_range": (arr["day_high"][dec] - arr["day_low"][dec]) / arr["atr_d1"][dec],
                  "day_move_abs": np.abs(c[dec] - arr["day_open"][dec]) / arr["atr_d1"][dec],
                  "to_day_high": (arr["day_high"][dec] - c[dec]) / a, "to_day_low": (c[dec] - arr["day_low"][dec]) / a,
                  "trend_h1_abs": np.abs(c[dec] - arr["ema50_h1"][dec]) / a,
                  "slope_h4_abs": np.abs(arr["ema20_h4"][dec] - arr["ema20_h4_prev"][dec]) / a,
                  "tickvol_rel": arr["tickvol_rel"][dec], "spread_rel": arr["spread_rel"][dec],
                  "asia_range": (lv["ash"].to_numpy()[dec] - lv["asl"].to_numpy()[dec]) / arr["atr_d1"][dec]})
lvm = np.column_stack([lv[col].to_numpy()[dec] for col in LEVEL_COLS if not col.startswith("rnd")])
dist = (lvm - c[dec][:, None]) / a[:, None]
X["level_above"] = np.nanmin(np.where(dist > 0, dist, np.inf), 1).clip(max=5)
X["level_below"] = np.nanmin(np.where(dist < 0, -dist, np.inf), 1).clip(max=5)
ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").dt.tz_localize(None)
nt = np.sort(ev.to_numpy("datetime64[ns]"))
bt = (idx[dec] + pd.Timedelta(minutes=1)).tz_localize(None).to_numpy("datetime64[ns]")
j = np.searchsorted(nt, bt)
X["min_to_news"] = np.clip((nt[np.clip(j, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m"), 0, 1440)
X["min_since_news"] = np.clip((bt - nt[np.clip(j - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m"), 0, 1440)
X["news_next_2h"] = np.searchsorted(nt, bt + np.timedelta64(120, "m")) - j

# label: ±2 A reached within the window
y = np.zeros(len(dec), int)
for k, (i0, i1) in enumerate(zip(dec, H)):
    if i1 > i0:
        y[k] = int(h[i0 + 1:i1 + 1].max() - c[i0] >= 2 * a[k] or c[i0] - l[i0 + 1:i1 + 1].min() >= 2 * a[k])

# OCO trade value
ts = idx[dec]
fe = day_end_utc(day[dec])
nx = next_news_utc(cal, ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nx.notna() & (nx < fe)), nx)
legs = []
for sd in (1, -1):
    legs.append(pd.DataFrame({"ts": ts, "side": sd, "entry_type": "stop", "entry_price": c[dec] + sd * 0.5 * a,
                              "expiry_bars": 120, "sl": c[dec] - sd * 0.5 * a, "force_exit_ts": fe, "k": np.arange(len(dec))}))
sim = simulate(bars, pd.concat(legs, ignore_index=True), RAW)
sim = sim[sim.filled].sort_values(["k", "entry_idx", "r"]).drop_duplicates("k")
r_trade = np.full(len(dec), np.nan)
r_trade[sim.k.to_numpy()] = sim.r.to_numpy()
filled = np.isfinite(r_trade)

per = np.where(year[dec] < 2019, "learn 2016-18", np.where(year[dec] <= 2022, "OOS 2019-22", "VALID 2023-25"))
p = np.full(len(X), np.nan)
yr = year[dec]
for Y in range(2019, 2026):
    trn, te = yr < Y, yr == Y
    p[te] = LGBMClassifier(**PARAMS, random_state=0).fit(X[trn], y[trn]).predict_proba(X[te])[:, 1]
ref = np.sort(p[per == "OOS 2019-22"])
pct = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
rows = []
for pn in ("OOS 2019-22", "VALID 2023-25"):
    m = per == pn
    row = {"period": pn, "decisions": int(m.sum()), "base expansion rate": y[m].mean(), "ALL OCO avg R": np.nanmean(r_trade[m & filled])}
    for q in (5, 10, 20):
        mm = m & (pct <= q)
        row[f"top{q}%: expansion rate"] = y[mm].mean()
        row[f"top{q}%: OCO avg R"] = np.nanmean(r_trade[mm & filled])
        row[f"top{q}%: per day"] = mm.sum() / ((4 if pn.startswith("OOS") else 3) * 258)
    rows.append(row)
B = pd.DataFrame(rows)
learn = yr <= 2022
mdl = LGBMClassifier(**PARAMS, random_state=0).fit(X[learn], y[learn])
SH = shap_summary(mdl, X[learn])
top_feats = list(SH.feature.head(10))
val = np.where(filled, r_trade, 0.0)
tree_txt, _ = distill_tree(X.loc[learn, top_feats], y[learn], depth=3, value=val[learn])
oos = per == "OOS 2019-22"
EP = error_profile(X[oos].reset_index(drop=True), y[oos], p[oos], 0.10, top_feats)
DEP = {f: dependence(X[learn], y[learn], f) for f in top_feats[:5]}
out = config.DATA / "models_to_rules"
out.mkdir(exist_ok=True)
pd.concat([X, pd.DataFrame({"i": dec, "y": y, "r_oco": r_trade, "p": p, "pct": pct, "period": per})], axis=1).to_parquet(
    out / "expansion.parquet")
md = ["# Model 2 — Expansion without direction (gold; learning tool)\n", __doc__.replace("\n", "  \n"),
      "## 1. Does the model find the hours before big moves? (walk-forward)\n", B.round(3).to_markdown(index=False),
      "\n## 2. What the model learned (learning years 2016–2022)\n### Most important inputs\n", SH.round(4).to_markdown(index=False),
      "\n### Expansion rate by input (model-free, quintiles)\n"]
for f, d in DEP.items():
    md += [f"**{f}**\n", d.round(3).to_markdown(), ""]
md += ["### Distilled tree (depth 3) — candidate rules, best first (avg R = the OCO trade)\n", tree_txt,
       "\n### Error profile (OOS, top-10% scores: expanded vs did not, medians)\n", EP.round(3).to_markdown()]
(config.REPORTS / "model_expansion.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
