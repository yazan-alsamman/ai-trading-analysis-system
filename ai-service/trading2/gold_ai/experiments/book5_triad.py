"""Plan BOOK5_TRIAD_PLAN.md: TRIAD (read in place) + BOOK5 (five engines, equal risk), monthly inverse-vol weights."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from . import book4
from .book_triad import END, equal_risk, st, triad_daily
from .cand_lab import load
from .cand_pool import LAB, POOL_EXIT
from .mp_data import OUT
from .mp_eval import take

PLAN = PKG / "plans" / "BOOK5_TRIAD_PLAN.md"
ENG4 = ["MODEL", "$50", "ZONES", "LEVELS"]


def main() -> None:
    sha = verify(PLAN)
    log_run("BOOK5_TRIAD", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")
    b = load(); E = book4.engines(b)
    cand = pd.read_parquet(OUT / "cands.parquet"); P = pd.read_parquet(OUT / "preds_notarget.parquet")
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    M = cand[take(cand, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))]
    keyM = set(zip(M["m"], M["side"]))
    c = pd.read_parquet(LAB / "n_composite_macd.parquet", columns=["m", "side", "tday", "exit", "r"])
    c = c[(c["exit"] == POOL_EXIT)]
    c = c[[k not in keyM for k in zip(c["m"], c["side"])]]
    E["COMP"] = pd.DataFrame({"r": c["r"].to_numpy(), "t": pd.to_datetime(c["tday"]).to_numpy()})
    days = pd.bdate_range("2023-01-02", END)
    names = ENG4 + ["COMP"]
    D = pd.DataFrame({n: E[n].groupby("t")["r"].sum() for n in names}).reindex(days, fill_value=0.0).fillna(0.0)
    start = {n: E[n]["t"].min() for n in names}
    books = pd.DataFrame({"BOOK4": equal_risk(D, start, ENG4), "BOOK5": equal_risk(D, start, names), "TRIAD": triad_daily(days)})
    bs = {"BOOK4": pd.Timestamp("2024-01-01"), "BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")}
    books["BOOK4+TRIAD"] = equal_risk(books, bs, ["TRIAD", "BOOK4"])
    books["BOOK5+TRIAD"] = equal_risk(books, bs, ["TRIAD", "BOOK5"])
    k = (days >= "2025-07-01") & (days <= END)
    R = pd.DataFrame({x: st(books.loc[k, x]) for x in books}).T
    R.to_csv(REPORTS / "book5_triad.csv")
    pd.set_option("display.width", 240)
    print("daily corr TRIAD vs BOOK5:", round(books.loc[k, "TRIAD"].corr(books.loc[k, "BOOK5"]), 2),
          "| vs BOOK4:", round(books.loc[k, "TRIAD"].corr(books.loc[k, "BOOK4"]), 2))
    print(R.to_string())
    log_run("BOOK5_TRIAD", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
