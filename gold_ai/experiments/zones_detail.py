"""Details of the zones v2 trades the monthly model takes: day concentration, buy/sell, bounce/break, exits, sessions.
Run: python -m gold_ai.experiments.zones_detail v2 -> gold_ai/reports/zones_v2_detail.txt
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .zones_build import DATASETS
from .zones_model import take

POLICIES = {"W6 thr0.1": ("pred_w6", 0.1), "W12 thr0.0": ("pred_w12", 0.0)}
PERIODS = {"2024-2026/11": ("2024-01", "2026-11"), "last12m": ("2025-11", "2026-11")}


def stats(k: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    d = k.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
    traded = d[d.index.isin(pd.to_datetime(k["tday"].unique()))]
    top10 = d.sort_values(ascending=False).head(10).sum()
    worst10 = d.sort_values().head(10).sum()
    wins, losses = k.loc[k.r > 0, "r"], k.loc[k.r <= 0, "r"]
    run, worst_run = 0, 0
    for v in traded.to_numpy():
        run = run + 1 if v < 0 else 0
        worst_run = max(worst_run, run)
    return {"trades": len(k), "total_R": d.sum(), "R_trade": k.r.mean(), "win_rate": (k.r > 0).mean(),
            "avg_win": wins.mean(), "avg_loss": losses.mean(), "pf": wins.sum() / -losses.sum(),
            "traded_days": len(traded), "pos_days": (traded > 0).mean(), "top10_share": top10 / d.sum() if d.sum() > 0 else np.nan,
            "R_without_top10": d.sum() - top10, "worst10_days": worst10, "max_losing_streak_days": worst_run,
            "max_dd": (d.cumsum() - d.cumsum().cummax()).min()}


def main(name: str = "v2") -> None:
    tr = pd.read_parquet(DATASETS / f"zones_{name}" / "preds.parquet")
    tr["tday"] = pd.to_datetime(tr["tday"])
    allday = pd.DatetimeIndex(sorted(tr["tday"].unique()))
    tr["dir"] = np.where(tr.side > 0, "buy", "sell")
    tr["session"] = pd.cut(pd.to_datetime(tr.t_dec).dt.tz_convert("America/New_York").dt.hour,
                           [-1, 2, 7, 11, 16, 24], labels=["Asia(00-03)", "London(03-08)", "NY am(08-12)", "NY pm(12-17)", "Evening(17-24)"])
    tr["exit"] = tr["why"].map({0: "stop", 1: "target", 2: "time"})
    out = []
    for pol, (col, thr) in POLICIES.items():
        k_all = tr[take(tr, (tr[col] > thr).to_numpy())]
        for pn, (a, z) in PERIODS.items():
            k = k_all[(k_all.month >= pd.Period(a)) & (k_all.month <= pd.Period(z))]
            days = allday[(allday >= pd.Period(a).start_time) & (allday <= pd.Period(z).end_time)]
            out.append(f"===== {pol} | {pn} =====")
            out.append(pd.Series(stats(k, days)).round(3).to_string())
            for g in ("dir", "kind", "exit", "session"):
                t = k.groupby(g, observed=True)["r"].agg(n="size", R_trade="mean", total="sum", win=lambda x: (x > 0).mean())
                out.append(f"\n-- by {g}\n{t.round(3).to_string()}")
            t = k.groupby(["dir", "kind"])["r"].agg(n="size", R_trade="mean", total="sum")
            out.append(f"\n-- by dir x kind\n{t.round(3).to_string()}")
            mo = k.groupby("month")["r"].agg(n="size", total="sum")
            mo["buy"] = k[k.side > 0].groupby("month")["r"].sum()
            mo["sell"] = k[k.side < 0].groupby("month")["r"].sum()
            out.append(f"\n-- by month\n{mo.fillna(0).round(1).to_string()}\n")
    txt = "\n".join(out)
    (REPORTS / f"zones_{name}_detail.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "v2")
