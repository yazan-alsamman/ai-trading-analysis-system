"""Model 1 — SECOND LEG: is a confirmed reversal the start of a real move? (learning tool → rules; 2026-11-25)

CANDIDATE: after an M5 candle makes a new 4 h high (low), the first M5 close that is ≥ 1 × H1 ATR back below (above) that
  extreme, within 48 candles, before the extreme is exceeded; decision at that close, 30 min → 21:00 after the 18:00 NY open.
TRADE (v1.2 geometry — wide stop, keep the tail): in the direction of the new move (against the old one), next M1 open,
  SL 1.5 × H1 ATR, no TP, closed 5 min before high USD news or at 16:55 NY; FxPro Raw costs.
LABEL: net R > 0 (and the net R itself for statistics).
STEPS: (1) walk-forward LightGBM 2019–2025 (training from 2016) — does the model separate good from bad second legs?
(2) EXPLAIN on learning years 2016–2022 only: SHAP, a depth-3 distilled tree, error profile → draft rules (shown to the user
before any rule test). Rules are tested later on VALID 2023–25 and once on 2026.
"""

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numba import njit

import tsr.smc as smc
from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.engine.events import Ctx, sweep
from tsr.features import LEVEL_COLS, context_arrays
from tsr.levels import day_end_utc
from tsr.pipeline import PARAMS

RAW = INSTRUMENTS["XAUUSD"]["cost"]
cal = cal_mod.load()
bars = load_bars("XAUUSD")
ctx = Ctx(bars, cal)
arr = context_arrays(bars, ctx.lv)
tf, last = ctx.tf5
last = np.clip(last, 0, None)
o, h, l, c, a5 = (tf[k].to_numpy() for k in ("open", "high", "low", "close", "atr"))
T = len(tf)
tv5 = bars.tick_volume.astype(float).resample("5min", label="left", closed="left").sum().reindex(tf.index).to_numpy()
A1 = arr["atr_h1"][last]
AD = arr["atr_d1"][last]
mins = ctx.mins[last]
year = bars.index[last].year.to_numpy()
day = ctx.day[last]
K = 48
hs, ls = pd.Series(h), pd.Series(l)
prev_hi = hs.shift(1).rolling(K).max().to_numpy()
prev_lo = ls.shift(1).rolling(K).min().to_numpy()
fut_max = hs[::-1].rolling(K, min_periods=1).max()[::-1].shift(-1).to_numpy()
fut_min = ls[::-1].rolling(K, min_periods=1).min()[::-1].shift(-1).to_numpy()
ok = (mins >= 30) & (mins < 1320) & np.isfinite(A1) & np.isfinite(a5) & np.isfinite(AD)
is_top = ok & (h > prev_hi) & ~(l < prev_lo)
is_bot = ok & (l < prev_lo) & ~(h > prev_hi)
lab_top = (h >= fut_max) & (h - fut_min >= 1.5 * A1)
lab_bot = (l <= fut_min) & (fut_max - l >= 1.5 * A1)

# ---- per-bar raw arrays (signed; oriented later)
cs = pd.Series(c)
d_close = cs.diff()
gain = d_close.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
loss = (-d_close).clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
rsi = (100 - 100 / (1 + gain / loss)).to_numpy()
ema20 = cs.ewm(span=20, adjust=False).mean().to_numpy()
body = (c - o) / a5
upw = (h - np.maximum(o, c)) / a5
low_w = (np.minimum(o, c) - l) / a5
rng = (h - l) / a5
up_run = pd.Series((c > o).astype(int)).groupby((c <= o).cumsum()).cumsum().to_numpy()
dn_run = pd.Series((c < o).astype(int)).groupby((c >= o).cumsum()).cumsum().to_numpy()
n_newhi = pd.Series((h > prev_hi).astype(int)).rolling(K).sum().to_numpy()
n_newlo = pd.Series((l < prev_lo).astype(int)).rolling(K).sum().to_numpy()
tv_rel = tv5 / pd.Series(tv5).rolling(12).mean().to_numpy()
core = [x for x in LEVEL_COLS if not x.startswith("rnd")]
lvm = np.column_stack([ctx.lv[col].to_numpy()[last] for col in core])
touch = ((lvm >= l[:, None]) & (lvm <= h[:, None])).any(1)
sw = sweep(ctx)
m1_to_tf = np.full(len(bars), -1)
m1_to_tf[last] = np.arange(T)
sw_flag = np.zeros(T, bool)
tt = m1_to_tf[sw.i.to_numpy()]
sw_flag[tt[tt >= 0]] = True
ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").dt.tz_localize(None)
nt = np.sort(ev.to_numpy("datetime64[ns]"))
bt = (tf.index + pd.Timedelta(minutes=5)).tz_localize(None).to_numpy("datetime64[ns]")
j = np.searchsorted(nt, bt)
to_news = (nt[np.clip(j, 0, len(nt) - 1)] - bt) / np.timedelta64(1, "m")
since_news = (bt - nt[np.clip(j - 1, 0, len(nt) - 1)]) / np.timedelta64(1, "m")


