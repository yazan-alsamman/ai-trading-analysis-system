"""Foundation check 5: does universe v2 contain the trades each engine actually takes (BOOK5 + TRIAD)?
Match on (entry bar, side); 'same R' = |R diff| < 0.01. Also daily-R correlation of the matched part vs the engine."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .cand_lab import load
from .trend_filter import trades
from .unified_universe import universe


def main() -> None:
    b = load(); E = trades(b); U = universe(b)
    key = U.set_index(["pos", "side"])["r"]
    key = key[~key.index.duplicated()]
    rows = []
    for eng, d in E.items():
        d = d[d["pos"] < len(b) - 1]
        ix = pd.MultiIndex.from_arrays([d["pos"].to_numpy(), d["side"].to_numpy()])
        ur = key.reindex(ix).to_numpy()
        found = np.isfinite(ur)
        m = d.reset_index(drop=True).reset_index().merge(U[["pos", "side", "r"]], on=["pos", "side"], suffixes=("", "_u"))
        hit = m.loc[(m["r"] - m["r_u"]).abs() < 0.01, "index"].unique()
        same = np.isin(np.arange(len(d)), hit)
        day = d.assign(found=found).groupby("t").apply(lambda g: pd.Series({"all": g["r"].sum(), "in": g.loc[g["found"], "r"].sum()}))
        rows.append({"engine": eng, "trades": len(d), "found_bar_side%": 100 * found.mean(), "same_R%": 100 * same.mean(),
                     "R_found_mean": d.loc[found, "r"].mean(), "R_missing_mean": d.loc[~found, "r"].mean() if (~found).any() else np.nan,
                     "daily_corr_found_vs_all": day["all"].corr(day["in"]),
                     "first_day": d["t"].min().date(), "last_day": d["t"].max().date()})
    R = pd.DataFrame(rows)
    pd.set_option("display.width", 220)
    print(R.round(3).to_string(index=False))
    R.to_csv(REPORTS / "unified_coverage.csv", index=False)


if __name__ == "__main__":
    main()
