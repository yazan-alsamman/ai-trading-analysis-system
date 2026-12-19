"""Quick check rerun on universe v2 (exact mapping, one row per trade, own labels excluded). 2019-2023 only."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .cand_families2 import trend_sign
from .cand_lab import load
from .unified_quickcheck import day_ic
from .unified_universe import agreement, exact_check, universe

A0, A1 = "2019-01-01", "2023-12-31"
import sys
VERSION = sys.argv[1] if len(sys.argv) > 1 else "v3"


def main() -> None:
    b = load()
    print("pad-mapped rows in v1:", exact_check(b), flush=True)
    rep = {}
    T = universe(b, VERSION, rep)
    print("version", VERSION, rep, flush=True)
    print("trades:", len(T), "| multi-label trades:", int((T["nlab"] > 1).sum()), flush=True)
    T = agreement(b, T)
    T["t"] = pd.to_datetime(b["tday"].to_numpy()[T["pos"]])
    T["trend"] = T["side"].to_numpy() * trend_sign(b, "4h")[T["pos"]]
    X = T[(T["t"] >= A0) & (T["t"] <= A1)].copy()
    rows = []
    for f in ["same30", "opp30", "net30", "nlab", "trend"]:
        rows.append({"feature": f, "IC_day": day_ic(X, f, ["t"]), "IC_family_day": day_ic(X, f, ["t", "family"])})
    R = pd.DataFrame(rows)
    yr = {y: round(day_ic(g, "net30", ["t", "family"]), 4) for y, g in X.groupby(X["t"].dt.year)}
    X["r_dm"] = X["r"] - X.groupby("family")["r"].transform("mean")
    X["bucket"] = pd.cut(X["net30"], [-99, -3, -1, 0, 2, 5, 99], labels=["<=-3", "-2..-1", "0", "1..2", "3..5", ">=6"])
    bk = X.groupby("bucket", observed=True).agg(trades=("r", "size"), r_minus_family_mean=("r_dm", "mean"))
    txt = "\n\n".join([R.round(4).to_string(index=False), "net30 IC per family-day by year: " + str(yr), bk.round(4).to_string()])
    print(txt)
    R.to_csv(REPORTS / f"unified_quickcheck2_{VERSION}.csv", index=False)
    (REPORTS / f"unified_quickcheck2_{VERSION}_log.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