def features(t_ext, d, dirn):
    """Rows for extremes at t_ext, decided at candle d; dirn +1 = move into a TOP, −1 = into a BOTTOM."""
    s = dirn.astype(float)
    a1, ad = A1[d], AD[d]
    li = last[d]
    f = {}
    for k in range(12):
        q = d - k
        f[f"body_{k}"] = s * body[q]
        f[f"wick_with_{k}"] = np.where(s > 0, upw[q], low_w[q])      # wick on the side of the move (rejection)
        f[f"wick_against_{k}"] = np.where(s > 0, low_w[q], upw[q])
        f[f"range_{k}"] = rng[q]
    ext = np.where(s > 0, h[t_ext], l[t_ext])
    f["pullback_from_ext"] = s * (ext - c[d]) / a1
    f["ext_vs_ema20_m5"] = s * (ext - ema20[t_ext]) / a1
    f["close_vs_ema50_h1"] = s * (c[d] - arr["ema50_h1"][li]) / a1
    f["close_vs_day_open"] = s * (c[d] - arr["day_open"][li]) / ad
    for n in (12, 48, 96):
        f[f"move_{n}"] = s * (c[d] - c[np.maximum(d - n, 0)]) / a1
    f["run_len"] = np.where(s > 0, up_run[t_ext], dn_run[t_ext])
    f["n_new_ext_4h"] = np.where(s > 0, n_newhi[t_ext], n_newlo[t_ext])
    f["rsi_now"] = 50 + s * (rsi[d] - 50)
    f["rsi_ext"] = 50 + s * (rsi[t_ext] - 50)
    prev = np.array([max(0, x - K) for x in t_ext])
    peak_rsi = np.array([(rsi[a:b].max() if dd > 0 else 100 - rsi[a:b].min()) if b > a else np.nan
                         for a, b, dd in zip(prev, t_ext - 3, s)])
    f["rsi_divergence"] = f["rsi_ext"] - peak_rsi
    f["vol_regime"] = arr["vol_regime"][li]
    f["h1_vs_d1"] = a1 / ad
    f["m5_vs_h1"] = a5[d] / a1
    f["range_12"] = (hs.rolling(12).max().to_numpy()[d] - ls.rolling(12).min().to_numpy()[d]) / a1
    f["hour"] = bars.index[li].hour
    f["mins"] = mins[d]
    f["dow"] = arr["dow"][li]
    f["slope_h4"] = s * (arr["ema20_h4"][li] - arr["ema20_h4_prev"][li]) / a1
    pdh, pdl = arr["pdh"][li], arr["pdl"][li]
    pos = (c[d] - pdl) / np.maximum(pdh - pdl, 1e-9)
    f["pos_prev_day"] = np.where(s > 0, pos, 1 - pos)
    dist = np.abs(lvm[t_ext] - ext[:, None]) / a1[:, None]
    f["dist_nearest_level"] = np.nanmin(np.where(np.isfinite(dist), dist, np.inf), axis=1).clip(max=5)
    f["level_touched_at_ext"] = touch[t_ext].astype(int)
    f["sweep_at_ext"] = sw_flag[t_ext].astype(int)
    f["tickvol_rel"] = tv_rel[d]
    f["tickvol_rel_ext"] = tv_rel[t_ext]
    f["min_to_news"] = np.clip(to_news[d], 0, 1440)
    f["min_since_news"] = np.clip(since_news[d], 0, 1440)
    f["k"] = d - t_ext
    return pd.DataFrame(f)


from lightgbm import LGBMClassifier  # noqa: E402

