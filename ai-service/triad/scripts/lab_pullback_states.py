"""Pullback lab, LAB stage 4 — "when is the pullback ending?" (user 2026-11-27). Gold 2016–2020 ONLY.

STATES: every 5 minutes inside every pullback (impulses of lab_pullback.py), from the 20% point until the pullback resolves
(extreme retested, origin broken or 16:55), while the pullback depth is 20–80%.
TRADE from a state (long shown): market at the next open; stop = the pullback's low so far − 0.1 A (at least 0.25 A from the
entry); target 2R; out 16:55 NY; FxPro Raw costs.  (1.5R / 3R and 'retest the extreme first' shown as information.)
FEATURES at the state (oriented to the impulse): weakening (minutes since the pullback low, last-15-min move vs the pullback's average
15-min move, range contraction, tick volume vs the pullback / the impulse), shape (lower-wick share of the last 3 bars, engulfing
close, break of the high of the last 5 / 15 / 30 min, higher lows on M5), levels (distance from the low to the nearest strong level,
low touched a level), depth now / max, bounce from the low, the impulse (size, minutes, straightness), context (H1 trend, H4 slope,
day move, vol regime, clock).
ANALYSIS: net R by feature quintile on 2016–18; LightGBM trained on 2016–18, scored on 2019–20 → first signal per pullback at
top 10 / 5 / 2%; SHAP + a depth-3 tree → candidate rules, checked on 2019–20. Everything stays inside the LAB.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from numba import njit

from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.explain import distill_tree, shap_summary
from tsr.features import LEVEL_COLS, context_arrays
from tsr.levels import build_levels, day_end_utc
from tsr.pipeline import PARAMS

RAW = INSTRUMENTS["XAUUSD"]["cost"]
bars = load_bars("XAUUSD", end="2021-01-01")
lv = build_levels(bars, 25.0)
a = context_arrays(bars, lv)
idx = bars.index
o, h, l, c = a["open"], a["high"], a["low"], a["close"]
A1 = a["atr_h1"]
day = lv["day"].to_numpy()
end_i = (idx.searchsorted(day_end_utc(pd.DatetimeIndex(day)), side="left") - 1).astype(np.int64)
I = pd.read_parquet(config.DATA / "lab" / "pullback_lab_impulses.parquet").reset_index(drop=True)


@njit(cache=True)
def states(tpb, tH, H0, L0, side, tout, h, l, c, end_i, step):
    out = []
    for k in range(len(tpb)):
        s = side[k]
        leg = (H0[k] - L0[k]) * s
        stop_at = tout[k] if tout[k] >= 0 else end_i[tpb[k]]
        low = 1e18; tlow = tpb[k]
        for j in range(tH[k] + 1, stop_at):
            lj = l[j] if s > 0 else -h[j]
            if lj < low:
                low = lj; tlow = j
            if j < tpb[k] or (j - tpb[k]) % step != 0:
                continue
            lowp = low if s > 0 else -low
            depth = (H0[k] - lowp) * s / leg
            dnow = (H0[k] - c[j]) * s / leg
            if 0.2 <= dnow <= 0.8:
                out.append((k, j, lowp, tlow, depth, dnow))
    return out


S = pd.DataFrame(states(I.tpb.to_numpy().astype(np.int64), I.tH.to_numpy().astype(np.int64), I.H0.to_numpy(), I.L0.to_numpy(),
                        I.side.to_numpy().astype(np.int64), I.tout.to_numpy().astype(np.int64), h, l, c, end_i, 5),
                 columns=["k", "j", "plow", "tlow", "depth_max", "depth_now"])
S = S[S.j + 1 < len(c)].reset_index(drop=True)
k, j = S.k.to_numpy(), S.j.to_numpy()
s = I.side.to_numpy()[k].astype(float)
A = A1[j]
tH, tL, tpb = I.tH.to_numpy()[k], I.tL.to_numpy()[k], I.tpb.to_numpy()[k]
leg = (I.H0 - I.L0).abs().to_numpy()[k]
cs = pd.Series(c)
absd = cs.diff().abs().fillna(0).to_numpy()
cum = np.cumsum(absd)
tv = bars.tick_volume.to_numpy("float64")
cumv = np.cumsum(tv)
rng15 = (pd.Series(h).rolling(15).max() - pd.Series(l).rolling(15).min()).to_numpy()
rng60 = (pd.Series(h).rolling(60).max() - pd.Series(l).rolling(60).min()).to_numpy()


def lagc(n):
    return np.r_[np.full(n, np.nan), c[:-n]]


hi = {n: (pd.Series(h).rolling(n).max().shift(1)).to_numpy() for n in (5, 15, 30)}
lo = {n: (pd.Series(l).rolling(n).min().shift(1)).to_numpy() for n in (5, 15, 30)}
pb_min = np.maximum(j - tH, 1)
pb_move = s * (c[j] - h[tH] if True else 0)
rngb = np.maximum(h - l, 1e-9)
lw3L = pd.Series((np.minimum(o, c) - l) / rngb).rolling(3).mean().to_numpy()
lw3S = pd.Series((h - np.maximum(o, c)) / rngb).rolling(3).mean().to_numpy()
m5_low = pd.Series(l).rolling(5).min().to_numpy(); m5_high = pd.Series(h).rolling(5).max().to_numpy()
hl = np.zeros(len(j))
for q in range(1, 4):
    hl += np.where(s > 0, m5_low[j - 5 * (q - 1)] > m5_low[j - 5 * q], m5_high[j - 5 * (q - 1)] < m5_high[j - 5 * q])
LVm = np.column_stack([a[col][j] for col in LEVEL_COLS])
lvl_d = np.abs(LVm - S.plow.to_numpy()[:, None]) / A[:, None]
F = pd.DataFrame({
    "mins_since_low": j - S.tlow.to_numpy(), "pullback_min": j - tH, "depth_now": S.depth_now, "depth_max": S.depth_max,
    "bounce_A": s * (c[j] - S.plow.to_numpy()) / A,
    "last15_vs_avg": (s * (c[j] - lagc(15)[j])) / np.maximum(s * (c[j] - c[tH]) / pb_min * 15, 1e-9) * -1,
    "range15_60": rng15[j] / np.maximum(rng60[j], 1e-9),
    "tv_pb_vs_imp": ((cumv[j] - cumv[tH]) / pb_min) / np.maximum((cumv[tH] - cumv[tL]) / np.maximum(tH - tL, 1), 1e-9),
    "tv_last15_vs_pb": ((cumv[j] - cumv[j - 15]) / 15) / np.maximum((cumv[j] - cumv[tH]) / pb_min, 1e-9),
    "lowerwick3": np.where(s > 0, lw3L[j], lw3S[j]), "engulf": (np.where(s > 0, c[j] > h[j - 1], c[j] < l[j - 1])).astype(int),
    "brk5": (np.where(s > 0, c[j] > hi[5][j], c[j] < lo[5][j])).astype(int),
    "brk15": (np.where(s > 0, c[j] > hi[15][j], c[j] < lo[15][j])).astype(int),
    "brk30": (np.where(s > 0, c[j] > hi[30][j], c[j] < lo[30][j])).astype(int),
    "higher_lows_m5": hl, "low_near_level": np.nanmin(lvl_d, 1).clip(max=5),
    "leg_A": leg / A, "impulse_min": tH - tL, "impulse_eff": leg / np.maximum(cum[tH] - cum[tL], 1e-9),
    "trend_h1": s * (c[j] - a["ema50_h1"][j]) / A, "slope_h4": s * (a["ema20_h4"][j] - a["ema20_h4_prev"][j]) / A,
    "day_move": s * (c[j] - a["day_open"][j]) / a["atr_d1"][j], "vol_regime": a["vol_regime"][j], "mins": a["mins"][j], "side": s})
F["touched_level"] = (F.low_near_level <= 0.1).astype(int)

# trades from every state
e_ref = c[j]
sl = S.plow.to_numpy() - s * 0.1 * A
sl = np.where(s * (e_ref - sl) < 0.25 * A, e_ref - s * 0.25 * A, sl)
risk = s * (e_ref - sl)
fe = day_end_utc(pd.DatetimeIndex(day[j]))
res = {}
for tr in (2.0, 1.5, 3.0):
    t = simulate(bars, pd.DataFrame({"ts": idx[j], "side": s.astype(int), "entry_type": "market", "sl": sl,
                                     "tp": e_ref + s * tr * risk, "force_exit_ts": fe}), RAW)
    res[tr] = np.where(t.filled, t.r, np.nan)
S["r2"], S["r15"], S["r3"] = res[2.0], res[1.5], res[3.0]
S["year"] = idx[j].year
S["risk_A"] = risk / A
D = pd.concat([S.drop(columns=["depth_now", "depth_max"]), F], axis=1).dropna(subset=["r2"]).reset_index(drop=True)
D.to_parquet(config.DATA / "lab" / "pullback_states.parquet")
FE = list(F.columns)
tr_, te_ = (D.year <= 2018).to_numpy(), (D.year >= 2019).to_numpy()
md = [__doc__.replace("\n", "  \n"), f"States: {len(D):,} from {D.k.nunique():,} pullbacks; median stop {D.risk_A.median():.2f} A.\n",
      "## 1. Every state, no selection (net R)\n",
      pd.DataFrame({"2R": D.groupby("year").r2.mean(), "1.5R": D.groupby("year").r15.mean(), "3R": D.groupby("year").r3.mean()}).round(3).to_markdown()]

# 2. quintiles on 2016–18
Dt = D[tr_]
qt = []
for f in FE:
    if Dt[f].nunique() <= 5:
        g = Dt.groupby(f).r2.agg(["size", "mean"])
        for kk, r in g.iterrows():
            qt.append({"feature": f, "bin": str(kk), "n": int(r["size"]), "net R (2R)": r["mean"]})
        continue
    q = pd.qcut(Dt[f].rank(method="first"), 5, labels=False)
    g = Dt.groupby(q).agg(lo_=(f, "min"), hi_=(f, "max"), n=("r2", "size"), m=("r2", "mean"))
    for kk, r in g.iterrows():
        qt.append({"feature": f, "bin": f"Q{kk + 1} [{r.lo_:.2f}, {r.hi_:.2f}]", "n": int(r.n), "net R (2R)": r.m})
Q = pd.DataFrame(qt)
sp = Q.groupby("feature")["net R (2R)"].agg(lambda x: x.max() - x.min()).sort_values(ascending=False)
md += ["\n## 2. Which end-of-pullback signs separate? (2016–18, net R at 2R, max−min across bins)\n", sp.round(3).to_frame("spread").to_markdown()]
for f in sp.index[:8]:
    md += [f"\n**{f}**\n", Q[Q.feature == f][["bin", "n", "net R (2R)"]].round(3).to_markdown(index=False)]

# 3. model as teacher → first signal per pullback
mdl = LGBMRegressor(**PARAMS).fit(D.loc[tr_, FE], D.r2[tr_])
p_tr = mdl.predict(D.loc[tr_, FE])
D["p"] = np.nan
D.loc[te_, "p"] = mdl.predict(D.loc[te_, FE])
rows = []
for qq in (20, 10, 5, 2):
    thr = np.nanpercentile(D.p[te_], 100 - qq)
    sel = D[te_ & (D.p >= thr).to_numpy()].sort_values("j").drop_duplicates("k")
    rows.append({"top %": qq, "trades (1st per pullback)": len(sel), "per day": len(sel) / 516, "net R 2R": sel.r2.mean(),
                 "t": sel.r2.mean() / (sel.r2.std() / np.sqrt(len(sel))), "net R 1.5R": sel.r15.mean(), "net R 3R": sel.r3.mean(),
                 "2019": sel[sel.year == 2019].r2.mean(), "2020": sel[sel.year == 2020].r2.mean()})
md += ["\n## 3. Model as teacher (trained 2016–18 on net R, scored 2019–20; first signal per pullback)\n", pd.DataFrame(rows).round(3).to_markdown(index=False),
       "\n### What it uses\n", shap_summary(mdl, D.loc[tr_, FE].sample(20000, random_state=0), top=10).round(4).to_markdown(index=False)]
y = (D.r2[tr_] > 0).astype(int).to_numpy()
top = list(sp.index[:8])
txt, tab = distill_tree(D.loc[tr_, top], y, depth=3, value=D.r2[tr_].to_numpy())
md += ["\n### Depth-3 tree on 2016–18 (avg R = net R at 2R)\n", txt]
# 4. the best tree leaves as rules, checked on 2019–20
from sklearn.tree import DecisionTreeClassifier  # noqa: E402
Xf = D.loc[tr_, top].fillna(D.loc[tr_, top].median())
tree = DecisionTreeClassifier(max_depth=3, min_samples_leaf=max(50, int(0.03 * len(Xf))), random_state=0).fit(Xf, y)
leaf_tr = tree.apply(Xf)
leaf_te = tree.apply(D.loc[te_, top].fillna(D.loc[tr_, top].median()))
lt = pd.DataFrame({"leaf": leaf_tr, "r": D.r2[tr_].to_numpy()}).groupby("leaf").r.agg(["size", "mean"]).rename(columns={"size": "n 16-18", "mean": "R 16-18"})
Dte = D[te_].assign(leaf=leaf_te)
rows = []
for lf in lt.sort_values("R 16-18", ascending=False).index[:3]:
    sel = Dte[Dte.leaf == lf].sort_values("j").drop_duplicates("k")
    rows.append({"leaf": lf, "n 16-18": lt.loc[lf, "n 16-18"], "R 16-18 (all states)": lt.loc[lf, "R 16-18"],
                 "trades 19-20 (1st per pullback)": len(sel), "R 19-20": sel.r2.mean()})
md += ["\n### Best 3 tree leaves as rules → 2019–20\n", pd.DataFrame(rows).round(3).to_markdown(index=False)]
(config.REPORTS / "lab_pullback_states.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
