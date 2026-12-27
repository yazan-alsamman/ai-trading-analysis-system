"""Plan BOOK4_WEIGHT_PLAN.md: monthly walk-forward choice of the no-target model's weight in the four-engine book."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from . import book4
from .cand_lab import load

PLAN = PKG / "plans" / "BOOK4_WEIGHT_PLAN.md"
WEIGHTS = (0.0, 0.25, 0.5, 0.75, 1.0)


def sharpe(d: pd.Series) -> float:
    return d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else -np.inf


def stats(d: pd.Series, n_tr: float) -> dict:
    traded = d[d != 0]; eq = d.cumsum(); mo = d.groupby(d.index.to_period("M")).sum()
    return {"trades_w": n_tr, "total_R": d.sum(), "dSharpe": sharpe(d), "days+%": 100 * (traded > 0).mean(),
            "top10%": 100 * d.nlargest(10).sum() / d.sum() if d.sum() > 0 else np.nan,
            "maxDD": (eq - eq.cummax()).min(), "months+": f"{(mo > 0).sum()}/{len(mo)}",
            "R_by_year": d.groupby(d.index.year).sum().round(1).to_dict()}


def main() -> None:
    sha = verify(PLAN)
    log_run("BOOK4_WEIGHT", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")          # as BOOK4_PLAN_v2 (owner allowed LEVELS after 2025-06)
    b = load()
    E = book4.engines(b)
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    days = days[(days >= "2023-01-01") & (days <= "2026-11-30")]
    D = pd.DataFrame({n: e.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, e in E.items()})
    N = pd.DataFrame({n: e.groupby("t")["r"].size().reindex(days, fill_value=0) for n, e in E.items()})
    rest = D["$50"] + D["ZONES"] + D["LEVELS"]
    zstart = E["ZONES"]["t"].min()                          # zones exist from 2024-01: history only from there
    months = pd.period_range("2024-01", "2026-11", freq="M")
    w = pd.Series(1.0, index=days)
    chosen = {}
    for M in months:
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time
        h = (days >= max(a, zstart)) & (days < z)
        if h.sum() < 120:
            c = 1.0
        else:
            s = {x: sharpe(x * D.loc[h, "MODEL"] + rest[h]) for x in WEIGHTS}
            best = max(s.values()); c = max(x for x in WEIGHTS if s[x] >= best - 1e-12)
        chosen[str(M)] = c
        w[(days >= M.start_time) & (days <= M.end_time)] = c
    rows = []
    for wn, a in (("2024-07..2026-11", "2024-07-01"), ("2024-01..2026-11", "2024-01-01")):
        k = days >= a
        ntr = lambda wm: (wm * N.loc[k, "MODEL"]).sum() / k.sum() + N.loc[k, ["$50", "ZONES", "LEVELS"]].sum(1).mean()  # noqa: E731
        rows.append({"window": wn, "book": "ADAPTIVE weight", **stats((w * D["MODEL"] + rest)[k], ntr(w[k]))})
        for x in WEIGHTS:
            rows.append({"window": wn, "book": f"fixed {x:g}", **stats((x * D["MODEL"] + rest)[k], ntr(x))})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "book4_weight.csv", index=False)
    pd.set_option("display.width", 240)
    print(R.drop(columns=["R_by_year"]).round(3).to_string(index=False))
    for _, x in R.iterrows():
        print(x["window"], x["book"], x["R_by_year"])
    print("chosen weight per month:", chosen)
    log_run("BOOK4_WEIGHT", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
