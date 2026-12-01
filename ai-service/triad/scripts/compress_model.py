"""COMPRESS + its own filter model (user 2026-11-26). Design and gate fixed BEFORE running.

COMPRESS today (trial layer): first break per day of the previous day's H/L after an NR7 day or volatility contraction
(ATR5/ATR20 ≤ 0.75), or of the previous week's H/L after an NR4 week; SL 1 × H1 ATR, TP 1.5R, ≤ 48 h, swap; ≤ 3 positions.
EXPANDED POOL (for a model to learn from): EVERY first break (per day/week, level, direction) of the previous day H/L on days after
  NR7, NR4 or volatility contraction, and of the previous week H/L after an NR4 week; 30 min after the reopen to 22 h; same exits.
FEATURES: the v1.2 context features + nr7 / nr4 / volc / nr4w flags, ATR5÷ATR20, previous day range ÷ D1 ATR, previous week range
  ÷ 5 D1 ATR, is-first-break-today, minutes since the reopen. LABEL: net R > 0 under the COMPRESS exits.
MODEL: LightGBM with v1.2 params, walk-forward 2019–2025 (from 2016), 3 seeds (0 = default); depth chosen on OOS 2019–22 among
  top 10% / 25% of OOS scores (mean of seeds), checked on VALID 2023–25.
GATE (3-seed mean), vs COMPRESS-today on the same years: in BOTH OOS and VALID — avg R higher by ≥ +0.03, total R ÷ |max DD| not
  lower, ≥ 60 trades; AND daily correlation with v1.2 ≤ 0.20 in both (it must stay independent).
CONTROL: random selection of the same number of pool trades (mean of 20 draws) — the model must beat it.
Only a PASS gets ONE 2026 look (`--final`): model on all dev data, threshold from the walk-forward OOS 2019–2025 scores.
"""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.features import context_arrays, event_features
from tsr.levels import build_levels, htf_atr
from tsr.pipeline import PARAMS, apply_v12, build_trades, walk_forward
import warnings
warnings.filterwarnings("ignore")
from tsr.portfolio import run_portfolio

FINAL = "--final" in sys.argv
MCS = int(sys.argv[sys.argv.index("--mcs") + 1]) if "--mcs" in sys.argv else PARAMS["min_child_samples"]
PARAMS = {**PARAMS, "min_child_samples": MCS}   # trial 2 (added after trial 1: v1.2's 300 made no splits on ~700 rows)
gi = INSTRUMENTS["XAUUSD"]
COST = gi["cost"]
bars = load_bars("XAUUSD", allow_lockbox=FINAL)
cal = cal_mod.load_all() if FINAL else cal_mod.load()
lv = build_levels(bars, 25.0)
arr = context_arrays(bars, lv)
atr = htf_atr(bars, "1h", 24).to_numpy()
idx = bars.index
c, pc = bars.close.to_numpy(), bars.close.shift().to_numpy()
mins, day, week = lv["mins"].to_numpy(), lv["day"].to_numpy(), lv["week"].to_numpy()
hours = (mins >= 30) & (mins < 22 * 60)

