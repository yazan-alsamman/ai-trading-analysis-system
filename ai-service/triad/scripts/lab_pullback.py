"""Pullback lab, LAB stage (docs/PULLBACK_LAB.md). Gold, 2016–2020 ONLY (file cut at 2021-01-01).

1. Impulses (≥ 2 H1 ATR within ≤ 120 min to a new 120-min extreme) and their pullbacks (start at a 20% retrace).
2. How deep pullbacks go before a RETEST of the extreme; P(retest | the pullback reached depth f) vs the random-walk 1 − f.
3. End-of-pullback signs at the 50% point (and a 'resumption trigger' entry) by feature quintile; model as teacher (2016–18 → 2019–20).
4. Net R with FxPro Raw costs: limit at depth f, TP = extreme − 0.05 A, SL = origin − 0.05 A, out 16:55 NY.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from numba import njit

from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.explain import shap_summary
from tsr.features import LEVEL_COLS, context_arrays
from tsr.levels import build_levels, day_end_utc
from tsr.pipeline import PARAMS

RAW = INSTRUMENTS["XAUUSD"]["cost"]
bars = load_bars("XAUUSD", end="2021-01-01")
lv = build_levels(bars, 25.0)
a = context_arrays(bars, lv)
idx = bars.index
o, h, l, c = a["open"], a["high"], a["low"], a["close"]
A, mins = a["atr_h1"], a["mins"]
day = lv["day"].to_numpy()
dnum = (pd.DatetimeIndex(day) - pd.Timestamp("2000-01-01")).days.to_numpy()
end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(day)), side="left") - 1).astype(np.int64)
FS = np.array([0.3, 0.4, 0.5, 0.6, 0.7])
T, K, RMIN = 120, 2.0, 0.2


@njit(cache=True)
def scan(h, l, A, mins, dnum, end_i, T, K, RMIN, FS):
    n = len(h)
    rec = []
    state = 0
    H0 = 0.0; L0 = 0.0; tH = 0; tL = 0; d0 = -1
    i = T
    while i < n:
        if not np.isfinite(A[i]) or mins[i] < 30 or mins[i] > 1290:
            state = 0; i += 1; continue
        if state == 1 and dnum[i] != d0:
            state = 0
        if state == 0:
            lo = l[i - T]; tl = i - T; hi = h[i - T]
            for k in range(i - T, i + 1):
                if l[k] < lo:
                    lo = l[k]; tl = k
                if h[k] > hi:
                    hi = h[k]
            if h[i] >= hi and h[i] - lo >= K * A[i] and tl < i:
                state = 1; H0 = h[i]; tH = i; L0 = lo; tL = tl; d0 = dnum[i]
            i += 1; continue
        # state 1: impulse running
        if h[i] > H0:
            H0 = h[i]; tH = i
            i += 1; continue
        leg = H0 - L0
        if H0 - l[i] >= RMIN * leg:
            jf = np.full(len(FS), -1)
            dmax = 0.0; out = -1; tout = -1
            j = i
            while j <= end_i[i]:
                if l[j] <= L0:
                    dmax = 1.0; out = 0; tout = j
                    for q in range(len(FS)):
                        if jf[q] < 0:
                            jf[q] = j
                    break
                dep = (H0 - l[j]) / leg
                if dep > dmax:
                    dmax = dep
                for q in range(len(FS)):
                    if jf[q] < 0 and dep >= FS[q]:
                        jf[q] = j
                if j > i and h[j] >= H0:
                    out = 1; tout = j; break
                j += 1
            rec.append((tL, tH, i, H0, L0, A[tH], dmax, out, tout, jf[0], jf[1], jf[2], jf[3], jf[4]))
            state = 0
            i = max(j, i) + 1
            continue
        i += 1
    return rec


rows = []
for side in (1, -1):
    hh, ll = (h, l) if side > 0 else (-l, -h)
    R = scan(hh, ll, A, mins, dnum, end_i, T, K, RMIN, FS)
    df = pd.DataFrame(R, columns=["tL", "tH", "tpb", "H0", "L0", "A", "dmax", "out", "tout"] + [f"j{int(f * 100)}" for f in FS])
    if side < 0:
        df["H0"], df["L0"] = -df.H0, -df.L0
    df["side"] = side
    rows.append(df)
I = pd.concat(rows, ignore_index=True).sort_values("tpb").reset_index(drop=True)
I["leg_A"] = (I.H0 - I.L0).abs() / I.A
I["year"] = idx[I.tpb.to_numpy()].year
I["day"] = day[I.tpb.to_numpy()]
md = [__doc__.replace("\n", "  \n"), f"Impulses with a pullback: {len(I):,} ({len(I) / len(np.unique(day)):.2f}/day), "
      f"median leg {I.leg_A.median():.2f} A. Outcomes: retest {np.mean(I.out == 1):.1%}, fail (origin broken) {np.mean(I.out == 0):.1%}, "
      f"none by 16:55 {np.mean(I.out == -1):.1%}.\n"]

# ---------------------------------------------------------------- 2. depth
ret = I[I.out == 1]
md += ["## 1. How deep do pullbacks go before the retest? (impulses that DID retest)\n",
       pd.cut(ret.dmax, [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]).value_counts(normalize=True).sort_index().round(3).to_frame("share").to_markdown()]
cond = []
for f in FS:
    reached = I[I.dmax >= f]
    res = reached[reached.out >= 0]
    cond.append({"pullback reached": f"{f:.0%}", "n": len(reached), "P(retest before origin)": (res.out == 1).mean(),
                 "random walk 1 − f": 1 - f, "edge": (res.out == 1).mean() - (1 - f), "none by 16:55": (reached.out == -1).mean()})
md += ["\n## 2. Once the pullback has reached depth f: P(retest the extreme before breaking the origin) vs random walk\n",
       pd.DataFrame(cond).round(3).to_markdown(index=False)]

# ---------------------------------------------------------------- 3. features at the 50% point
E = I[(I.j50 >= 0)].copy()
E = E[(E.out >= 0) & (E.j50 < E.tout)].reset_index(drop=True)          # still open when the 50% point is hit
j = E.j50.to_numpy()
s = E.side.to_numpy().astype(float)
tL, tH = E.tL.to_numpy(), E.tH.to_numpy()
leg = (E.H0 - E.L0).abs().to_numpy()
absd = np.abs(np.diff(c, prepend=c[0]))
cum = np.cumsum(absd)
tv = bars.tick_volume.to_numpy("float64")
cumv = np.cumsum(tv)
LVm = np.column_stack([a[k] for k in LEVEL_COLS])
entry = E.H0.to_numpy() - s * 0.5 * leg
lvl_d = np.abs(LVm[j] - entry[:, None]) / E.A.to_numpy()[:, None]
pre_hi = np.array([(h[max(t - 240, 0):t].max() if s_ > 0 else l[max(t - 240, 0):t].min()) for t, s_ in zip(tL, s)])
Fe = pd.DataFrame({
    "leg_A": E.leg_A, "impulse_min": tH - tL, "impulse_eff": leg / np.maximum(cum[tH] - cum[tL], 1e-9),
    "pullback_min": j - tH, "speed_ratio": ((tH - tL) / np.maximum(j - tH, 1)),          # >1: pullback faster than the impulse
    "pullback_eff": 0.5 * leg / np.maximum(cum[j] - cum[tH], 1e-9),
    "vol_ratio": ((cumv[j] - cumv[tH]) / np.maximum(j - tH, 1)) / ((cumv[tH] - cumv[tL]) / np.maximum(tH - tL, 1)),
    "near_level": np.nanmin(lvl_d, 1).clip(max=5),
    "old_extreme_dist": np.abs(entry - pre_hi) / E.A.to_numpy(),                           # the pre-impulse high / low
    "trend_h1": s * (c[j] - a["ema50_h1"][j]) / A[j], "slope_h4": s * (a["ema20_h4"][j] - a["ema20_h4_prev"][j]) / A[j],
    "day_move": s * (c[j] - a["day_open"][j]) / a["atr_d1"][j], "mins": mins[j], "vol_regime": a["vol_regime"][j],
    "side": s})
E = pd.concat([E, Fe.drop(columns=["leg_A", "side"])], axis=1)
E["win"] = (E.out == 1).astype(int)
E["edge"] = E.win - 0.5
qt = []
for f in Fe.columns:
    q = pd.qcut(E[f].rank(method="first"), 5, labels=False)
    g = E.groupby(q).agg(lo=(f, "min"), hi=(f, "max"), n=("edge", "size"), edge=("edge", "mean"))
    for k, r in g.iterrows():
        qt.append({"feature": f, "bin": f"Q{k + 1} [{r.lo:.2f}, {r.hi:.2f}]", "n": int(r.n), "edge": r.edge})
Q = pd.DataFrame(qt)
spread = Q.groupby("feature").edge.agg(lambda x: x.max() - x.min()).sort_values(ascending=False)
md += [f"\n## 3. At the 50% point ({len(E):,} cases, random walk = 50%): edge by feature quintile\n",
       spread.round(3).to_frame("max−min edge").to_markdown()]
for f in spread.index[:7]:
    md += [f"\n**{f}**\n", Q[Q.feature == f][["bin", "n", "edge"]].round(3).to_markdown(index=False)]
tr_, te_ = (E.year <= 2018).to_numpy(), (E.year >= 2019).to_numpy()
mdl = LGBMClassifier(**{**PARAMS, "min_child_samples": 100}).fit(E.loc[tr_, Fe.columns], E.win[tr_])
p = mdl.predict_proba(E.loc[te_, Fe.columns])[:, 1]
mres = []
for qq in (50, 25, 10):
    m = p >= np.percentile(p, 100 - qq)
    mres.append({"top %": qq, "n": int(m.sum()), "P(retest)": E[te_].win.to_numpy()[m].mean(), "edge vs 50%": E[te_].win.to_numpy()[m].mean() - 0.5})
md += ["\n### Model as teacher (train 2016–18, score 2019–20)\n", pd.DataFrame(mres).round(3).to_markdown(index=False),
       "\n", shap_summary(mdl, E.loc[tr_, Fe.columns], top=8).round(4).to_markdown(index=False)]


# ---------------------------------------------------------------- 4. net R (limit at depth f)
def net(df, f):
    df = df[df[f"j{int(f * 100)}"] >= 0]
    s_ = df.side.to_numpy()
    leg_ = (df.H0 - df.L0).abs().to_numpy()
    ent = df.H0.to_numpy() - s_ * f * leg_
    o_ = pd.DataFrame({"ts": idx[df.tpb.to_numpy()], "side": s_, "entry_type": "limit", "entry_price": ent,
                       "expiry_bars": (end_i[df.tpb.to_numpy()] - df.tpb.to_numpy()).clip(min=1),
                       "sl": df.L0.to_numpy() - s_ * 0.05 * df.A.to_numpy(), "tp": df.H0.to_numpy() - s_ * 0.05 * df.A.to_numpy(),
                       "force_exit_ts": day_end_utc(pd.DatetimeIndex(df.day))})
    t = simulate(bars, o_, RAW)
    r = t.r[t.filled]
    return {"depth f": f"{f:.0%}", "trades": len(r), "per day": len(r) / len(np.unique(day)), "win": (r > 0).mean(), "avg net R": r.mean(),
            "t": r.mean() / (r.std() / np.sqrt(len(r))), "avg gross R": t.r_gross[t.filled].mean()}


md += ["\n## 4. Limit entry at depth f, TP = extreme, SL = origin, with FxPro Raw costs (LAB years)\n",
       pd.DataFrame([net(I, f) for f in FS]).round(3).to_markdown(index=False)]
out = config.DATA / "lab"
out.mkdir(exist_ok=True)
E.to_parquet(out / "pullback_lab_50.parquet")
I.to_parquet(out / "pullback_lab_impulses.parquet")
(config.REPORTS / "lab_pullback.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
