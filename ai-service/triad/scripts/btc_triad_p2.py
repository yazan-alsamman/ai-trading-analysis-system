"""BTC-TRIAD Phase 2: walk-forward ranking model on the pooled P1 candidates (registration in docs/BTC_TRIAD.md).

3 LightGBM regressions (seeds 0/1/2) on net R clipped −1.2…6, retrained monthly on purged rows of the previous 24 months
(12 months / expanding = info). Pick = score above the quantile giving 1 trade/day over the previous 3 months' OOS scores.
Template stop 0.5 × D1 ATR, no TP, 72h (s1.0 = robustness). Lockbox never loaded.
Usage: python scripts/btc_triad_p2.py
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import btc_triad as bt
from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

bars = load_bars("BTCUSD")
cost = INSTRUMENTS["BTCUSD"]["cost"]
h = bt.h1_frame(bars)
X0 = bt.candidates(h)
PARAMS = dict(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=60, subsample=0.8, subsample_freq=1,
              colsample_bytree=0.8, verbose=-1)
MONTHS = pd.date_range("2018-10-01", "2026-01-01", freq="MS", tz="UTC")
TEST0 = pd.Timestamp("2022-01-01", tz="UTC")
EVAL0 = pd.Timestamp("2019-01-01", tz="UTC")
RNG = np.random.default_rng(11)


def walk(x: pd.DataFrame, window: int | None) -> pd.Series:
    score = pd.Series(np.nan, index=x.index)
    y = x.r.clip(-1.2, 6.0)
    for m0, m1 in zip(MONTHS[:-1], MONTHS[1:]):
        tr = (x.exit_time < m0) & x.r.notna()
        if window:
            tr &= x.hts >= m0 - pd.DateOffset(months=window)
        te = (x.hts >= m0) & (x.hts < m1)
        if te.sum() == 0:
            continue
        p = np.zeros(te.sum())
        for seed in (0, 1, 2):
            mdl = LGBMRegressor(random_state=seed, **PARAMS).fit(x.loc[tr, bt.FEAT], y[tr])
            p += mdl.predict(x.loc[te, bt.FEAT]) / 3
        score[te] = p
    return score


def picks(x: pd.DataFrame, score: pd.Series) -> pd.Series:
    pick = pd.Series(False, index=x.index)
    for m0, m1 in zip(MONTHS[3:-1], MONTHS[4:]):
        prev = (x.hts >= m0 - pd.DateOffset(months=3)) & (x.hts < m0) & score.notna()
        days = (m0 - (m0 - pd.DateOffset(months=3))).days
        q = 1 - min(1.0, days / max(prev.sum(), 1))
        thr = score[prev].quantile(q)
        te = (x.hts >= m0) & (x.hts < m1)
        pick[te] = score[te] > thr
    return pick


def stats(r: pd.Series, ts: pd.Series) -> dict:
    r = r.dropna()
    if len(r) < 5:
        return {"n": len(r)}
    daily = r.groupby(ts.loc[r.index].dt.floor("1D")).sum()
    cum = r.cumsum()
    return {"n": len(r), "per_day": len(r) / max(1, (ts.loc[r.index].max() - ts.loc[r.index].min()).days),
            "R": r.mean(), "t": r.mean() / r.std(ddof=1) * np.sqrt(len(r)), "totR": r.sum(),
            "maxDD": (cum - cum.cummax()).min(), "sharpe_d": daily.mean() / daily.std() * np.sqrt(365),
            "win%": 100 * (r > 0).mean()}


def placebo(x: pd.DataFrame, pick: pd.Series, mask: pd.Series, reps=500) -> np.ndarray:
    xm = x[mask & x.r.notna()]
    mon = xm.hts.dt.to_period("M")
    need = xm[pick[xm.index]].groupby(mon[pick[xm.index]]).size()
    groups = {k: g.r.to_numpy() for k, g in xm.groupby(mon)}
    tot = np.zeros(reps)
    for k, n in need.items():
        pool = groups[k]
        tot += np.array([RNG.choice(pool, n, replace=False).sum() for _ in range(reps)])
    return tot


out_rows, yr_rows, md_extra = [], [], []
for stop in (0.5, 1.0):
    t = bt.simulate_template(bars, X0, cost, stop_atr=stop, hold_h=72)
    x = X0.copy()
    x["r"], x["exit_time"], x["entry_time"] = t.r.to_numpy(), t.exit_time.to_numpy(), t.entry_time.to_numpy()
    x = x[x.exit_time.notna()]
    for win in ([24, 12, None] if stop == 0.5 else [24]):
        wname = f"s{stop}/W{win or 'exp'}"
        sc = walk(x, win)
        pk = picks(x, sc)
        for per, msk in (("design 2019-21", (x.hts >= EVAL0) & (x.hts < TEST0)), ("test 2022-25", x.hts >= TEST0)):
            sel = pk & msk
            row = {"variant": wname, "period": per, **stats(x.r[sel], x.hts)}
            allc = stats(x.r[msk], x.hts)
            row["all_cand_R"] = allc["R"]
            de = msk & (x.family == "S_DAYEXT7")
            row["DAYEXT7_R"] = x.r[de].mean()
            pl = placebo(x, pk, msk)
            row["plc_q95_totR"], row["plc_mean_totR"] = np.quantile(pl, 0.95), pl.mean()
            row["beats_plc"] = row.get("totR", -1e9) > row["plc_q95_totR"]
            out_rows.append(row)
        y = x[pk & (x.hts >= EVAL0)]
        yy = y.groupby(y.hts.dt.year).r.agg(["size", "mean", "sum"])
        yy.columns = ["n", "R", "totR"]
        yy["variant"] = wname
        yr_rows.append(yy.reset_index().rename(columns={"hts": "year"}))
        if wname == "s0.5/W24":
            sel = pk & (x.hts >= TEST0)
            fam = x[sel].groupby("family").r.agg(["size", "mean"]).round(3)
            side = x[sel].groupby("side").r.agg(["size", "mean"]).round(3)
            md_extra += ["\n## Primary picks in test by family\n", fam.to_markdown(), "\n## by side\n", side.to_markdown()]
            mdl = LGBMRegressor(random_state=0, **PARAMS).fit(x.loc[x.exit_time < TEST0, bt.FEAT],
                                                               x.r[x.exit_time < TEST0].clip(-1.2, 6))
            imp = pd.Series(mdl.booster_.feature_importance("gain"), index=bt.FEAT).sort_values(ascending=False)
            md_extra += ["\n## Feature gain (one model on all design rows, info)\n", (imp / imp.sum()).round(3).to_frame("gain").to_markdown()]
            x.assign(score=sc, pick=pk).to_pickle(config.REPORTS / "btc_triad_p2_rows.pkl")
        print(wname, "done")

res = pd.DataFrame(out_rows)
yrs = pd.concat(yr_rows).pivot_table(index="year", columns="variant", values="R").round(3)
prim = res[(res.variant == "s0.5/W24") & (res.period == "test 2022-25")].iloc[0]
yp = pd.concat(yr_rows)
yp = yp[(yp.variant == "s0.5/W24") & yp.year.between(2022, 2025)]
gates = {"R>0": prim.R > 0, "t>=2": prim.t >= 2, ">=3/4 years +": int((yp.R > 0).sum()) >= 3,
         "beats placebo q95": bool(prim.beats_plc), "R > DAYEXT7 alone": prim.R > prim.DAYEXT7_R}
verdict = "PASS" if all(gates.values()) else "FAIL"
md = ["# BTC-TRIAD Phase 2: walk-forward ranking model\n",
      "Registered in docs/BTC_TRIAD.md before the run. Primary = s0.5/W24. Swap = placeholder (−30/−10 %/yr). Lockbox untouched.\n",
      f"## Registered verdict: **{verdict}**\n", pd.Series(gates).to_frame("pass").to_markdown(),
      "\n## Results\n", res.round(3).to_markdown(index=False), "\n## R per year (picks)\n", yrs.to_markdown()] + md_extra
(config.REPORTS / "btc_triad_p2.md").write_text("\n".join(md), encoding="utf-8")
print(res.round(3).to_string())
print(yrs.to_string())
print(gates, verdict)
