"""Phase 4: daily bias / trend-day model for gold.

At 01:59 NY (end of Asia) predict (a) the direction of the rest of the day and (b) whether it is a trend
day (|move| ≥ 0.6 daily ATR). Walk-forward yearly models (LightGBM, small) + a logistic baseline.
Uses: (1) a standalone daily trade, (2) a filter / sizing layer on v1.2. Choices on OOS 2019–22.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from tsr import calendar as cal_mod
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.daily import build_daily
from tsr.data import load_bars
from tsr.features import context_arrays
from tsr.levels import build_levels
from tsr.pipeline import build_trades, trades_from_events, walk_forward
from tsr.portfolio import run_portfolio

SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
cal = cal_mod.load()
gi = INSTRUMENTS["XAUUSD"]
cost = gi["cost"]
bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=gi["round_step"])
arr = context_arrays(bars, lv)
D = build_daily(bars, lv, arr, cal)
D["year"] = D.ts.dt.year.clip(upper=2025)
D["period"] = np.where(D.ts < SEL_END, "OOS 2019-22", "VALID 2023-26")
D.loc[D.ts < pd.Timestamp("2019-01-01", tz="UTC"), "period"] = "train-only"
FEATS = [c for c in D.columns if c not in ("day", "i", "x", "ts", "move_atr", "dir_up", "trend_day", "atr_d1",
                                           "atr_h1", "year", "period")]
X = D[FEATS].astype("float64")
SMALL = dict(n_estimators=300, learning_rate=0.02, num_leaves=7, min_child_samples=40, subsample=0.8,
             subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)


def wf(target: str, kind: str) -> np.ndarray:
    p = np.full(len(D), np.nan)
    y = D[target].to_numpy()
    for Y in range(2019, 2026):
        tr, te = (D.year < Y).to_numpy(), (D.year == Y).to_numpy()
        if kind == "lgbm":
            m = LGBMClassifier(**SMALL).fit(X[tr], y[tr])
            p[te] = m.predict_proba(X[te])[:, 1]
        else:
            med, mu = X[tr].median(), None
            Xtr = X[tr].fillna(med)
            mu, sd = Xtr.mean(), Xtr.std().replace(0, 1)
            m = LogisticRegression(C=0.1, max_iter=2000).fit((Xtr - mu) / sd, y[tr])
            p[te] = m.predict_proba((X[te].fillna(med) - mu) / sd)[:, 1]
    return p


# ---- 1) prediction quality
qual, P = [], {}
for target in ("dir_up", "trend_day"):
    for kind in ("lgbm", "logit"):
        p = wf(target, kind)
        P[(target, kind)] = p
        for per in ("OOS 2019-22", "VALID 2023-26"):
            m = (D.period == per).to_numpy() & np.isfinite(p)
            y = D[target].to_numpy()[m]
            qual.append({"target": target, "model": kind, "period": per, "days": int(m.sum()), "base_rate": y.mean(),
                         "AUC": roc_auc_score(y, p[m]), "accuracy": ((p[m] > 0.5) == y).mean()})
qual = pd.DataFrame(qual)

# pick the model per target on OOS AUC
best = {t: qual[(qual.target == t) & (qual.period == "OOS 2019-22")].sort_values("AUC").iloc[-1].model
        for t in ("dir_up", "trend_day")}
D["p_up"] = P[("dir_up", best["dir_up"])]
D["p_trend"] = P[("trend_day", best["trend_day"])]
D["conf"] = (D.p_up - 0.5).abs()

# ---- 2) standalone daily trade in the predicted direction
oos_d = D.period == "OOS 2019-22"
stand = []
for news_exit in (True, False):
    for k in (1.5, 3.0):
        ev = pd.DataFrame({"i": D.i, "kind": np.where(D.p_up >= 0.5, "break_up", "break_down"),
                           "level": bars.close.to_numpy()[D.i], "group": "DAILY", "level_col": "DAILY",
                           "conf": D.conf, "p_trend": D.p_trend})[D.p_up.notna()]
        t, _ = trades_from_events(bars, cal, cost, ev.reset_index(drop=True), lv=lv, k=k, news_exit=news_exit)
        for top in (100, 50, 25):
            thr = D.loc[oos_d, "conf"].quantile(1 - top / 100) if top < 100 else -1
            for per, g in t[t.conf >= thr].groupby("period"):
                if per == "train-only":
                    continue
                stand.append({"news_exit": news_exit, "k": k, "top_conf": f"{top}%", "period": per, "trades": len(g),
                              "win_rate": (g.r > 0).mean(), "avg_r": g.r.mean(),
                              "t": g.r.mean() / g.r.std(ddof=1) * np.sqrt(len(g))})
stand = pd.DataFrame(stand).pivot_table(index=["news_exit", "k", "top_conf"], columns="period", sort=False,
                                        values=["trades", "win_rate", "avg_r", "t"])
stand.columns = [f"{a} {b}" for a, b in stand.columns]

# ---- 3) v1.2 with a daily layer
tg, Xg = build_trades(bars, cal, cost, gi["round_step"], k=1.5)
pg, _ = walk_forward(tg, Xg)
ref = np.sort(pg[(tg.period == "OOS 2019-22").to_numpy()])
tt = tg.assign(p_raw=pg).dropna(subset=["p_raw"])
pct = 100 * (1 - np.searchsorted(ref, tt.p_raw.to_numpy(), side="right") / len(ref))
tt["w"] = np.select([pct <= 2, pct <= 5], [2.0, 1.0], 0.0)
v12c = tt[tt.w > 0].copy()
dd_ = D.set_index("day")[["i", "p_up", "conf", "p_trend"]]
v12c = v12c.join(dd_, on="day")
after = (v12c.entry_idx > v12c.i).to_numpy()      # daily view exists only after 01:59 NY
agree = np.where(v12c.p_up >= 0.5, 1, -1) == v12c.side
conf_q = {q: D.loc[oos_d, "conf"].quantile(q) for q in (0.5, 0.75)}
tr_q = {q: D.loc[oos_d, "p_trend"].quantile(q) for q in (0.3, 0.7)}
LAYERS = {
    "v1.2 alone": v12c.w,
    "skip trades against bias (conf ≥ median)": v12c.w.where(~(after & ~agree & (v12c.conf >= conf_q[0.5])), 0),
    "skip trades against bias (conf ≥ top 25%)": v12c.w.where(~(after & ~agree & (v12c.conf >= conf_q[0.75])), 0),
    "×1.5 when aligned with bias (conf ≥ median)": v12c.w * np.where(after & agree & (v12c.conf >= conf_q[0.5]), 1.5, 1.0),
    "skip on predicted range days (p_trend ≤ 30%)": v12c.w.where(~(after & (v12c.p_trend <= tr_q[0.3])), 0),
    "×1.5 on predicted trend days (p_trend ≥ 70%)": v12c.w * np.where(after & (v12c.p_trend >= tr_q[0.7]), 1.5, 1.0),
}
lay = []
for name, w in LAYERS.items():
    cand = v12c.assign(w=w.to_numpy())
    cand = cand[cand.w > 0]
    d = run_portfolio(cand, bars, cost, 3, "any")
    d = d.merge(cand[["entry_idx", "side", "w"]].drop_duplicates(["entry_idx", "side"]), on=["entry_idx", "side"])
    for per, g in d[d.period != "train-only"].groupby("period"):
        pnl = (g.w * g.r).to_numpy()
        eq = np.cumsum(pnl)
        mdd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()
        lay.append({"layer": name, "period": per, "trades": len(g), "R_per_risk": pnl.sum() / g.w.sum(),
                    "total_R": pnl.sum(), "max_dd": mdd, "ret_over_dd": pnl.sum() / abs(mdd)})
lay = pd.DataFrame(lay).pivot_table(index="layer", columns="period", sort=False,
                                    values=["trades", "R_per_risk", "total_R", "max_dd", "ret_over_dd"])
lay.columns = [f"{a} {b}" for a, b in lay.columns]
lay = lay.loc[list(LAYERS)]

md = ["# Phase 4: daily bias / trend-day model (decision at 01:59 NY)\n",
      f"Days: {len(D)}; up-days {D.dir_up.mean():.1%}; trend days (|move| ≥ 0.6 daily ATR) {D.trend_day.mean():.1%}.\n",
      "## 1) Prediction quality (walk-forward)\n", qual.round(3).to_markdown(index=False),
      f"\nChosen on OOS AUC: direction → {best['dir_up']}, trend-day → {best['trend_day']}.\n",
      "## 2) Standalone daily trade in the predicted direction (by confidence)\n", stand.round(3).to_markdown(),
      "\n## 3) v1.2 with a daily layer (applies only to v1.2 trades after 01:59 NY)\n", lay.round(3).to_markdown()]
(config.REPORTS / "phase4_trend_day.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
