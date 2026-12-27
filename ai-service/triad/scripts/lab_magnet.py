"""Pattern lab, LAB stage (docs/PATTERN_LAB.md): which approach patterns predict that gold travels to the next level?
LAB years 2016–2020 ONLY (the file is cut at 2021-01-01; CONFIRM and TEST years are not loaded).

Candidates: every 5 min (bar closing on :x4/:x9), 02:00–15:00 NY; for each direction the nearest v1.2 level 0.5–2.5 H1 ATR away.
Trade toward it: TP = level − 0.05 A, SL at s = the same distance (SYM) or s = 1 A (ONE); out 16:55 NY; same bar = SL (strict).
Baseline (random walk): P(TP first) = s ÷ (tp_dist + s). EDGE = P(TP first) − baseline, per event.
Outputs: data/lab/magnet_lab.parquet; reports/lab_magnet.md (overall, by feature quintile, model-as-teacher within the LAB).
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numba import njit

from tsr import config
from tsr.data import load_bars
from tsr.explain import shap_summary
from tsr.features import LEVEL_COLS, context_arrays
from tsr.levels import build_levels, day_end_utc
from tsr.pipeline import PARAMS

bars = load_bars("XAUUSD", end="2021-01-01")
lv = build_levels(bars, 25.0)
a = context_arrays(bars, lv)
idx = bars.index
ny = idx.tz_convert("America/New_York")
tod = np.asarray(ny.hour * 60 + ny.minute)
o, h, l, c = a["open"], a["high"], a["low"], a["close"]
A, D1 = a["atr_h1"], a["atr_d1"]
day = lv["day"].to_numpy()
end_i = idx.searchsorted(day_end_utc(pd.DatetimeIndex(day)), side="left") - 1

cand = np.flatnonzero((tod >= 120) & (tod <= 900) & (tod % 5 == 4) & np.isfinite(A) & np.isfinite(D1))
LV = np.column_stack([a[k] for k in LEVEL_COLS])
GRP = np.array([0, 0, 1, 1, 2, 2, 3, 3, 4, 4])            # PD PW ASIA H4 ROUND
rows = []
for side in (1, -1):
    dist = (LV[cand] - c[cand][:, None]) * side
    dist[~(dist > 0)] = np.inf
    j = np.argmin(dist, 1)
    d = dist[np.arange(len(cand)), j]
    ok = np.isfinite(d) & (d >= 0.5 * A[cand]) & (d <= 2.5 * A[cand])
    rows.append(pd.DataFrame({"i": cand[ok], "side": side, "level": LV[cand[ok], j[ok]], "grp": GRP[j[ok]], "d": d[ok]}))
E = pd.concat(rows, ignore_index=True).sort_values(["i", "side"]).reset_index(drop=True)
i, s = E.i.to_numpy(), E.side.to_numpy().astype(float)
Ai = A[i]
E["d_atr"] = E.d / Ai
tp_d = E.d.to_numpy() - 0.05 * Ai


@njit(cache=True)
def first_pass(i_arr, side, tp_d, sl_d, end_i, h, l, c):
    out = np.full(len(i_arr), -1, np.int8)
    for k in range(len(i_arr)):
        i0 = i_arr[k]
        e = c[i0]
        tp = e + side[k] * tp_d[k]
        sl = e - side[k] * sl_d[k]
        for j in range(i0 + 1, end_i[i0] + 1):
            if side[k] > 0:
                if l[j] <= sl:
                    out[k] = 0; break
                if h[j] >= tp:
                    out[k] = 1; break
            else:
                if h[j] >= sl:
                    out[k] = 0; break
                if l[j] <= tp:
                    out[k] = 1; break
    return out


for name, sl_d in (("SYM", E.d.to_numpy()), ("ONE", Ai)):
    res = first_pass(i, s, tp_d, sl_d, end_i, h, l, c)
    E[f"hit_{name}"] = np.where(res >= 0, res.astype(float), np.nan)
    E[f"base_{name}"] = sl_d / (tp_d + sl_d)
    E[f"edge_{name}"] = E[f"hit_{name}"] - E[f"base_{name}"]


# ---------------------------------------------------------------- approach-pattern features (oriented toward the level)
def lag(x, n):
    return np.r_[np.full(n, np.nan), x[:-n]]


cs = pd.Series(c)
absd = cs.diff().abs()
hs, ls = pd.Series(h), pd.Series(l)
F = {}
for n in (15, 60, 240):
    F[f"mom_{n}"] = s * (c[i] - lag(c, n)[i]) / Ai
F["eff_60"] = (s * (c[i] - lag(c, 60)[i])) / np.maximum(absd.rolling(60).sum().to_numpy()[i], 1e-9)
F["eff_15"] = (s * (c[i] - lag(c, 15)[i])) / np.maximum(absd.rolling(15).sum().to_numpy()[i], 1e-9)
hi60, lo60 = hs.rolling(60).max().to_numpy(), ls.rolling(60).min().to_numpy()
F["pullback_60"] = np.where(s > 0, hi60[i] - c[i], c[i] - lo60[i]) / Ai           # distance back from the 60-min extreme
F["coil_15_60"] = (hs.rolling(15).max() - ls.rolling(15).min()).to_numpy()[i] / np.maximum((hi60 - lo60)[i], 1e-9)
body = (pd.Series(c) - pd.Series(o)).abs()
F["candle_growth"] = body.rolling(15).mean().to_numpy()[i] / np.maximum(body.rolling(60).mean().to_numpy()[i], 1e-9)
tv = pd.Series(bars.tick_volume.to_numpy("float64"))
F["tv_15_60"] = tv.rolling(15).mean().to_numpy()[i] / np.maximum(tv.rolling(60).mean().to_numpy()[i], 1e-9)
m5l = ls.rolling(5).min().to_numpy(); m5h = hs.rolling(5).max().to_numpy()
hl_steps = np.zeros(len(i))
for k in range(1, 7):                                       # higher 5-min lows toward an upper level (lower highs toward a lower one)
    hl_steps += np.where(s > 0, m5l[i - 5 * (k - 1)] > m5l[i - 5 * k], m5h[i - 5 * (k - 1)] < m5h[i - 5 * k])
F["stair_steps_30m"] = hl_steps
F["day_move"] = s * (c[i] - a["day_open"][i]) / D1[i]
F["day_range"] = (a["day_high"][i] - a["day_low"][i]) / D1[i]
F["at_day_extreme"] = np.where(s > 0, a["day_high"][i] - c[i], c[i] - a["day_low"][i]) / Ai
F["level_touched_today"] = np.where(s > 0, a["day_high"][i] >= E.level.to_numpy(), a["day_low"][i] <= E.level.to_numpy()).astype(int)
F["trend_h1"] = s * (c[i] - a["ema50_h1"][i]) / Ai
F["slope_h4"] = s * (a["ema20_h4"][i] - a["ema20_h4_prev"][i]) / Ai
F["vol_regime"] = a["vol_regime"][i]
F["h1_vs_d1"] = Ai / D1[i]
F["tod"] = tod[i]
F["dow"] = a["dow"][i]
F["d_atr"] = E.d_atr.to_numpy()
F["grp"] = E.grp.to_numpy()
F["side"] = E.side.to_numpy()
X = pd.DataFrame(F)
E = pd.concat([E, X.drop(columns=["d_atr", "grp", "side"])], axis=1)
E["year"] = idx[i].year
E["day"] = day[i]
out = config.DATA / "lab"
out.mkdir(exist_ok=True)
E.to_parquet(out / "magnet_lab.parquet")

# ---------------------------------------------------------------- 1. overall
md = [__doc__.replace("\n", "  \n"), f"Candidates: {len(E):,} ({len(E) / E.day.nunique():.0f}/day), 2016–2020.\n"]
ov = []
for nm in ("SYM", "ONE"):
    e = E.dropna(subset=[f"hit_{nm}"])
    for y, g in list(e.groupby("year")) + [("ALL", e)]:
        ov.append({"stop": nm, "year": y, "n": len(g), "P(reach level)": g[f"hit_{nm}"].mean(), "random-walk P": g[f"base_{nm}"].mean(),
                   "edge": g[f"edge_{nm}"].mean()})
md += ["## 1. Does price reach the next level more often than a random walk? (gross, no costs)\n", pd.DataFrame(ov).round(4).to_markdown(index=False)]

# ---------------------------------------------------------------- 2. edge by feature quintile (SYM)
e = E.dropna(subset=["hit_SYM"])
qt = []
for f in X.columns:
    if f in ("grp", "side", "dow", "level_touched_today", "stair_steps_30m"):
        g = e.groupby(f).edge_SYM.agg(["size", "mean"])
        for k, r in g.iterrows():
            qt.append({"feature": f, "bin": str(k), "n": int(r["size"]), "edge": r["mean"]})
        continue
    q = pd.qcut(e[f].rank(method="first"), 5, labels=False)
    g = e.groupby(q).agg(lo=(f, "min"), hi=(f, "max"), n=("edge_SYM", "size"), edge=("edge_SYM", "mean"))
    for k, r in g.iterrows():
        qt.append({"feature": f, "bin": f"Q{k + 1} [{r.lo:.2f}, {r.hi:.2f}]", "n": int(r.n), "edge": r.edge})
Q = pd.DataFrame(qt)
spread = Q.groupby("feature").edge.agg(lambda x: x.max() - x.min()).sort_values(ascending=False)
md += ["\n## 2. Edge (P − random walk, SYM stop) by feature bin — features sorted by how much they separate\n",
       spread.round(4).to_frame("max−min edge across bins").to_markdown()]
for f in spread.index[:10]:
    md += [f"\n**{f}**\n", Q[Q.feature == f][["bin", "n", "edge"]].round(4).to_markdown(index=False)]

# ---------------------------------------------------------------- 3. model as teacher inside the LAB (train 2016–18, test 2019–20)
yb = e.hit_SYM.to_numpy().astype(int)
Xe = e[X.columns]
tr, te = (e.year <= 2018).to_numpy(), (e.year >= 2019).to_numpy()
mdl = LGBMClassifier(**PARAMS).fit(Xe[tr], yb[tr])
pte = mdl.predict_proba(Xe[te])[:, 1]
res = []
for q in (50, 20, 10, 5, 2):
    thr = np.percentile(pte, 100 - q)
    m = pte >= thr
    g = e[te][m]
    res.append({"top %": q, "n": int(m.sum()), "P(reach)": g.hit_SYM.mean(), "random-walk P": g.base_SYM.mean(),
                "edge": g.edge_SYM.mean(), "per day": m.sum() / e[te].day.nunique()})
md += ["\n## 3. Model as teacher (trained 2016–18, scored 2019–20, all inside the LAB)\n", pd.DataFrame(res).round(4).to_markdown(index=False),
       "\n### What it looks at\n", shap_summary(mdl, Xe[tr], top=12).round(4).to_markdown(index=False)]
(config.REPORTS / "lab_magnet.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
