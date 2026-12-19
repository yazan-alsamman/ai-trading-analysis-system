"""INTRA-5 improvement round (docs/INTRA5_IMPROVE.md). Writes reports/intra5_improve.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor

from tsr import config, intra5
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
X = R[intra5.FEAT]
months = pd.period_range("2017-01", "2026-11", freq="M")
tdays = R.groupby("m").d.nunique()


def wf(kind, seed):
    f = P / f"intra5_scores_{kind}_s{seed}.npy"
    if kind == "clf" and seed == 0 and (P / "intra5_scores_trail12.npy").exists():
        return np.load(P / "intra5_scores_trail12.npy")
    if f.exists():
        return np.load(f)
    p = np.full(len(R), np.nan)
    for M in months:
        tr = ((R.m >= M - 12) & (R.m < M)).to_numpy(); te = (R.m == M).to_numpy()
        if te.sum() == 0 or tr.sum() < 2000:
            continue
        if kind == "clf":
            mdl = LGBMClassifier(**PARAMS, random_state=seed).fit(X[tr], (R.r[tr] > 0).astype(int))
            p[te] = mdl.predict_proba(X[te])[:, 1]
        else:
            mdl = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], R.r[tr].clip(-1.2, 4.0))
            p[te] = mdl.predict(X[te])
    np.save(f, p)
    print("scored", kind, seed, flush=True)
    return p


S = {"base": wf("clf", 0)}
S["ens"] = np.nanmean(np.vstack([S["base"], wf("clf", 1), wf("clf", 2)]), axis=0)
S["reg"] = wf("reg", 0)


def book(p, per_day=5.0, weights=False):
    sel = np.zeros(len(R), bool); w = np.ones(len(R))
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
        nd = int(tdays.reindex(months[k - 3:k]).sum())
        thr = float(np.quantile(p[prev], 1 - min(per_day * nd / prev.sum(), 1.0)))
        cur = (R.m == M).to_numpy() & (p >= thr)
        sel |= cur
        if weights:
            band = np.sort(p[prev][p[prev] >= thr])
            br = np.searchsorted(band, p[cur], side="right") / max(len(band), 1)
            w[cur] = np.select([br < 0.5, br < 0.8], [0.5, 1.0], 2.0)
    B = R[sel].assign(score=p[sel], w=w[sel])
    return B.sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")


def metrics(B, lo, hi):
    g = B[(B.m >= pd.Period(lo, "M")) & (B.m <= pd.Period(hi, "M"))]
    nd = tdays[(tdays.index >= pd.Period(lo, "M")) & (tdays.index <= pd.Period(hi, "M"))]
    days = pd.Index(sorted(R[R.m.isin(nd.index)].d.unique()))
    day = (g.w * g.r).groupby(g.d).sum().reindex(days, fill_value=0.0)
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    x = g.r
    return {"R/risk": (g.w * g.r).sum() / g.w.sum(), "t": x.mean() / (x.std() / np.sqrt(len(x))), "/day": len(g) / nd.sum(),
            "totR": day.sum(), "Sharpe(d)": day.mean() / day.std() * np.sqrt(252), "maxDD": dd,
            "ret/DD": day.sum() / abs(dd) if dd < 0 else np.nan, "worst day": day.min()}


V = {"V0 base": book(S["base"]), "A score size": book(S["base"], weights=True), "B 3.75/day": book(S["base"], 3.75),
     "C ensemble3": book(S["ens"]), "D regression": book(S["reg"]), "C+A": book(S["ens"], weights=True),
     "C+B": book(S["ens"], 3.75)}
rows = []
for name, B in V.items():
    for per, lo, hi in (("2017-23", "2017-04", "2023-12"), ("2024-26", "2024-01", "2026-12")):
        rows.append({"variant": name, "period": per, **metrics(B, lo, hi)})
T = pd.DataFrame(rows)
piv = T.pivot(index="variant", columns="period").reindex(list(V))
b0 = piv.loc["V0 base"]
gate = {}
for v in V:
    if v == "V0 base":
        continue
    r_ = piv.loc[v]
    gate[v] = bool(r_[("Sharpe(d)", "2017-23")] > b0[("Sharpe(d)", "2017-23")] and r_[("Sharpe(d)", "2024-26")] > b0[("Sharpe(d)", "2024-26")]
                   and r_[("ret/DD", "2024-26")] >= b0[("ret/DD", "2024-26")] and r_[("R/risk", "2024-26")] >= b0[("R/risk", "2024-26")] - 0.01)
passing = [v for v, g in gate.items() if g]
best = max(passing, key=lambda v: piv.loc[v, ("Sharpe(d)", "2024-26")]) if passing else None

# E: portfolio with v1.2 (walk-forward 2019-25 + 2026 lockbox)
from tsr import calendar as cal_mod  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import apply_v12, build_trades, walk_forward  # noqa: E402
bars = load_bars("XAUUSD")
t, Xv = build_trades(bars, cal_mod.load(), COST, 25.0, k=1.5)
pv, _ = walk_forward(t, Xv)
dv = apply_v12(t, pv, pv[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(pv)], bars, COST)
dv = dv[dv.entry_time < "2026-01-01"][["entry_time", "pnl"]]
lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv", parse_dates=["entry_time"])[["entry_time", "pnl"]]
Vv = pd.concat([dv, lb]); Vv["entry_time"] = pd.to_datetime(Vv.entry_time, utc=True)
vday = Vv.groupby(Vv.entry_time.dt.tz_convert("America/New_York").dt.date).pnl.sum()
end_v = Vv.entry_time.max().tz_convert("America/New_York").date()
erows = []
for per, lo, hi in (("2019-23", "2019-01-01", "2023-12-31"), ("2024-26", "2024-01-01", str(end_v))):
    days = pd.Index(sorted(d for d in R.d.unique() if pd.Timestamp(lo).date() <= d <= pd.Timestamp(hi).date()))
    v = vday.reindex(days, fill_value=0.0)
    for lab, B in (("V0", V["V0 base"]),) + (((best, V[best]),) if best else ()):
        ii = (B.w * B.r).groupby(B.d).sum().reindex(days, fill_value=0.0)
        for wt in (0.0, 0.5, 1.0):
            s = v + wt * ii
            eq = s.cumsum(); dd = (eq - eq.cummax()).min()
            erows.append({"period": per, "INTRA": lab if wt else "-", "INTRA weight": wt, "totR": s.sum(),
                          "Sharpe(d)": s.mean() / s.std() * np.sqrt(252), "maxDD": dd, "ret/DD": s.sum() / abs(dd)})
E = pd.DataFrame(erows).drop_duplicates(["period", "INTRA weight", "INTRA"])
md = [open("docs/INTRA5_IMPROVE.md", encoding="utf-8").read(), "\n# Results\n", piv.round(3).to_markdown(),
      "\nGate (vs V0): " + ", ".join(f"{k} {'PASS' if g else 'fail'}" for k, g in gate.items()) + f"  → best passing: **{best}**",
      "\n## E: portfolio with v1.2 (daily R; v1.2 = 1R units)\n", E.round(3).to_markdown(index=False)]
(config.REPORTS / "intra5_improve.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print(piv.round(3).to_string()); print(gate, best); print(E.round(3).to_string(index=False))