from tsr.engine.label import template_a  # noqa: E402
from tsr.explain import dependence, distill_tree, error_profile, shap_summary  # noqa: E402

rows = []
for t in np.r_[np.flatnonzero(is_top), np.flatnonzero(is_bot)]:
    s = 1 if is_top[t] else -1
    a = A1[t]
    if t < 120 or t + K + 1 >= T or year[t] > 2025:
        continue
    ext = h[t] if s > 0 else l[t]
    for j in range(t + 1, t + K + 1):
        if (s > 0 and h[j] > ext) or (s < 0 and l[j] < ext):
            break
        if s * (ext - c[j]) >= 1.0 * a:
            if 30 <= mins[j] < 1260 and day[j] == day[t]:
                rows.append((t, j, s))
            break
C = pd.DataFrame(rows, columns=["t_ext", "d", "dirn"]).drop_duplicates("d")
X = features(C.t_ext.to_numpy(), C.d.to_numpy(), C.dirn.to_numpy())
i_m1 = last[C.d.to_numpy()]
tr = template_a(bars, cal, RAW, i_m1, -C.dirn.to_numpy(), ctx.atr_h1, ctx.day)
ok = tr.filled.to_numpy()
C, X, tr = C[ok].reset_index(drop=True), X[ok].reset_index(drop=True), tr[ok].reset_index(drop=True)
y = (tr.r > 0).astype(int).to_numpy()
r = tr.r.to_numpy()
yr = year[C.d.to_numpy()]
per = np.where(yr < 2019, "learn 2016-18", np.where(yr <= 2022, "OOS 2019-22", "VALID 2023-25"))
p = np.full(len(X), np.nan)
for Y in range(2019, 2026):
    trn, te = yr < Y, yr == Y
    p[te] = LGBMClassifier(**PARAMS, random_state=0).fit(X[trn], y[trn]).predict_proba(X[te])[:, 1]
ref = np.sort(p[per == "OOS 2019-22"])
pct = 100 * (1 - np.searchsorted(ref, p, side="right") / len(ref))
band_rows = []
for pn in ("OOS 2019-22", "VALID 2023-25"):
    m = per == pn
    band_rows.append({"period": pn, "candidates": int(m.sum()), "per_day": m.sum() / ((4 if pn.startswith("OOS") else 3) * 258),
                      "ALL avg R (raw rule)": r[m].mean(), "win ALL": y[m].mean(),
                      **{f"top{q}% avg R": r[m & (pct <= q)].mean() for q in (5, 10, 20, 50)},
                      "bottom 50% avg R": r[m & (pct > 50)].mean()})
B = pd.DataFrame(band_rows)
learn = yr <= 2022
mdl = LGBMClassifier(**PARAMS, random_state=0).fit(X[learn], y[learn])
SH = shap_summary(mdl, X[learn])
top_feats = list(SH.feature.head(10))
tree_txt, tree_tab = distill_tree(X.loc[learn, top_feats], y[learn], depth=3, value=r[learn])
oos = per == "OOS 2019-22"
EP = error_profile(X[oos].reset_index(drop=True), y[oos], p[oos], 0.10, top_feats)
DEP = {f: dependence(X[learn], r[learn], f) for f in top_feats[:5]}
out = config.DATA / "models_to_rules"
out.mkdir(exist_ok=True)
pd.concat([C, X, pd.DataFrame({"r": r, "y": y, "p": p, "pct": pct, "period": per})], axis=1).to_parquet(out / "second_leg.parquet")
md = ["# Model 1 — Second leg (gold M5; learning tool)\n", __doc__.replace("\n", "  \n"),
      "## 1. Does the model separate good second legs from bad ones? (walk-forward, net R per trade)\n",
      B.round(3).to_markdown(index=False),
      "\n## 2. What the model learned (learning years 2016–2022)\n### Most important inputs\n", SH.round(4).to_markdown(index=False),
      "\n### Outcome by input (model-free, avg net R per quintile)\n"]
for f, d in DEP.items():
    md += [f"**{f}**\n", d.round(3).to_markdown(), ""]
md += ["### Distilled tree (depth 3) — candidate rules, best first\n", tree_txt,
       "\n### Error profile (OOS 2019–22, top-10% scores: winners vs losers, medians)\n", EP.round(3).to_markdown()]
(config.REPORTS / "model_second_leg.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
