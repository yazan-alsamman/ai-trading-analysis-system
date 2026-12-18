"""Full detail of the reference (BOOK5 + TRIAD) on TEST 2025-07-01 .. 2026-11-05: trade level (1R each) and book level."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .agree_ref_report import block, dd
from .cand_lab import load
from .sub_agree_checks import ref_book, sh
from .sub_step1 import REPORTS
from .trend_filter import trades as ref_trades

W = ("2025-07-01", "2026-11-05")


def main() -> None:
    b = load(); Tall = ref_trades(b); days = pd.bdate_range(*W)
    book = ref_book(Tall)[W[0]:W[1]]
    R = pd.concat([d.assign(src=n) for n, d in Tall.items()], ignore_index=True)
    wk = R["t"].dt.dayofweek; R["t"] = R["t"] + pd.to_timedelta(np.where(wk >= 5, 7 - wk, 0), unit="D")
    R = R[(R["t"] >= W[0]) & (R["t"] <= W[1])].reset_index(drop=True)
    O = pd.DataFrame([block(R, days, "ALL"), block(R[R["side"] == 1], days, "BUYS"), block(R[R["side"] == -1], days, "SELLS")]).set_index("book").T
    pd.set_option("display.width", 240); pd.set_option("display.max_rows", 99)
    print(O.to_string(float_format=lambda v: f"{v:,.3f}"))
    m, s, e = dd(book); mo = book.groupby(book.index.to_period("M")).sum(); vol = book.std() * np.sqrt(252)
    print(f"\nBOOK (equal risk, units = daily book R): Sharpe {sh(book):.3f} | ann. vol {vol:.3f} | total {book.sum():.2f} | maxDD {m:.3f} ({s.date()}..{e.date()}) "
          f"| maxDD/vol {m / vol:.3f} | total/maxDD {book.sum() / -m:.2f} | win days {100 * (book[book != 0] > 0).mean():.1f}% | "
          f"win months {100 * (mo > 0).mean():.1f}% | worst month {mo.min():.3f} | top10 days {100 * book.nlargest(10).sum() / book.sum():.1f}% | "
          f"skew {book.skew():.2f} | worst day {book.min():.3f} | best day {book.max():.3f}")
    for h, (a, z) in {"2025-07..09": ("2025-07-01", "2025-09-30"), "2025-10..12": ("2025-10-01", "2025-12-31"), "2026-01..03": ("2026-01-01", "2026-03-31"),
                      "2026-04..06": ("2026-04-01", "2026-06-30"), "2026-07..09": ("2026-07-01", "2026-09-30"), "2026-10..11": ("2026-10-01", W[1])}.items():
        x = book[a:z]; g = R[(R["t"] >= a) & (R["t"] <= z)]
        print(f"{h}: book Sharpe {sh(x):.2f} | trades {len(g)} | R/trade {g['r'].mean():+.3f} | total R {g['r'].sum():+.0f} | buys {100 * (g['side'] == 1).mean():.0f}%")
    e = R.groupby("src").agg(trades=("r", "size"), per_day=("r", lambda s: len(s) / len(days)), R_trade=("r", "mean"), total_R=("r", "sum"),
                             win=("r", lambda s: 100 * (s > 0).mean()), buys=("side", lambda s: 100 * (s == 1).mean()))
    e["R_buy"] = R[R["side"] == 1].groupby("src")["r"].mean(); e["R_sell"] = R[R["side"] == -1].groupby("src")["r"].mean()
    e["engine_sharpe"] = [sh(R[R["src"] == n].groupby("t")["r"].sum().reindex(days, fill_value=0.0)) for n in e.index]
    print("\nby engine:"); print(e.sort_values("total_R", ascending=False).round(3).to_string())
    h = pd.Series(b.index[R["pos"].to_numpy()].hour, index=R.index)
    ses = pd.cut(h, [-1, 6, 12, 16, 20, 24], labels=["Asia 0-7", "London 7-13", "NY open 13-17", "NY late 17-21", "21-24"])
    print("\nby session (UTC):"); print(R.groupby(ses, observed=True)["r"].agg(trades="size", R="mean", total="sum").round(3).to_string())
    tr = R.groupby("against")["r"].agg(["size", "mean", "sum"]); tr.index = ["with H4 trend", "against H4 trend"]
    print("\nwith/against trend:"); print(tr.round(3).to_string())
    n = R.groupby("t").size().reindex(days, fill_value=0)
    print("\ntrades per day distribution:", n.describe(percentiles=[.1, .25, .5, .75, .9]).round(1).to_dict())
    print("\nmonthly: total R (1R each) | book"); print(pd.DataFrame({"R": R.groupby(R["t"].dt.to_period("M"))["r"].sum().round(1), "book": mo.round(3)}).to_string())
    O.to_csv(REPORTS / "ref_full_report_test.csv")


if __name__ == "__main__":
    main()