g = bars.groupby(day)
D = pd.DataFrame({"h": g.high.max(), "l": g.low.min(), "c": g.close.last()})
D["rng"] = D.h - D.l
tr = np.maximum(D.rng, np.maximum((D.h - D.c.shift()).abs(), (D.l - D.c.shift()).abs()))
D["nr7"] = D.rng == D.rng.rolling(7).min()
D["nr4"] = D.rng == D.rng.rolling(4).min()
D["comp"] = tr.rolling(5).mean() / tr.rolling(20).mean()
D["volc"] = D.comp <= 0.75
D["atrd"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
P = D.shift(1)                                   # facts about the previous (completed) day
gw = bars.groupby(week)
W = pd.DataFrame({"h": gw.high.max(), "l": gw.low.min()})
W["nr4w"] = (W.h - W.l) == (W.h - W.l).rolling(4).min()
W["rng"] = W.h - W.l
PW = W.shift(1)
f = lambda s, key: s.reindex(key).to_numpy()   # noqa: E731
nr7, nr4, volc = (f(P[k], day).astype(float) == 1 for k in ("nr7", "nr4", "volc"))
nr4w = f(PW.nr4w, week).astype(float) == 1
ph, pl, pwh, pwl = f(P.h, day), f(P.l, day), f(PW.h, week), f(PW.l, week)

rows = []
for lvl_h, lvl_l, cond, key, grp in ((ph, pl, nr7 | nr4 | volc, day, "PD"), (pwh, pwl, nr4w, week, "PW")):
    for L, side in ((lvl_h, 1), (lvl_l, -1)):
        m = hours & cond & ((pc < L) & (c > L) if side > 0 else (pc > L) & (c < L))
        i = np.flatnonzero(m)
        e = pd.DataFrame({"i": i, "side": side, "level": L[i], "grp": grp, "key": key[i]})
        rows.append(e.drop_duplicates(["key", "level"]))
ev = pd.concat(rows).sort_values("i").drop_duplicates(["i", "side", "level"]).reset_index(drop=True)
ev = ev[(ev.i < len(c) - 2) & np.isfinite(atr[ev.i])].reset_index(drop=True)
i, side = ev.i.to_numpy(), ev.side.to_numpy()
ev["day"] = day[i]
ev["first_today"] = ~ev.duplicated("day")
# COMPRESS-today = the original conditions (no NR4 day), first event per day
orig = ((ev.grp == "PD") & (nr7[i] | volc[i])) | ((ev.grp == "PW") & nr4w[i])
ev["is_today_rule"] = orig & ~ev[orig].duplicated("day").reindex(ev.index, fill_value=True)

o = pd.DataFrame({"ts": idx[i], "side": side, "entry_type": "market", "sl_dist": atr[i], "tp_r": 1.5,
                  "force_exit_ts": idx[i] + pd.Timedelta(hours=48)})
t = simulate(bars, o, COST)
t = apply_swap(t, -6.3, 1.6)
X = event_features(arr, i, side, ev.level.to_numpy(), (ev.grp == "PW").astype(int).to_numpy(),
                   ev.groupby("day").cumcount().to_numpy())
X = X.assign(nr7=nr7[i].astype(int), nr4=nr4[i].astype(int), volc=volc[i].astype(int), nr4w=nr4w[i].astype(int),
             comp=f(P.comp, day)[i], pd_rng=f(P.rng / P.atrd, day)[i], pw_rng=f(PW.rng, week)[i] / (5 * f(P.atrd, day)[i]),
             first_today=ev.first_today.astype(int).to_numpy())
keep = t.filled.to_numpy()
t, X, ev = t[keep].reset_index(drop=True), X[keep].reset_index(drop=True), ev[keep].reset_index(drop=True)
t["p_raw"] = 0.0
year = t.entry_time.dt.year.to_numpy()
y = (t.r > 0).astype(int).to_numpy()
print(f"pool {len(t)} trades 2016–{year.max()}, {len(t) / len(np.unique(day)):.2f}/day; today-rule rows {ev.is_today_rule.sum()}", flush=True)

# v1.2 daily PnL for the correlation check
tv, Xv = build_trades(bars, cal, COST, 25.0, k=1.5)
pv, _ = walk_forward(tv, Xv)
dv = apply_v12(tv, pv, pv[(tv.period == "OOS 2019-22").to_numpy() & np.isfinite(pv)], bars, COST)
v12_daily = dv.groupby(dv.entry_time.dt.tz_convert(None).dt.normalize()).pnl.sum()
PER = {"OOS 2019-22": (2019, 2022), "VALID 2023-25": (2023, 2025)}


def book(sel):
    s = t[sel].assign(period="x")
    return run_portfolio(s, bars, COST, 3, "any")


def stats(d):
    out = {}
    for pn, (a, b) in PER.items():
        g_ = d[d.entry_time.dt.year.between(a, b)]
        r = g_.r.to_numpy()
        eq = np.cumsum(r)
        dd = (eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min() if len(r) else 0.0
        dly = g_.groupby(g_.entry_time.dt.tz_convert(None).dt.normalize()).r.sum()
        vv = v12_daily[(v12_daily.index.year >= a) & (v12_daily.index.year <= b)]
        both = pd.concat([dly.rename("x"), vv.rename("v")], axis=1).fillna(0)
        out.update({f"{pn} trades": len(r), f"{pn} avg R": r.mean() if len(r) else np.nan, f"{pn} total R": r.sum(),
                    f"{pn} ret/DD": r.sum() / abs(dd) if dd < 0 else np.nan, f"{pn} corr v1.2": both.corr().iloc[0, 1]})
    return out


def wf(seed):
    p = np.full(len(t), np.nan)
    for Y in range(2019, 2026):
        trn, te = year < Y, year == Y
        p[te] = LGBMClassifier(**PARAMS, random_state=seed or None).fit(X[trn], y[trn]).predict_proba(X[te])[:, 1]
    return p


rows = [{"book": "COMPRESS today (no model)", "seed": 0, **stats(book(ev.is_today_rule.to_numpy()))},
        {"book": "expanded pool, all", "seed": 0, **stats(book(np.ones(len(t), bool)))}]
ps = [wf(s) for s in range(3)]
oos = (year >= 2019) & (year <= 2022)
rng = np.random.default_rng(0)
for q in (10, 25):
    for s, p in enumerate(ps):
        thr = np.nanpercentile(p[oos], 100 - q)
        sel = np.nan_to_num(p) >= thr
        rows.append({"book": f"model top {q}%", "seed": s, **stats(book(sel))})
    ctrl = []
    for k in range(20):
        sel = np.zeros(len(t), bool)
        for a, b in PER.values():
            m = np.flatnonzero((year >= a) & (year <= b))
            sel[rng.choice(m, int(round(len(m) * q / 100)), replace=False)] = True
        ctrl.append(stats(book(sel)))
    rows.append({"book": f"CONTROL random {q}%", "seed": 0, **pd.DataFrame(ctrl).mean().to_dict()})
R = pd.DataFrame(rows)
M = R.groupby("book", sort=False).mean(numeric_only=True).drop(columns="seed")
best = max((10, 25), key=lambda q: M.loc[f"model top {q}%", "OOS 2019-22 avg R"])
m_, b_ = M.loc[f"model top {best}%"], M.loc["COMPRESS today (no model)"]
ok = all(m_[f"{pn} avg R"] >= b_[f"{pn} avg R"] + 0.03 and m_[f"{pn} ret/DD"] >= b_[f"{pn} ret/DD"] and m_[f"{pn} trades"] >= 60
         and m_[f"{pn} corr v1.2"] <= 0.20 for pn in PER)
md = [__doc__.replace("\n", "  \n"), "## 3-seed means (net R, Raw costs + swap)\n", M.round(3).to_markdown(),
      f"\nDepth chosen on OOS: top {best}% → **{'PASS' if ok else 'FAIL'}**"]
# what did the model learn? top SHAP features on 2016–2022
from tsr.explain import shap_summary  # noqa: E402
mdl = LGBMClassifier(**PARAMS).fit(X[year <= 2022], y[year <= 2022])
md += ["\n## What the model looks at (2016–2022)\n", shap_summary(mdl, X[year <= 2022], top=10).round(4).to_markdown(index=False)]
(config.REPORTS / f"compress_model_mcs{MCS}.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
