"""Idea 1 (IDEA1_SPEC.md, written before the run): drop P2 picks opposite an open P1 trade.
    D:/trading_senior/.venv/Scripts/python.exe research/engine/idea1.py
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from stage2 import OLD, P2F, RECENT, TOUT, CUT, minute_scores, others, session_picks, td, cost_off, trend_dir  # noqa: E402
from stage34 import evaluate, table, secs  # noqa: E402
from tsr.data import load_bars  # noqa: E402

OUT = os.path.join(HERE, "out")


def p1_relation(X, P1):
    """+1 same side P1 open, -1 opposite P1 open, 0 none (opposite wins if both)."""
    pe, px, ps = secs(P1.entry_time), secs(P1.exit_time), P1.side.to_numpy()
    xe, xs = secs(X.entry_time), X.side.to_numpy()
    rel = np.zeros(len(X), int)
    for k in range(len(X)):
        m = (pe <= xe[k]) & (xe[k] < px)
        if not m.any():
            continue
        rel[k] = -1 if (ps[m] == -xs[k]).any() else 1
    return rel


def main():
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    full = load_bars("XAUUSD", allow_lockbox=True); full = full[full.index < CUT]
    L = pd.read_parquet(TOUT + "t11_book_Y_C.parquet")
    L["exit_time"] = full.index[L.exit_idx.to_numpy()]
    L["day"] = td(L.entry_time); L["src"] = "P1"; L["pnl_s"] = L.pnl; L["session"] = "P1"
    P1 = L[["src", "entry_time", "exit_time", "side", "r", "w", "pnl", "pnl_s", "day", "session"]]
    R2 = pd.read_parquet(os.path.join(OUT, "s1_p2_rows.parquet")); R2 = R2[R2.family.isin(P2F)]
    days = pd.DatetimeIndex(sorted(set(td(R2.sig_time)))); days = days[(days.day_of_week != 5) & (days >= "2018-01-01")]
    S = minute_scores(R2)
    tdir, (coff, _), oth = trend_dir(full, days), cost_off(S, days), others()
    picks = session_picks(S, days)
    base, bb = evaluate(picks, P1, days, tdir, coff, oth)
    lines = ["=== Idea 1: no P2 against an open P1 trade (IDEA1_SPEC.md)"]
    # (1)(2) descriptive on base live P2 book
    p2 = bb[""][bb[""].src == "P2"].copy()
    p2["rel"] = p1_relation(p2, P1)
    lab = {-1: "opposite P1 open", 1: "same-side P1 open", 0: "no P1 open"}
    rows = {}
    for per, (a, b) in (("OLD", OLD), ("RECENT", RECENT)):
        g = p2[(p2.day >= a) & (p2.day < b)]
        for v, n in lab.items():
            x = g[g.rel == v]
            rows[(per, n)] = {"n": len(x), "mean_R": x.r.mean(), "win%": (x.r > 0).mean() * 100, "sum_pnl": x.pnl.sum()}
    D = pd.DataFrame(rows).T
    lines += ["base engine live P2 trades by relation to P1:", D.round(3).to_string()]
    # (3) engine with the rule
    rel = p1_relation(picks, P1)
    new, _ = evaluate(picks[rel != -1].reset_index(drop=True), P1, days, tdir, coff, oth)
    lines.append(f"picks dropped by the rule: {(rel == -1).sum()} of {len(picks)}")
    res = {"BASE": base[""], "NO-OPPOSITE": new[""], "BASE (no kill)": base[" (no kill)"],
           "NO-OPPOSITE (no kill)": new[" (no kill)"]}
    for per in ("RECENT", "OLD"):
        lines += [f"{per}:", table(res, per).round(3).to_string()]
    a_ = all(D.loc[(per, "opposite P1 open"), "mean_R"] < 0 for per in ("OLD", "RECENT"))
    b_ = new[""]["RECENT"]["Sharpe"] >= base[""]["RECENT"]["Sharpe"] - 0.05
    lines.append(f"\n(a) opposite trades mean R < 0 in OLD and RECENT: {a_}\n(b) RECENT Sharpe {new['']['RECENT']['Sharpe']:.3f} "
                 f">= base {base['']['RECENT']['Sharpe']:.3f} - 0.05: {b_}\n=> {'ADOPT the rule' if a_ and b_ else 'keep base engine'}")
    txt = "\n".join(lines); print(txt)
    open(os.path.join(OUT, "idea1_result.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
