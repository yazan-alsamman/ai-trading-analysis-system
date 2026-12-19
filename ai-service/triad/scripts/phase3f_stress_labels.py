"""Phase 3f: (a) cost stress test of v1.1, (b) model labels aimed at the big winners.

v1.1 = level breaks, stop 1.5×H1 ATR, no TP, exit 5 min before USD high news or 16:55 NY,
model top 5% (threshold from OOS 2019–22), up to 3 open positions.
(b) compares the Phase 3 label (r > 0) with r > 1R and a regressor on clipped R; chosen on OOS 2019–22.
"""
from dataclasses import replace

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import context_arrays, event_features, next_news_utc
from tsr.levels import build_levels, htf_atr
from tsr.portfolio import period_stats, run_portfolio
from tsr.setups import LEVEL_GROUPS, level_events, make_orders

TEST_YEARS = list(range(2019, 2026))
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
GROUP_CODE = {g: n for n, g in enumerate(LEVEL_GROUPS)}
PARAMS = dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=300,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)

bars = load_bars("XAUUSD")
lv = build_levels(bars)
atr_h1 = htf_atr(bars, "1h", 24)
arr = context_arrays(bars, lv)
cal = cal_mod.load()
ev = level_events(bars, lv)
ev = ev[ev.kind.str.startswith("break")].copy()
ev["breaks_before"] = ev.sort_values("i").groupby("day").cumcount()
o = make_orders(bars, ev, "break", 1.5 * atr_h1, np.nan, 0)
o = o.merge(ev[["i", "level_col", "kind", "breaks_before"]].rename(columns={"i": "sig_i"}),
            on=["sig_i", "level_col", "kind"], how="left")
sig_ts = bars.index[o.sig_i.to_numpy()]
fe = pd.DatetimeIndex(o.force_exit_ts)
nxt = next_news_utc(cal, sig_ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
o["force_exit_ts"] = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
X_all = event_features(arr, o.sig_i.to_numpy(), o.side.to_numpy(), o.level.to_numpy(),
                       o.group.map(GROUP_CODE).to_numpy(), o.breaks_before.to_numpy())

t_all = simulate(bars, o, COST)
keep = t_all.filled.to_numpy()
t = t_all[keep].reset_index(drop=True)
X = X_all[keep].reset_index(drop=True)
year = t.entry_time.dt.year.clip(upper=2025).to_numpy()
period = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")


def walk_forward(make_model, target) -> np.ndarray:
    p = np.full(len(t), np.nan)
    for Y in TEST_YEARS:
        tr, te = year < Y, year == Y
        m = make_model().fit(X[tr], target[tr])
        p[te] = m.predict_proba(X[te])[:, 1] if hasattr(m, "predict_proba") else m.predict(X[te])
    return p


def v11(trades: pd.DataFrame, score: np.ndarray, q: float = 0.95) -> pd.DataFrame:
    tt = trades.assign(p_raw=score, period=period).dropna(subset=["p_raw"])
    thr = tt.loc[tt.period == "OOS 2019-22", "p_raw"].quantile(q)
    return run_portfolio(tt[tt.p_raw >= thr], bars, COST, max_pos=3, direction="any")


def table(d: pd.DataFrame, name: str) -> list[dict]:
    return [{"variant": name, "period": per, **period_stats(g)} for per, g in d.groupby("period")]


# ---- (b) labels
labels = {
    "classifier r > 0 (v1.1)": (lambda: LGBMClassifier(**PARAMS), (t.r > 0).astype(int).to_numpy()),
    "classifier r > 1R": (lambda: LGBMClassifier(**PARAMS), (t.r > 1).astype(int).to_numpy()),
    "classifier r > 2R": (lambda: LGBMClassifier(**PARAMS), (t.r > 2).astype(int).to_numpy()),
    "regressor on R (clipped −1.2..4)": (lambda: LGBMRegressor(**PARAMS), t.r.clip(-1.2, 4).to_numpy()),
}
scores, rows_b = {}, []
for name, (mk, target) in labels.items():
    scores[name] = walk_forward(mk, target)
    rows_b += table(v11(t, scores[name]), name)
lab = pd.DataFrame(rows_b).pivot_table(index="variant", columns="period",
                                       values=["avg_r", "t_stat", "total_r", "max_dd_r", "ret_over_dd", "trades"], sort=False)
lab.columns = [f"{a} {b}" for a, b in lab.columns]

# ---- (a) cost stress on the v1.1 selection (same entries, harsher fills)
base_score = scores["classifier r > 0 (v1.1)"]
STRESS = {
    "FxPro Raw (base)": COST,
    "harsh: +$0.15 spread, $0.10 mkt / $0.20 stop slip": replace(COST, spread_add=0.15, slip_market=0.10, slip_stop=0.20),
    "very harsh: 1.5× spread +$0.25, $0.20 / $0.40 slip": replace(COST, spread_mult=1.5, spread_add=0.25,
                                                                   slip_market=0.20, slip_stop=0.40),
    "Standard acct (no commission, +$0.30 spread)": replace(COST, commission_per_lot_side=0.0, spread_add=0.35),
}
tt = t.assign(p_raw=base_score, period=period).dropna(subset=["p_raw"])
sel = tt[tt.p_raw >= tt.loc[tt.period == "OOS 2019-22", "p_raw"].quantile(0.95)]
rows_a = []
for name, cm in STRESS.items():
    ts = simulate(bars, o.loc[o.index[keep]].reset_index(drop=True).loc[sel.index], cm)
    ts["p_raw"], ts["period"] = sel.p_raw.to_numpy(), sel.period.to_numpy()
    rows_a += table(run_portfolio(ts[ts.filled], bars, cm, 3, "any"), name)
st = pd.DataFrame(rows_a).pivot_table(index="variant", columns="period", values=["avg_r", "total_r", "max_dd_r"], sort=False)
st.columns = [f"{a} {b}" for a, b in st.columns]

# confidence buckets inside the v1.1 selection (calibrated label: r > 0)
sel_d = v11(t, base_score)
md = ["# Phase 3f: cost stress test and label variants for v1.1\n",
      "## (a) Cost stress (same v1.1 entries, worse fills)\n", st.round(3).to_markdown(),
      "\n## (b) Model target variants (top 5%, up to 3 positions)\n", lab.round(3).to_markdown()]
(config.REPORTS / "phase3f_stress_labels.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
