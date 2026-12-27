"""Plan BOOK_TRIAD_PLAN.md: TRIAD (read in place from D:/trading_senior, nothing copied) + our four-engine equal-risk book,
combined with monthly inverse trailing-vol weights."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from . import book4
from .cand_lab import load

PLAN = PKG / "plans" / "BOOK_TRIAD_PLAN.md"
TS = "D:/trading_senior/data/processed/"
ENG = ["MODEL", "$50", "ZONES", "LEVELS"]
END = pd.Timestamp("2026-11-05")


def nyd(ts):
    return pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None).normalize()


def triad_daily(days) -> pd.Series:
    v = pd.read_parquet(TS + "v12_daily_R.parquet"); v.index = pd.to_datetime(v.index)
    i5 = pd.read_parquet(TS + "intra5_cd_tp2_book.parquet")
    tre = pd.Series(i5.r_tp2.to_numpy(), index=nyd(i5.entry_time)).groupby(level=0).sum()
    sw = pd.read_parquet(TS + "regime_gate_swarm_books.parquet")
    sw = sw[(sw.stop == "$15") & (sw.stop_atr >= 0.6) & (sw.entry_time < pd.Timestamp("2026-01-01", tz="UTC"))]
    af = pd.read_parquet(TS + "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
    swa = pd.concat([pd.Series(sw.r.to_numpy(), index=nyd(sw.entry_time)),
                     pd.Series(af.r.to_numpy(), index=nyd(af.entry_time))]).groupby(level=0).sum()
    T = pd.DataFrame({"L": v.v12_R, "T": tre, "S": swa}).reindex(days, fill_value=0.0).fillna(0.0)
    T.loc[T.index < "2025-01-01"] = 0.0                                  # TRIAD book as built from 2025-01
    return T @ np.array([1.0, 0.5, 0.25])


def equal_risk(D: pd.DataFrame, start: dict, names: list[str]) -> pd.Series:
    days = D.index
    W = pd.DataFrame(1.0, index=days, columns=names)
    for M in pd.period_range("2024-01", "2026-11", freq="M"):
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time
        sd = {}
        for n in names:
            h = (days >= max(a, start[n])) & (days < z)
            sd[n] = D.loc[h, n].std() if h.sum() >= 120 else np.nan
        if not any(np.isnan(x) for x in sd.values()):
            inv = {n: 1 / sd[n] for n in names}; s = sum(inv.values())
            W.loc[(days >= M.start_time) & (days <= M.end_time), names] = [len(names) * inv[n] / s for n in names]
    return (W * D[names]).sum(1)


def st(d: pd.Series) -> dict:
    tr = d[d != 0]; eq = d.cumsum(); mo = d.groupby(d.index.to_period("M")).sum(); asd = d.std() * np.sqrt(252)
    return {"dSharpe": d.mean() / d.std() * np.sqrt(252), "days+%": 100 * (tr > 0).mean(),
            "top10%": 100 * d.nlargest(10).sum() / d.sum(), "maxDD/ann_sd": (eq - eq.cummax()).min() / asd,
            "worst_month/ann_sd": mo.min() / asd, "months+": f"{(mo > 0).sum()}/{len(mo)}",
            "Sharpe_by_year": {y: round(g.mean() / g.std() * np.sqrt(252), 2) for y, g in d.groupby(d.index.year)}}


def main() -> None:
    sha = verify(PLAN)
    log_run("BOOK_TRIAD", "started", plan=sha[:12])
    book4.LEVELS_END = pd.Timestamp("2026-11-30")                          # as BOOK4_PLAN_v2
    b = load()
    E = book4.engines(b)
    days = pd.bdate_range("2023-01-02", END)
    D = pd.DataFrame({n: E[n].groupby("t")["r"].sum() for n in ENG}).reindex(days, fill_value=0.0).fillna(0.0)
    start = {n: E[n]["t"].min() for n in ENG}
    books = pd.DataFrame({"OURS": equal_risk(D, start, ENG),
                          "OURS_noLEV": equal_risk(D, start, ["MODEL", "$50", "ZONES"]),
                          "TRIAD": triad_daily(days)})
    bstart = {"OURS": pd.Timestamp("2024-01-01"), "OURS_noLEV": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")}
    books["COMBINED"] = equal_risk(books, bstart, ["TRIAD", "OURS"])
    books["COMBINED_noLEV"] = equal_risk(books, bstart, ["TRIAD", "OURS_noLEV"])
    k = (days >= "2025-07-01") & (days <= END)
    R = pd.DataFrame({c: st(books.loc[k, c]) for c in books}).T
    R.to_csv(REPORTS / "book_triad.csv")
    pd.set_option("display.width", 240)
    print("daily corr TRIAD vs OURS (window):", round(books.loc[k, "TRIAD"].corr(books.loc[k, "OURS"]), 2))
    print(R.to_string())
    wt = {}
    for M in pd.period_range("2025-07", "2026-11", freq="M"):
        a, z = M.start_time - pd.DateOffset(months=12), M.start_time
        sd = {n: books.loc[(days >= max(a, bstart[n])) & (days < z), n].std() for n in ("TRIAD", "OURS")}
        inv = {n: 1 / sd[n] for n in sd}; s = sum(inv.values())
        wt[str(M)] = {n: round(2 * inv[n] / s, 2) for n in sd}
    print("monthly weights:", wt)
    log_run("BOOK_TRIAD", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
