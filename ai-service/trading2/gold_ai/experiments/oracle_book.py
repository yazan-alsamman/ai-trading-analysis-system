"""Oracle on BOOK5 + TRIAD trades: per day keep the best 5 / 10 trades by realized R (future known).
Upper bound only, never achievable. Per-trade R unweighted (no book risk weights)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .book_triad import END
from .cand_families2 import trend_sign
from .cand_lab import load
from .trend_filter import trades

WIN = {"B 2025-07..2026-11": ("2025-07-01", END, None),
       "A 2019..2023": ("2019-01-01", "2023-12-31", ["MODEL", "$50", "LEVELS", "COMP", "T_LEVELS", "T_TREND"])}


def stats(q: pd.DataFrame, days) -> dict:
    d = q.groupby("t")["r"].sum().reindex(days, fill_value=0.0)
    tr = d[d != 0]; eq = d.cumsum(); mo = d.groupby(d.index.to_period("M")).sum()
    return {"per_day": len(q) / len(days), "R/trade": q["r"].mean(), "win%": 100 * (q["r"] > 0).mean(),
            "total": d.sum(), "dSharpe": d.mean() / d.std() * np.sqrt(252), "days+%": 100 * (tr > 0).mean(),
            "top10d%": 100 * d.nlargest(10).sum() / d.sum(), "maxDD": (eq - eq.cummax()).min(),
            "months+": f"{(mo > 0).sum()}/{len(mo)}",
            "buy%": 100 * (q["side"] == 1).mean(), "R_buy": q.loc[q["side"] == 1, "r"].mean(),
            "R_sell": q.loc[q["side"] == -1, "r"].mean(),
            "withH4%": 100 * q["withH4"].mean(), "R_withH4": q.loc[q["withH4"], "r"].mean(),
            "R_agH4": q.loc[q["agH4"], "r"].mean(),
            "withD1%": 100 * q["withD1"].mean(), "R_withD1": q.loc[q["withD1"], "r"].mean(),
            "R_agD1": q.loc[q["agD1"], "r"].mean()}


def main() -> None:
    b = load(); T = trades(b)
    h4, d1 = trend_sign(b, "4h"), trend_sign(b, "1D")
    rng = np.random.default_rng(7)
    rows, eng = [], []
    for wn, (a, z, names) in WIN.items():
        names = names or list(T)
        q = pd.concat([T[n].assign(eng=n) for n in names], ignore_index=True)
        q = q[(q["t"] >= a) & (q["t"] <= z)].reset_index(drop=True)
        pos, s = q["pos"].to_numpy(), q["side"].to_numpy()
        q["withH4"], q["agH4"] = h4[pos] == s, h4[pos] == -s
        q["withD1"], q["agD1"] = d1[pos] == s, d1[pos] == -s
        days = pd.DatetimeIndex(sorted(q["t"].unique()))
        sets = {"ALL (book trades)": q}
        for k in (5, 10):
            sets[f"ORACLE top{k}"] = q.sort_values("r", ascending=False).groupby("t").head(k)
            sets[f"ORACLE worst{k}"] = q.sort_values("r").groupby("t").head(k)
            rs = [stats(q.assign(u=rng.random(len(q))).sort_values("u").groupby("t").head(k), days) for _ in range(20)]
            sets[f"RANDOM {k} (mean of 20)"] = None
            rows.append({"window": wn, "set": f"RANDOM {k} (mean of 20)",
                         **{c: (np.mean([x[c] for x in rs]) if c != "months+" else "") for c in rs[0]}})
        for sn, x in sets.items():
            if x is not None:
                rows.append({"window": wn, "set": sn, **stats(x, days)})
        for k in (5, 10):
            o = sets[f"ORACLE top{k}"]
            e = pd.DataFrame({"all_share%": 100 * q["eng"].value_counts(normalize=True),
                              f"oracle{k}_share%": 100 * o["eng"].value_counts(normalize=True)})
            e["window"] = wn; eng.append(e.reset_index(names="engine"))
        print(wn, "trades", len(q), "days", len(days), "trades/day", round(len(q) / len(days), 1), flush=True)
    R = pd.DataFrame(rows); E = pd.concat(eng).groupby(["window", "engine"]).first().reset_index()
    R.to_csv(REPORTS / "oracle_book.csv", index=False); E.to_csv(REPORTS / "oracle_book_engines.csv", index=False)
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40)
    print(R.round(3).to_string(index=False)); print(E.round(1).to_string(index=False))


if __name__ == "__main__":
    main()
