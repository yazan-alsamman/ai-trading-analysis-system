"""Per-family exit choice, walk-forward (owner 2026-12-12): every 6 months each family takes the stop/target combo
with the best daily Sharpe over the previous 12 months (menu: 3 stops x 4 targets, 'no target' excluded).
Fewer than 40 trades in the window -> the combo that was best for all families together in that window.
Evaluated 2024-01 .. 2026-11 against fixed combos. Reads datasets/exit_lab/exits_all.parquet."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .exit_lab import OUT

MENU_T = ["level", "room50", "fix15", "partial"]


def dsharpe(q: pd.DataFrame, days: pd.DatetimeIndex) -> float:
    d = q.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
    return float(d.mean() / d.std() * np.sqrt(252)) if d.std() > 0 else -np.inf


def stats(q: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    d = q.groupby("tday")["r"].sum().reindex(days, fill_value=0.0)
    traded = d[q.groupby("tday").size().reindex(days, fill_value=0) > 0]
    top = traded.sort_values(ascending=False)
    return {"trades": len(q), "per_day": len(q) / len(days), "R/trade": q["r"].mean(), "win%": 100 * (q["r"] > 0).mean(),
            "days+%": 100 * (traded > 0).mean(), "top10%": 100 * top.head(10).sum() / d.sum() if d.sum() > 0 else np.nan,
            "dSharpe": d.mean() / d.std() * np.sqrt(252), "total_R": d.sum()}


def main() -> None:
    ev = pd.read_parquet(OUT / "exits_all.parquet", columns=["tday", "family", "pool", "stop", "target", "r", "m", "side"])
    ev = ev[ev["target"].isin(MENU_T)].copy()
    ev["tday"] = pd.to_datetime(ev["tday"])
    ev["combo"] = ev["stop"] + "|" + ev["target"]
    all_days = pd.DatetimeIndex(sorted(ev["tday"].unique()))
    starts = pd.date_range("2024-01-01", "2026-07-01", freq="6MS")
    chosen, picks = [], []
    for st in starts:
        en = st + pd.DateOffset(months=6)
        tr = ev[(ev["tday"] >= st - pd.DateOffset(months=12)) & (ev["tday"] < st)]
        tdays = all_days[(all_days >= st - pd.DateOffset(months=12)) & (all_days < st)]
        glob = max(tr["combo"].unique(), key=lambda c: dsharpe(tr[tr["combo"] == c], tdays))
        te = ev[(ev["tday"] >= st) & (ev["tday"] < en)]
        for fam, g in tr.groupby("family"):
            n = len(g) / g["combo"].nunique()
            best = glob if n < 40 else max(g["combo"].unique(), key=lambda c: dsharpe(g[g["combo"] == c], tdays))
            picks.append({"from": st.date(), "family": fam, "combo": best, "train_trades": int(n)})
            chosen.append(te[(te["family"] == fam) & (te["combo"] == best)])
    sel = pd.concat(chosen, ignore_index=True)
    days = all_days[(all_days >= "2024-01-01")]
    rows = [{"exit": "per-family walk-forward", **stats(sel, days)}]
    for c in sorted(ev["combo"].unique()):
        q = ev[(ev["combo"] == c) & (ev["tday"] >= "2024-01-01")]
        rows.append({"exit": c, **stats(q, days)})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "exit_choose.csv", index=False)
    P = pd.DataFrame(picks)
    P.to_csv(REPORTS / "exit_choose_picks.csv", index=False)
    pd.set_option("display.width", 220)
    print(R.round(3).to_string(index=False))
    print("\nchosen combos (count over families x half-years):")
    print(P["combo"].value_counts().to_string())
    yr = sel.groupby(sel["tday"].dt.year)["r"].agg(["size", "mean", "sum"])
    print("\nper-family walk-forward by year:\n", yr.round(3).to_string())
    print("\nby pool:\n", sel.groupby("pool")["r"].agg(["size", "mean", "sum"]).round(3).to_string())


if __name__ == "__main__":
    main()
