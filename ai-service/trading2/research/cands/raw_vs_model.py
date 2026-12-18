"""Descriptive (no trial, no HOLDOUT): trial-10 families raw vs model-selected vs model forced to the family direction.
    D:/trading_senior/.venv/Scripts/python.exe research/cands/raw_vs_model.py
Uses research/trials/out/t10_rows.parquet (p12 scores, bars to CUT). No new training.
Books are rebuilt with the trial-10 rules (5 picks/day, max 3 open, 4 per side/day, 0.5R) WITHOUT the kill switch,
so both periods are comparable. Check: the rebuilt free book must equal the frozen MAIN book in 2024-26.
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "trials"))
import run_t10 as T10  # noqa: E402
from run_t4 import CUT, NY, trading_day  # noqa: E402
from tsr.data import load_bars  # noqa: E402

OUTD = os.path.join(HERE, "out")
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}


def session(ts):
    h = ts.dt.tz_convert(NY).dt.hour
    return np.where((h >= 18) | (h < 3), "ASIA", np.where(h < 8, "LON", "NY"))


def describe(d, val, gold, a, b, daily_pnl_col=None):
    """d: trades with day, side, r, entry_time; val = per-trade value for daily pnl."""
    z = d[(d.day >= a) & (d.day < b)]
    if len(z) < 20:
        return None
    gd = gold[(gold.index >= a) & (gold.index < b)]
    daily = z.groupby("day")[val].sum().reindex(gd.index, fill_value=0.0)
    top = daily[daily > 0].sort_values(ascending=False)
    k = int(np.ceil(0.10 * (daily != 0).sum()))
    keep_days = daily.index.difference(top.index[:k])
    zk = z[z.day.isin(keep_days)]
    ses = session(z.entry_time)
    buy, sell = z[z.side == 1], z[z.side == -1]
    return {"n": len(z), "/day": len(z) / len(gd), "meanR": z.r.mean(),
            "buy%": 100 * len(buy) / len(z), "R buy": buy.r.mean(), "R sell": sell.r.mean() if len(sell) else np.nan,
            "corr gold": np.corrcoef(daily, gd)[0, 1],
            "R no top10%d": zk.r.mean(),
            "ASIA%": 100 * (ses == "ASIA").mean(), "R ASIA": z.r[ses == "ASIA"].mean(),
            "R LON": z.r[ses == "LON"].mean(), "R NY": z.r[ses == "NY"].mean()}


def table(groups, gold, val):
    rows = []
    for name, d in groups:
        for pn, (a, b) in PER.items():
            s = describe(d, val, gold, pd.Timestamp(a), pd.Timestamp(b))
            if s:
                rows.append({"group": name, "period": pn, **s})
    return pd.DataFrame(rows).set_index(["group", "period"])


def main():
    os.makedirs(OUTD, exist_ok=True)
    R = pd.read_parquet(os.path.join(HERE, "..", "trials", "out", "t10_rows.parquet"))
    R["day"] = trading_day(R.sig_time)
    bars = load_bars("XAUUSD"); bars = bars[bars.index < CUT]
    bd = trading_day(pd.Series(bars.index, index=bars.index))
    g = bars.groupby(bd.to_numpy()).agg(o=("open", "first"), c=("close", "last"))
    gold = (g.c / g.o - 1) * 100
    days = sorted(set(R.day))
    PP = R.drop_duplicates(["i", "side"])[["i", "side", "r", "r_s", "entry_time", "exit_time", "sig_time", "day"]]

    def book(Rsub):
        S = T10.minute_scores(Rsub, "p12", T10.FAMS).merge(PP, on=["i", "side"], how="inner")
        S["day"] = trading_day(S.sig_time)
        return T10.run_book(S, T10.thresholds(S, days, T10.PICKS), None)

    free = book(R)
    nat = book(R[R.with_trigger == 1])
    frozen = pd.read_parquet(os.path.join(HERE, "..", "trials", "out", "t10_book_main.parquet"))
    fm = frozen[frozen.day >= pd.Timestamp("2024-01-01")]
    rm = free[(free.day >= pd.Timestamp("2024-01-01")) & (free.day < pd.Timestamp("2026-07-01"))]
    L = [f"=== raw vs model (descriptive) {pd.Timestamp.now()}",
         f"check: rebuilt free book 2024-26 n {len(rm)} meanR {rm.r.mean():+.4f} | frozen MAIN n {len(fm)} meanR {fm.r.mean():+.4f}"]
    fl = R.merge(free[["i", "side", "family"]], on=["i", "side", "family"], how="inner")
    free = free.merge(fl[["i", "side", "family", "with_trigger"]], on=["i", "side", "family"], how="left")
    L.append(f"free book: share of trades in the family's own direction: "
             + ", ".join(f"{pn} {100*free[(free.day>=a)&(free.day<b)].with_trigger.mean():.0f}%" for pn, (a, b) in PER.items()))
    raw = R[(R.with_trigger == 1) & (R.family != "CONTROL")]
    ctrl = R[(R.family == "CONTROL") & (R.with_trigger == 1)]
    pd.set_option("display.width", 250)
    L += ["\n--- A. all families together (raw = every candidate in its family direction; daily pnl = sum of r)",
          table([("RAW 9 families", raw), ("RAW CONTROL", ctrl), ("BOOK free side", free.assign(v=free.r)),
                 ("BOOK forced family side", nat.assign(v=nat.r))], gold, "r").round(3).to_string()]
    L.append("\n--- B. per family (RAW / BOOK free / BOOK forced)")
    grp = []
    for f in T10.FAMS:
        grp += [(f"{f} RAW", raw[raw.family == f]), (f"{f} BOOK", free[free.family == f]), (f"{f} NAT", nat[nat.family == f])]
    L.append(table(grp, gold, "r").round(3).to_string())
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUTD, "raw_vs_model.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
