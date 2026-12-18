"""BOOK5 alone, TRIAD alone and REF (BOOK5 + TRIAD), side by side on several windows + each engine + FORWARD.
Information only; nothing is chosen. Same construction as unified_scorecard.reference / fwd_run.book5_daily."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import load
from .fwd_run import book5_daily, equal_risk, OURS, TRI, ref_daily
from .ref_full_detail import WINS, book_card
from ..settings import REPORTS
from .unified_scorecard import trades, END

KEEP = ["Sharpe", "Sharpe w/o best 10 days", "total book R", "maxDD (book R)", "maxDD / annual vol", "total / maxDD",
        "best 10 days % of total", "winning days %", "winning months", "worst month", "worst month / annual vol",
        "longest under water (days)"]


def triad_daily(T: dict, days) -> pd.Series:
    D = pd.DataFrame({n: T[n].groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n in TRI})
    full = (D * pd.Series(TRI)).sum(1); a = D["T_LEVELS"] + 0.5 * D["T_TREND"]
    return pd.concat([a[a.index < "2025-01-01"], full[full.index >= "2025-01-01"]])   # TRIAD used SWARM from 2025 only


def series(T, end):
    days = pd.bdate_range("2018-01-01", end)
    return {"BOOK5": book5_daily(T, days), "TRIAD": triad_daily(T, days), "REF": ref_daily(T, days)}


def main() -> None:
    b = load(); T = trades(b); S = series(T, END)
    rows = []
    for w, (a, z) in WINS.items():
        for n, x in S.items():
            c = book_card(x[(x.index >= a) & (x.index <= z)]); rows.append({"window": w, "book": n, **{k: c[k] for k in KEEP}})
        m = (S["BOOK5"].index >= a) & (S["BOOK5"].index <= z)
        rows.append({"window": w, "book": "corr BOOK5~TRIAD", "Sharpe": S["BOOK5"][m].corr(S["TRIAD"][m])})
    pd.DataFrame(rows).to_csv(REPORTS / "b5t_books.csv", index=False)
    yr = pd.DataFrame({n: x.groupby(x.index.year).apply(lambda v: v.mean() / v.std() * np.sqrt(252)) for n, x in S.items()})
    yt = pd.DataFrame({n: x.groupby(x.index.year).sum() for n, x in S.items()})
    yr.join(yt, rsuffix="_R").loc[2019:].to_csv(REPORTS / "b5t_years.csv")
    t = {n: x[(x.index >= "2025-07-01") & (x.index <= END)] for n, x in S.items()}
    pd.DataFrame({n: x.groupby(x.index.to_period("M")).sum() for n, x in t.items()}).to_csv(REPORTS / "b5t_months_test.csv")
    er = []
    for w, (a, z) in WINS.items():
        days = pd.bdate_range(a, min(pd.Timestamp(z), END))
        for n, d in T.items():
            d = d[(d["t"] >= a) & (d["t"] <= z) & (d["t"].dt.dayofweek < 5)]   # the book drops weekend-dated (TRIAD NY-date) trades
            if not len(d):
                continue
            x = d.groupby("t")["r"].sum().reindex(days, fill_value=0.0); act = (x != 0).sum()
            er.append({"window": w, "engine": n, "book": "TRIAD" if n in TRI else "BOOK5", "trades": len(d), "per day": len(d) / len(days),
                       "R/trade": d["r"].mean(), "win %": 100 * (d["r"] > 0).mean(), "total R": d["r"].sum(),
                       "Sharpe alone": x.mean() / x.std() * np.sqrt(252), "active days %": 100 * act / len(days)})
    pd.DataFrame(er).to_csv(REPORTS / "b5t_engines.csv", index=False)
    # BOOK5 internal weights (test)
    days = pd.bdate_range("2018-01-01", END)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    from .ref_full_detail import eq_w
    D = pd.DataFrame({n: d.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, d in T.items()})
    W = eq_w(D, start, OURS, "2024-01"); W = W[W.index >= "2025-07-01"]
    W.agg(["min", "mean", "max"]).T.to_csv(REPORTS / "b5t_book5_weights_test.csv")
    # FORWARD (2026-11-06 .. 2026-12-11): history + the runners' new trades
    N = pd.read_parquet("D:/forward_sandbox/runs/forward/ref_new_trades.parquet"); hist = pd.Timestamp("2026-11-05"); end = pd.Timestamp("2026-12-11")
    TF = {n: pd.concat([d[d["t"] <= hist][["t", "r"]], N[(N["engine"] == n) & (N["t"] > hist) & (N["t"] <= end)][["t", "r"]]]) for n, d in T.items()}
    SF = series(TF, end); W = pd.bdate_range("2026-11-06", end); fr = []
    for n, x in SF.items():
        f = x.reindex(W); mo = f.groupby(f.index.to_period("M")).sum()
        fr.append({"book": n, "Sharpe": f.mean() / f.std() * np.sqrt(252), "total": f.sum(), "Nov 6-30": mo.iloc[0], "Dec 1-11": mo.iloc[1],
                   "winning days %": 100 * (f[f != 0] > 0).mean(), "worst day": f.min()})
    fr.append({"book": "corr BOOK5~TRIAD", "Sharpe": SF["BOOK5"].reindex(W).corr(SF["TRIAD"].reindex(W))})
    pd.DataFrame(fr).to_csv(REPORTS / "b5t_forward.csv", index=False)
    print("done")


if __name__ == "__main__":
    main()
