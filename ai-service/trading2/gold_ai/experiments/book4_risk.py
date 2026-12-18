"""Plan BOOK4_RISK_PLAN.md: monthly equal-risk (inverse trailing daily vol) weights for the four engines."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from . import book4
from .book4_weight import stats
from .cand_lab import load

PLAN = PKG / "plans" / "BOOK4_RISK_PLAN.md"
ENG = ["MODEL", "$50", "ZONES", "LEVELS"]


def main() -> None:
    sha = verify(PLAN)
    log_run("BOOK4_RISK", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")          # as BOOK4_PLAN_v2
    b = load()
    E = book4.engines(b)
    days = pd.DatetimeIndex(sorted(pd.to_datetime(b["tday"].unique())))
    days = days[(days >= "2023-01-01") & (days <= "2026-11-30")]
    D = pd.DataFrame({n: E[n].groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n in ENG})
    N = pd.DataFrame({n: E[n].groupby("t")["r"].size().reindex(days, fill_value=0) for n in ENG})
    start = {n: E[n]["t"].min() for n in ENG}
    W = pd.DataFrame(1.0, index=days, columns=ENG)
    chosen = {}
    for M in pd.period_range("2024-01", "2026-11", freq="M"):
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time
        sd = {}
        for n in ENG:
            h = (days >= max(a, start[n])) & (days < z)
            sd[n] = D.loc[h, n].std() if h.sum() >= 120 else np.nan
        if any(np.isnan(v) for v in sd.values()):
            w = {n: 1.0 for n in ENG}
        else:
            inv = {n: 1 / sd[n] for n in ENG}; s = sum(inv.values())
            w = {n: 4 * inv[n] / s for n in ENG}
        chosen[str(M)] = {n: round(v, 2) for n, v in w.items()}
        W.loc[(days >= M.start_time) & (days <= M.end_time), list(w)] = list(w.values())
    rows = []
    for wn, a in (("2024-07..2026-11", "2024-07-01"), ("2024-01..2026-11", "2024-01-01")):
        k = days >= a
        rows.append({"window": wn, "book": "EQUAL RISK", **stats((W[k] * D[k]).sum(1), N[k].sum(1).mean())})
        rows.append({"window": wn, "book": "fixed 1", **stats(D[k].sum(1), N[k].sum(1).mean())})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "book4_risk.csv", index=False)
    pd.set_option("display.width", 240)
    print(R.drop(columns=["R_by_year"]).round(3).to_string(index=False))
    for _, x in R.iterrows():
        print(x["window"], x["book"], x["R_by_year"])
    print(pd.DataFrame(chosen).T.to_string())
    log_run("BOOK4_RISK", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
