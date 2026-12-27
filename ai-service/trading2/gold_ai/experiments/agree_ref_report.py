"""Full detail of 'REF agreed only (w=15)'. Each trade counted at 1R risk (raw trade R), plus the equal-risk book Sharpe.
Usage: python -m ... dev   (2021-07..2025-06, picks rebuilt on DEV)   |   test (2025-07..2026-11-05, picks from agree_test_picks)."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .cand_lab import load
from .sub_agree_checks import picks, ref_book, sh, split
from .sub_step1 import REPORTS, SUB
from .sub_test import V2B_DROP
from .trend_filter import trades as ref_trades

WIN = {"dev": ("2021-07-01", "2025-06-30"), "test": ("2025-07-01", "2026-11-05")}


def dd(x: pd.Series):
    eq = x.cumsum(); d = eq - eq.cummax(); end = d.idxmin(); start = eq[:end].idxmax()
    return d.min(), start, end


def block(R: pd.DataFrame, days, name: str) -> dict:
    d = R.groupby("t")["r"].sum().reindex(days, fill_value=0.0); n = R.groupby("t").size().reindex(days, fill_value=0)
    m, s, e = dd(d); mo = d.groupby(d.index.to_period("M")).sum(); w = R["r"] > 0
    neg = (d < 0).astype(int); streak = (neg.groupby((neg != neg.shift()).cumsum()).cumsum() * neg).max()
    return {"book": name, "trades": len(R), "trades/day": n.mean(), "median/day": n.median(), "max/day": n.max(), "zero_days%": 100 * (n == 0).mean(),
            "R/trade": R["r"].mean(), "total_R": R["r"].sum(), "win%": 100 * w.mean(), "avg_win": R.loc[w, "r"].mean(), "avg_loss": R.loc[~w, "r"].mean(),
            "profit_factor": R.loc[w, "r"].sum() / -R.loc[~w, "r"].sum(), "daily_sharpe(1R each)": sh(d), "maxDD_R": m,
            "DD_from": str(s.date()), "DD_to": str(e.date()), "total/maxDD": R["r"].sum() / -m, "best_day": d.max(), "worst_day": d.min(),
            "win_days%": 100 * (d[n > 0] > 0).mean(), "losing_day_streak": int(streak), "win_months%": 100 * (mo > 0).mean(),
            "worst_month": mo.min(), "top10_days%": 100 * d.nlargest(10).sum() / d.sum()}


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "dev"; W = WIN[which]; b = load()
    if which == "dev":
        from .sub_step3 import candidates
        C = candidates(b); C["t"] = pd.to_datetime(C["t"])
        P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
        G = pd.read_csv(REPORTS / "sub_step4_gate.csv").set_index("engine")
        eng = [e for e in G.index[G["PASS"]] if e not in V2B_DROP and CH.loc[e, "option"] != "no_model"]
        X = pd.concat([picks(C, P, e, CH.loc[e, "combo"], float(CH.loc[e, "option"][1:])) for e in eng])
    else:
        X = pd.read_parquet(SUB / "agree_test_picks.parquet")
    Tall = ref_trades(b); days = pd.bdate_range(*W)
    R = pd.concat([d.assign(src=n) for n, d in Tall.items()], ignore_index=True)
    wk = R["t"].dt.dayofweek; R["t"] = R["t"] + pd.to_timedelta(np.where(wk >= 5, 7 - wk, 0), unit="D")   # Sunday-evening TRIAD trades -> Monday
    R = R[(R["t"] >= W[0]) & (R["t"] <= W[1])].reset_index(drop=True); R["agreed"] = split(R, X, 15)
    A = R[R["agreed"]]
    rows = [block(R, days, "REF full"), block(A, days, "REF agreed"), block(A[A["side"] == 1], days, "  agreed BUYS"),
            block(A[A["side"] == -1], days, "  agreed SELLS"), block(R[~R["agreed"]], days, "REF NOT agreed")]
    Tf = {n: d.assign(r=np.where(((d["t"] >= "2021-01-01").to_numpy()) & ~split(d, X, 15), 0.0, d["r"])) for n, d in Tall.items()}
    bk = ref_book(Tf); full = ref_book(Tall)
    O = pd.DataFrame(rows).set_index("book").T; pd.set_option("display.width", 240); pd.set_option("display.max_rows", 99)
    print(f"===== {which.upper()} {W[0]} .. {W[1]}  ({len(days)} business days)")
    print(O.to_string(float_format=lambda v: f"{v:,.3f}"))
    print(f"\nequal-risk BOOK Sharpe: REF full {sh(full[W[0]:W[1]]):.3f} | REF agreed {sh(bk[W[0]:W[1]]):.3f}")
    y = A.groupby(A["t"].dt.year).agg(trades=("r", "size"), R_trade=("r", "mean"), total_R=("r", "sum"),
                                       buys=("side", lambda s: int((s == 1).sum())), sells=("side", lambda s: int((s == -1).sum())))
    y["R_buy"] = A[A["side"] == 1].groupby(A["t"].dt.year)["r"].mean(); y["R_sell"] = A[A["side"] == -1].groupby(A["t"].dt.year)["r"].mean()
    y["book_sharpe"] = [sh(bk[bk.index.year == yr][W[0]:W[1]]) for yr in y.index]
    print("\nby year (agreed):"); print(y.round(3).to_string())
    e = A.groupby("src").agg(trades=("r", "size"), R_trade=("r", "mean"), total_R=("r", "sum"), win=("r", lambda s: 100 * (s > 0).mean()))
    print("\nby REF engine (agreed):"); print(e.sort_values("total_R", ascending=False).round(3).to_string())
    tr = A.groupby("against")["r"].agg(["size", "mean", "sum"]); tr.index = ["with H4 trend", "against H4 trend"][: len(tr)]
    print("\nwith/against trend (agreed):"); print(tr.round(3).to_string())
    mo = A.groupby(A["t"].dt.to_period("M"))["r"].sum(); print("\nmonthly total R (agreed):"); print(mo.round(1).to_string())
    O.to_csv(REPORTS / f"agree_ref_report_{which}.csv")


if __name__ == "__main__":
    main()
