"""Phase 3: context features + walk-forward meta-model on level BREAK events.

For each test year Y (2019 → 2025, with 2026-01 folded into 2025) the model is trained only on
trades that entered before Y. The probability calibrator and the selection thresholds are fitted
on the 2019–2022 out-of-sample predictions only, then applied unchanged to 2023 → 2026-01-09.
The lockbox is not touched.
"""
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.isotonic import IsotonicRegression

from tsr import config
from tsr.backtest import one_at_a_time, simulate
from tsr.costs import GOLD_FXPRO_RAW as COST
from tsr.data import load_bars
from tsr.features import context_arrays, event_features
from tsr.levels import build_levels, htf_atr
from tsr.metrics import summary
from tsr.setups import LEVEL_GROUPS, level_events, make_orders

SPECS = {
    "intraday": dict(k=1.5, tp_r=2.0, time_stop=0),
    "scalp": dict(k=0.8, tp_r=1.5, time_stop=180),
}
TEST_YEARS = list(range(2019, 2026))
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")  # calibration / threshold fitting uses OOS before this
GROUP_CODE = {g: n for n, g in enumerate(LEVEL_GROUPS)}
MODEL = dict(n_estimators=400, learning_rate=0.02, num_leaves=15, min_child_samples=300,
             subsample=0.8, subsample_freq=1, colsample_bytree=0.7, reg_lambda=10.0, verbose=-1)

bars = load_bars("XAUUSD")
lv = build_levels(bars)
atr_h1 = htf_atr(bars, "1h", 24)
arr = context_arrays(bars, lv)
ev = level_events(bars, lv)
ev = ev[ev.kind.str.startswith("break")].copy()
ev["breaks_before"] = ev.sort_values("i").groupby("day").cumcount()
recent_atr = atr_h1[atr_h1.index >= atr_h1.index[-1] - pd.Timedelta(days=182)].median()


def fmt(s: pd.Series) -> dict:
    return {"trades": int(s.get("trades", 0)), "win_rate": s.get("win_rate"), "avg_r": s.get("avg_r"),
            "t_stat": s.get("t_stat"), "pf": s.get("profit_factor"), "max_dd_r": s.get("max_dd_r")}


md = ["# Phase 3: context features + walk-forward meta-model on level breaks\n",
      "Training for year Y uses only trades before Y. The calibrator and thresholds are fitted on the "
      "2019–2022 out-of-sample predictions and applied unchanged to 2023 → 2026-01-09 (VALID).\n"]

for name, spec in SPECS.items():
    o = make_orders(bars, ev, "break", spec["k"] * atr_h1, spec["tp_r"], spec["time_stop"])
    o = o.merge(ev[["i", "level_col", "kind", "breaks_before"]].rename(columns={"i": "sig_i"}),
                on=["sig_i", "level_col", "kind"], how="left")
    t = simulate(bars, o, COST)
    t = t[t.filled].reset_index(drop=True)
    X = event_features(arr, t.sig_i.to_numpy(), t.side.to_numpy(), t.level.to_numpy(),
                       t.group.map(GROUP_CODE).to_numpy(), t.breaks_before.to_numpy())
    y = (t.r > 0).astype(int).to_numpy()
    year = t.entry_time.dt.year.clip(upper=2025).to_numpy()

    t["p_raw"] = np.nan
    imps = []
    for Y in TEST_YEARS:
        tr, te = year < Y, year == Y
        m = LGBMClassifier(**MODEL).fit(X[tr], y[tr])
        t.loc[te, "p_raw"] = m.predict_proba(X[te])[:, 1]
        imps.append(pd.Series(m.booster_.feature_importance("gain"), index=X.columns))
    oos = t[t.p_raw.notna()].copy()
    fit = oos.entry_time < SEL_END
    iso = IsotonicRegression(out_of_bounds="clip").fit(oos.loc[fit, "p_raw"], (oos.loc[fit, "r"] > 0))
    oos["p"] = iso.predict(oos.p_raw)
    oos["period"] = np.where(fit, "OOS 2019-22", "VALID 2023-26")

    # thresholds from the 2019–22 OOS distribution only
    q = {f"top {round(100 * (1 - qq))}%": oos.loc[fit, "p_raw"].quantile(qq) for qq in (0.5, 0.8, 0.9)}
    rule = (X.loc[oos.index, "trend_h1"] > 0) & (X.loc[oos.index, "slope_h4"] > 0)
    filters = {"all breaks": pd.Series(True, index=oos.index), "rule: trend H1 & H4 aligned": rule}
    filters.update({k: oos.p_raw >= v for k, v in q.items()})
    n_days = {p: lv.loc[(lv.index >= pd.Timestamp(f"{2019}-01-01", tz="UTC")) & (lv.index < SEL_END), "day"].nunique()
              if p == "OOS 2019-22" else lv.loc[lv.index >= SEL_END, "day"].nunique() for p in oos.period.unique()}
    rows = []
    for fname, mask in filters.items():
        for per in ["OOS 2019-22", "VALID 2023-26"]:
            sub = oos[mask & (oos.period == per)]
            seq = one_at_a_time(sub.assign(filled=True))
            rows.append({"filter": fname, "period": per, **fmt(summary(sub.assign(filled=True))),
                         "per_day": len(sub) / n_days[per],
                         "1-at-a-time avg_r": summary(seq.assign(filled=True)).get("avg_r"),
                         "1-at-a-time per_day": len(seq) / n_days[per]})
    res = pd.DataFrame(rows)

    # calibration on VALID (calibrator fitted on 2019–22)
    va = oos[oos.period == "VALID 2023-26"]
    bins = pd.cut(va.p, [0, .3, .35, .4, .45, .5, .55, 1.0])
    calib = va.groupby(bins, observed=True).agg(trades=("r", "size"), predicted=("p", "mean"),
                                                actual_win=("r", lambda r: (r > 0).mean()), avg_r=("r", "mean"))

    # yearly view of the top-20% filter
    top = oos[oos.p_raw >= q["top 20%"]]
    yearly = pd.DataFrame({"all_avg_r": oos.groupby(oos.entry_time.dt.year)["r"].mean(),
                           "top20_avg_r": top.groupby(top.entry_time.dt.year)["r"].mean(),
                           "top20_trades": top.groupby(top.entry_time.dt.year).size()})
    by_group = top.groupby(["period", "group"]).agg(trades=("r", "size"), avg_r=("r", "mean")).unstack("period")
    imp = pd.concat(imps, axis=1).mean(axis=1).sort_values(ascending=False)
    imp = (imp / imp.sum()).head(12)

    md += [f"\n## {name.upper()}: stop {spec['k']}×H1 ATR (≈ ${spec['k'] * recent_atr:.0f} today), "
           f"TP {spec['tp_r']}R" + (f", {spec['time_stop']}-min time stop" if spec["time_stop"] else "") +
           f" — {len(t):,} break trades\n",
           "### Filters compared (net R after all costs)\n", res.round(3).to_markdown(index=False),
           "\n### Calibration on VALID: predicted win % vs actual\n", calib.round(3).to_markdown(),
           "\n### Yearly avg R: all breaks vs model top 20%\n", yearly.round(3).to_markdown(),
           "\n### Model top 20% by level group\n", by_group.round(3).to_markdown(),
           "\n### Feature importance (share of gain)\n", imp.round(3).to_frame("share").to_markdown()]
    oos.to_parquet(config.REPORTS / f"phase3_oos_{name}.parquet")

(config.REPORTS / "phase3_meta.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
