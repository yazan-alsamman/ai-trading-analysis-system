"""Check: with the canonical order, LEVELS gives the same book whatever the data end (CUT or 2026-11-05).
    D:/trading_senior/.venv/Scripts/python.exe research/common/canon_check.py
Also reports the canonical LEVELS book next to the old ones (trial 11 / trial 12 order) and the 10-seed mean.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "trials"))
import run_t11 as T11  # noqa: E402
from canon import canonical  # noqa: E402
from run_t4 import COST, CUT, OUT, book, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.pipeline import build_trades  # noqa: E402

END = pd.Timestamp("2026-11-05 22:00", tz="UTC")
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01"), "HOLDOUT": ("2026-07-01", "2026-11-06")}


def run(E, full, cal):
    T11.END = E
    b = full[full.index < E]; c = cal[cal.ts < E + pd.Timedelta(days=2)]
    t, X = canonical(*build_trades(b, c, COST, 25.0))
    p = T11.score(t, X, "Y", "C"); w = T11.weights(t, p)
    return book(t, p, w, b), b


def stats(d, days):
    out = {}
    for pn, (a, b) in PER.items():
        z = d[(d.entry_time >= a) & (d.entry_time < b)]
        if not len(z):
            continue
        dd = days[(days >= pd.Timestamp(a)) & (days < pd.Timestamp(b))]
        daily = z.groupby(trading_day(z.entry_time)).pnl.sum().reindex(dd, fill_value=0.0)
        eq = z.pnl.cumsum().to_numpy()
        out[pn] = {"n": len(z), "meanR": round(z.r.mean(), 3), "total_R": round(z.pnl.sum(), 1),
                   "sharpe": round(daily.mean() / daily.std() * np.sqrt(252), 2),
                   "max_dd": round(float((eq - np.maximum.accumulate(np.r_[0, eq])[1:]).min()), 1)}
    return out


def main():
    full = load_bars("XAUUSD", allow_lockbox=True)
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts")
    a, _ = run(CUT, full, cal)
    b, bb = run(END, full, cal)
    bc = b[b.entry_time < CUT]
    same = len(a) == len(bc) and (a.entry_idx.to_numpy() == bc.entry_idx.to_numpy()).all() and np.allclose(a.pnl, bc.pnl)
    L = [f"=== canonical order check {pd.Timestamp.now()}",
         f"book END=CUT {len(a)} trades, END=2026-11-05 up to CUT {len(bc)} trades -> identical: {same}"]
    days = pd.Index(sorted(set(trading_day(pd.Series(bb.index)))))
    old11 = pd.read_parquet(os.path.join(OUT, "t11_book_Y_C.parquet"))
    e = pd.read_parquet(os.path.join(OUT, "t12_engine_trades.parquet")); old12 = e[e.src == "P1"]
    rows = {"canonical": stats(b, days), "trial 11 order": stats(old11, days), "trial 12 order": stats(old12, days)}
    T = pd.DataFrame({(k, pn): v for k, d in rows.items() for pn, v in d.items()}).T
    L += ["", T.to_string(), "",
          "10-seed mean (seed check, trial-11 order, to 2026-06): 2019-23 total 249.2 sharpe 1.44 | 2024-26/6 total 106.3 sharpe 1.27"]
    ka = set(zip(b.entry_idx, b.side)); k11 = set(zip(old11.entry_idx, old11.side))
    L.append(f"Jaccard canonical vs trial-11 book (to 2026-06): {len(ka & k11) / len(ka | k11) * 100:.1f}%")
    txt = "\n".join(L); print(txt)
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    open(os.path.join(HERE, "out", "canon_check.txt"), "w", encoding="utf-8").write(txt)
    b.to_parquet(os.path.join(HERE, "out", "levels_canonical_book.parquet"))


if __name__ == "__main__":
    main()
