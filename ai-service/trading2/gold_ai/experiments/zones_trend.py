"""Trend filter on zones v2 (owner choice 2026-12-11). Keeps only trades in the direction of the trend.

Two trend definitions, both known at the decision minute:
  H1: slope of the EMA50 of completed H1 closes over the last 6 hours.
  H4: slope of the EMA50 of completed H4 closes over the last 6 H4 bars (24 hours).
A trade is "with trend" when side * slope > 0. Applied on top of the existing monthly-model predictions
(no retraining) and on all trades without a model.
Run: python -m gold_ai.experiments.zones_trend -> gold_ai/reports/zones_v2_trend.txt
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.bars import build_tf, load_m1
from ..labeling.sampler import prepare_bars
from ..settings import REPORTS
from .zones_build import DATASETS, KEY, PURPOSE
from .zones_detail import stats
from .zones_model import take

POLICIES = {"no model": (None, None), "W6 thr0.1": ("pred_w6", 0.1), "W12 thr0.0": ("pred_w12", 0.0)}
PERIODS = {"2018-2023": ("2018-01", "2023-12"), "2024-2026/11": ("2024-01", "2026-11"), "last12m": ("2025-11", "2026-11")}


def slope_at(close: pd.Series, avail: pd.DatetimeIndex, span: int, lag: int, t_dec: pd.Series) -> np.ndarray:
    e = close.ewm(span=span, adjust=False).mean()
    s = (e - e.shift(lag)).to_numpy()
    av = avail.as_unit("ns").asi8
    pos = np.searchsorted(av, pd.DatetimeIndex(t_dec).as_unit("ns").asi8, side="right") - 1
    out = np.full(len(t_dec), np.nan)
    ok = pos >= 0
    out[ok] = s[pos[ok]]
    return out


def main() -> None:
    tr = pd.read_parquet(DATASETS / "zones_v2" / "preds.parquet")
    b = prepare_bars(load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE + " (trend filter)"))
    h1 = b["close"].resample("1h").last().dropna()
    h4 = build_tf(b[["open", "high", "low", "close", "tick_volume", "spread_f", "srv"]], "H4")
    tr["slope_h1"] = slope_at(h1, h1.index + pd.Timedelta(hours=1), 50, 6, tr["t_dec"])
    tr["slope_h4"] = slope_at(h4["close"], pd.DatetimeIndex(h4["avail_utc"]), 50, 6, tr["t_dec"])
    tr["tday"] = pd.to_datetime(tr["tday"])
    allday = pd.DatetimeIndex(sorted(tr["tday"].unique()))
    filters = {"none": np.ones(len(tr), bool),
               "H1 with": (tr.side * tr.slope_h1 > 0).to_numpy(),
               "H4 with": (tr.side * tr.slope_h4 > 0).to_numpy(),
               "H1 against": (tr.side * tr.slope_h1 < 0).to_numpy()}
    rows, lines = [], []
    for pol, (col, thr) in POLICIES.items():
        base = np.ones(len(tr), bool) if col is None else (tr[col] > thr).to_numpy()
        for fn, fm in filters.items():
            k_all = tr[take(tr, base & fm)]
            for pn, (a, z) in PERIODS.items():
                k = k_all[(k_all.month >= pd.Period(a)) & (k_all.month <= pd.Period(z))]
                days = allday[(allday >= pd.Period(a).start_time) & (allday <= pd.Period(z).end_time)]
                st = stats(k, days)
                st.update({"buy_R": k.loc[k.side > 0, "r"].mean(), "sell_R": k.loc[k.side < 0, "r"].mean(),
                           "buy_share": (k.side > 0).mean(),
                           "pos_months": (k.groupby("month")["r"].sum() > 0).mean()})
                rows.append({"policy": pol, "filter": fn, "period": pn, **st})
            yr = k_all[k_all.month >= pd.Period("2018-01")].groupby(k_all.tday.dt.year)["r"].agg(["size", "mean", "sum"])
            lines.append(f"{pol} | {fn}: by year\n{yr.round(3).to_string()}\n")
    R = pd.DataFrame(rows)
    cols = ["policy", "filter", "period", "trades", "R_trade", "total_R", "pos_days", "pos_months", "top10_share",
            "R_without_top10", "max_dd", "buy_share", "buy_R", "sell_R"]
    txt = R[cols].round(3).to_string() + "\n\n" + "\n".join(lines)
    (REPORTS / "zones_v2_trend.txt").write_text(txt, encoding="utf-8")
    R.to_csv(REPORTS / "zones_v2_trend.csv", index=False)
    print(R[cols].round(3).to_string())


if __name__ == "__main__":
    main()
