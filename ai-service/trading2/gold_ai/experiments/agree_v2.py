"""Plan AGREE_SELECTOR_V2_PLAN.md: reweight confirmed trades within each engine-day (daily weight sum unchanged)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .agree_selector import ENG_A, label
from .book_triad import END, st
from .cand_lab import load
from .new_engine_screen import equal_risk
from .trend_filter import OURS, TRI, trades

PLAN = PKG / "plans" / "AGREE_SELECTOR_V2_PLAN.md"


def weights(d: pd.DataFrame, arm: str) -> np.ndarray:
    if arm == "BASE":
        return np.ones(len(d))
    raw = np.where(d["cls"] == "confirmed", 2.0, np.where(d["cls"] == "conflict", 0.0 if arm == "RW_C" else 1.0, 1.0))
    g = pd.DataFrame({"t": d["t"].to_numpy(), "w": raw})
    n = g.groupby("t")["w"].transform("size").to_numpy(); s = g.groupby("t")["w"].transform("sum").to_numpy()
    return np.where(s > 0, raw * n / np.where(s > 0, s, 1), 0.0)


def main() -> None:
    sha = verify(PLAN)
    log_run("AGREE_V2", "started", plan=sha[:12])
    b = load(); T = trades(b)
    ix = b.index.as_unit("ns").asi8
    for n in T:
        T[n]["ns"] = ix[T[n]["pos"].to_numpy()]
    LA = label(T, ENG_A, None)
    LB = label(T, OURS + list(TRI), pd.Timestamp("2025-01-01"))
    days = pd.bdate_range("2018-01-01", END)
    kA = (days >= "2019-01-01") & (days <= "2023-12-31"); kB = (days >= "2025-07-01") & (days <= END)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    yr = []
    for w, L, (a, z) in (("A", LA, ("2019-01-01", "2023-12-31")), ("B", LB, ("2024-01-01", END))):
        x = pd.concat([d.assign(engine=n) for n, d in L.items()])
        x = x[(x["t"] >= a) & (x["t"] <= z)]
        g = x.groupby([x["t"].dt.year, "cls"])["r"].mean().unstack()
        g["confirmed_minus_alone"] = g["confirmed"] - g["alone"]
        yr.append(g.assign(window=w))
    Y = pd.concat(yr)
    rows = []
    for arm in ("BASE", "RW", "RW_C"):
        def daily(L):
            return pd.DataFrame({n: pd.Series(d["r"].to_numpy() * weights(d, arm), index=d["t"]).groupby(level=0).sum()
                                 .reindex(days, fill_value=0.0) for n, d in L.items()})
        DB = daily(LB)
        b5 = equal_risk(DB, start, OURS, "2024-01")
        tri = (DB[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
        sB = equal_risk(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")},
                        ["BOOK5", "TRIAD"], "2024-01")
        DA = daily(LA)
        oA = equal_risk(DA, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
        sA = equal_risk(pd.DataFrame({"OURS": oA, "TRIAD": DA["T_LEVELS"] + 0.5 * DA["T_TREND"]}),
                        {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
        for w, s, k in (("A", sA, kA), ("B", sB, kB)):
            rows.append({"arm": arm, "window": w, **st(s[k]), "total": s[k].sum()})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "agree_v2.csv", index=False); Y.to_csv(REPORTS / "agree_v2_by_year.csv")
    pd.set_option("display.width", 260)
    print(Y.round(3).to_string()); print(R.round(3).to_string(index=False))
    S = R.pivot(index="arm", columns="window", values="dSharpe"); Tp = R.pivot(index="arm", columns="window", values="top10%")
    base = S.loc["BASE"]; ok = []
    for a in S.index.drop("BASE"):
        ca = S.loc[a, "A"] >= base["A"] + 0.10 and S.loc[a, "B"] >= base["B"]
        cb = S.loc[a, "B"] >= base["B"] + 0.10 and S.loc[a, "A"] >= base["A"]
        if (ca or cb) and Tp.loc[a, "B"] <= Tp.loc["BASE", "B"] + 3:
            ok.append(a)
    ch = max(ok, key=lambda a: S.loc[a, "B"]) if ok else None
    print("PASSING:", ok, "| CHOSEN:", ch or "none -> BOOK5 as is, agreement closed")
    log_run("AGREE_V2", "finished", plan=sha[:12], chosen=str(ch))


if __name__ == "__main__":
    main()
