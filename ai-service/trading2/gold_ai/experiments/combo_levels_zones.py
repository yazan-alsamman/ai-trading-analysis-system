"""LEVELS + zones v2 combined, in detail, on LEVELS' clean period only (book cut 2025-06-30, as agreed).

Zones setup: v2, monthly model W6 pred > 0.1, H1 trend filter, base exits, max 3 open, 1R per trade.
LEVELS: T12 book P1 as written (weight 1 or 2 R per trade).
Combined = both run side by side on one account, each trade at its own risk (no extra cap).
Run: python -m gold_ai.experiments.combo_levels_zones -> gold_ai/reports/combo_levels_zones.txt, .json
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..settings import PKG, REPORTS
from .zones_build import DATASETS, KEY, PURPOSE
from .zones_model import take

BOOK = PKG.parent / "research" / "trials" / "out" / "t12_engine_trades.parquet"
PERIODS = {"2019-2023": ("2019-01-01", "2023-12-31"), "2024-2025H1": ("2024-01-01", "2025-06-30"),
           "ALL 2019-2025H1": ("2019-01-01", "2025-06-30")}


def load_trades() -> pd.DataFrame:
    t = pd.read_parquet(DATASETS / "zones_v2" / "manage.parquet")
    k = t[take(t, ((t.pred_w6 > 0.1) & (t.side * t.slope_h1 > 0)).to_numpy())].copy()
    idx = load_m1(through="SEMI_HOLDOUT", key=KEY, purpose=PURPOSE + " (combo with LEVELS)").index
    z = pd.DataFrame({"engine": "ZONES", "day": pd.to_datetime(k.tday), "entry": pd.to_datetime(k.t_dec),
                      "exit": idx[k.xi_base.to_numpy()], "side": k.side, "w": 1.0, "r": k.r_base, "pnl": k.r_base,
                      "kind": k.kind})
    L = pd.read_parquet(BOOK)
    L = L[L.src == "P1"]
    lv = pd.DataFrame({"engine": "LEVELS", "day": pd.to_datetime(L.day), "entry": L.entry_time, "exit": L.exit_time,
                       "side": L.side, "w": L.w, "r": L.r, "pnl": L.r * L.w, "kind": "break"})
    return pd.concat([z, lv], ignore_index=True)


def max_open_risk(tr: pd.DataFrame) -> float:
    ev = pd.concat([pd.DataFrame({"t": tr.entry, "d": tr.w}), pd.DataFrame({"t": tr.exit, "d": -tr.w})])
    ev = ev.sort_values(["t", "d"])
    return float(ev.d.cumsum().max()) if len(ev) else 0.0


def summary(tr: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    d = tr.groupby("day")["pnl"].sum().reindex(days, fill_value=0.0)
    traded = d[d.index.isin(tr.day.unique())]
    wins, losses = tr.pnl[tr.pnl > 0], tr.pnl[tr.pnl <= 0]
    mo = d.groupby(d.index.to_period("M")).sum()
    run = worst = 0
    for v in traded.to_numpy():
        run = run + 1 if v < 0 else 0
        worst = max(worst, run)
    top10 = d.sort_values(ascending=False).head(10).sum()
    yrs = len(days) / 252
    return {
        "trades": len(tr), "trades_per_day": len(tr) / len(days), "days_with_trade_%": 100 * len(traded) / len(days),
        "R_per_trade": tr.pnl.mean(), "R_per_risk_unit": tr.pnl.sum() / tr.w.sum(), "win_rate_%": 100 * (tr.pnl > 0).mean(),
        "avg_win_R": wins.mean(), "avg_loss_R": losses.mean(), "profit_factor": wins.sum() / -losses.sum(),
        "total_R": d.sum(), "R_per_year": d.sum() / yrs, "sharpe_daily": d.mean() / d.std() * np.sqrt(252),
        "sortino": d.mean() / d[d < 0].std() * np.sqrt(252), "pos_days_%": 100 * (traded > 0).mean(),
        "pos_months_%": 100 * (mo > 0).mean(), "best_day_R": d.max(), "worst_day_R": d.min(),
        "top10_days_share_%": 100 * top10 / d.sum() if d.sum() > 0 else np.nan, "R_without_top10": d.sum() - top10,
        "max_drawdown_R": (d.cumsum() - d.cumsum().cummax()).min(), "longest_losing_streak_days": worst,
        "max_open_risk_R": max_open_risk(tr), "buy_share_%": 100 * (tr.side > 0).mean(),
        "buy_R": tr.pnl[tr.side > 0].mean(), "sell_R": tr.pnl[tr.side < 0].mean(),
    }


def main() -> None:
    tr = load_trades()
    cal = pd.read_parquet(DATASETS / "zones_v2" / "manage.parquet", columns=["tday"])
    alldays = pd.DatetimeIndex(sorted(pd.to_datetime(cal.tday).unique()))
    out, lines = {}, []
    for pn, (a, z) in PERIODS.items():
        days = alldays[(alldays >= a) & (alldays <= z)]
        q = tr[(tr.day >= a) & (tr.day <= z)]
        tab = {}
        for name, sub in (("ZONES", q[q.engine == "ZONES"]), ("LEVELS", q[q.engine == "LEVELS"]), ("COMBINED", q)):
            tab[name] = summary(sub, days)
        dz = q[q.engine == "ZONES"].groupby("day").pnl.sum().reindex(days, fill_value=0.0)
        dl = q[q.engine == "LEVELS"].groupby("day").pnl.sum().reindex(days, fill_value=0.0)
        both = (dz != 0) & (dl != 0)
        zs = q[q.engine == "ZONES"].groupby("day").side.mean()
        ls = q[q.engine == "LEVELS"].groupby("day").side.mean()
        common = zs.index.intersection(ls.index)
        eq = dz / dz.std() + dl / dl.std()
        rel = {"corr_daily": dz.corr(dl), "corr_monthly": dz.resample("ME").sum().corr(dl.resample("ME").sum()),
               "days_both_traded": int(both.sum()), "corr_on_both_days": dz[both].corr(dl[both]),
               "both_lose_same_day_%": 100 * ((dz < 0) & (dl < 0))[both].mean(),
               "opposite_direction_days": int((np.sign(zs[common]) * np.sign(ls[common]) < 0).sum()),
               "sharpe_equal_vol_mix": eq.mean() / eq.std() * np.sqrt(252)}
        out[pn] = {"engines": tab, "relation": rel}
        T = pd.DataFrame(tab)
        lines.append(f"===== {pn} ({len(days)} trading days) =====\n{T.round(3).to_string()}\n")
        lines.append("relation: " + ", ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}" for k, v in rel.items()) + "\n")
        if pn == "2024-2025H1":
            mo = pd.DataFrame({"ZONES": dz.resample("ME").sum(), "LEVELS": dl.resample("ME").sum()})
            mo["COMBINED"] = mo.sum(axis=1)
            mo["ZONES_n"] = q[q.engine == "ZONES"].groupby(q.day.dt.to_period("M")).size().to_numpy() if False else \
                q[q.engine == "ZONES"].groupby(q.day.dt.to_period("M").dt.to_timestamp("M")).size().reindex(mo.index.normalize(), fill_value=0).to_numpy()
            mo["LEVELS_n"] = q[q.engine == "LEVELS"].groupby(q.day.dt.to_period("M").dt.to_timestamp("M")).size().reindex(mo.index.normalize(), fill_value=0).to_numpy()
            mo.index = mo.index.strftime("%Y-%m")
            lines.append("monthly R and trades\n" + mo.round(1).to_string() + "\n")
            out[pn]["monthly"] = mo.round(2).reset_index(names="month").to_dict("records")
            yr = pd.DataFrame({"ZONES": dz, "LEVELS": dl})
    for pn, (a, z) in {"by year": ("2019-01-01", "2025-06-30")}.items():
        days = alldays[(alldays >= a) & (alldays <= z)]
        q = tr[(tr.day >= a) & (tr.day <= z)]
        y = q.groupby([q.day.dt.year, "engine"]).pnl.agg(["size", "mean", "sum"]).unstack("engine")
        y[("sum", "COMBINED")] = y[("sum", "ZONES")] + y[("sum", "LEVELS")]
        lines.append("by year (2025 = Jan-Jun)\n" + y.round(3).to_string() + "\n")
        out["by_year"] = {str(i): {f"{a_}_{b_}": float(v) for (a_, b_), v in r.items()} for i, r in y.iterrows()}
    txt = "\n".join(lines)
    (REPORTS / "combo_levels_zones.txt").write_text(txt, encoding="utf-8")
    (REPORTS / "combo_levels_zones.json").write_text(json.dumps(out, default=float, indent=1), encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
