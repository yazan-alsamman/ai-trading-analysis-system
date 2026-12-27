"""Info only (no choice made): where does the reference's (BOOK5 + TRIAD) drawdown come from?
Trades in raw units (each trade 1R x TRIAD weight). A "setting" = same side, entries within 30 bars of the first one and
within 0.5 ATR of its price (like cand_redundancy). Compares stacked vs single trades inside the worst drawdowns vs the rest."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import load
from .cand_redundancy import _cluster
from .trend_filter import TRI, trades
from .unified_scorecard import reference

WINS = {"DEV 2021-07..2025-06": ("2021-07-01", "2025-06-30"), "TEST 2025-07..2026-11": ("2025-07-01", "2026-11-05")}


def dd_episodes(x: pd.Series, k: int = 3) -> list[tuple]:
    eq = x.cumsum(); out = []; used = pd.Series(False, index=x.index)
    for _ in range(k):
        dd = (eq - eq.cummax()).where(~used)
        if dd.isna().all() or dd.min() >= 0:
            break
        z = dd.idxmin(); a = eq[:z][~used[:z]].idxmax() if (~used[:z]).any() else x.index[0]
        out.append((a, z, float(dd.min()))); used[a:z] = True
    return out


def main() -> None:
    b = load(); T = trades(b); ref = reference(b)
    ns = b.index.as_unit("ns").asi8; o = b["open"].to_numpy(); atr = b["atr"].to_numpy()
    U = pd.concat([d.assign(eng=e, w=TRI.get(e, 1.0)) for e, d in T.items()], ignore_index=True)
    U["t"] = pd.to_datetime(U["t"]); U["rw"] = U["r"] * U["w"]
    U = U.sort_values(["side", "pos"], kind="stable").reset_index(drop=True)
    cid = np.empty(len(U), dtype=np.int64)
    for s in (-1, 1):
        m = (U["side"] == s).to_numpy(); idx = np.flatnonzero(m)
        c = _cluster(ns[U["pos"].to_numpy()[idx]], o[U["pos"].to_numpy()[idx]], atr[U["pos"].to_numpy()[idx]],
                     np.zeros(len(idx), dtype=np.int64), 30 * 60 * 10**9, 0.5)
        cid[idx] = c + (0 if s == -1 else 10**8)
    U["cid"] = cid; U["k"] = U["cid"].map(U["cid"].value_counts()); U["rank"] = U.groupby("cid").cumcount() + 1
    U["kb"] = pd.cut(U["k"], [0, 1, 2, 4, 1000], labels=["1", "2", "3-4", "5+"])
    pd.set_option("display.width", 220)
    for wn, (a, z) in WINS.items():
        x = ref[a:z]; X = U[(U["t"] >= a) & (U["t"] <= z)]
        print(f"\n===== {wn}: REF Sharpe-days {len(x)}, total {x.sum():.1f}, maxDD {((x.cumsum() - x.cumsum().cummax()).min()):.1f} (book units)")
        print("trade share / R per trade by setting size (whole window):")
        print(X.groupby("kb", observed=True).agg(n=("rw", "size"), R=("rw", "mean"), tot=("rw", "sum")).assign(
            share=lambda d: (100 * d["n"] / d["n"].sum()).round(1)).round(3).to_string())
        print("R per trade by order inside the setting (1st, 2nd, 3rd+):")
        print(X.assign(rk=np.minimum(X["rank"], 3)).groupby("rk").agg(n=("rw", "size"), R=("rw", "mean")).round(3).to_string())
        for i, (s, e, dd) in enumerate(dd_episodes(x)):
            D = X[(X["t"] >= s) & (X["t"] <= e)]; rest = X[(X["t"] < s) | (X["t"] > e)]
            days = x[s:e]
            print(f"\n-- drawdown {i + 1}: {s.date()} -> {e.date()} ({len(days)} days), book {dd:.1f}; raw trades {len(D)}, raw sum {D['rw'].sum():.1f}")
            g = D.groupby("kb", observed=True)["rw"].agg(["size", "mean", "sum"]).round(3)
            g["share_n%"] = (100 * g["size"] / g["size"].sum()).round(1); g["share_loss%"] = (100 * g["sum"] / D["rw"].sum()).round(1)
            print(g.to_string())
            print("   engines (sum R):", D.groupby("eng")["rw"].sum().round(1).sort_values().to_dict())
            lose = days[days < 0]
            dl = D[D["t"].isin(lose.index)]
            per = dl.groupby("t").agg(n=("rw", "size"), sets=("cid", "nunique"), big=("k", lambda k: (k >= 3).mean()))
            print(f"   losing days {len(lose)} / {len(days)}; trades per losing day median {per['n'].median():.0f}, "
                  f"distinct settings median {per['sets'].median():.0f}, share in settings of 3+ {100 * per['big'].mean():.0f}%;"
                  f" worst day {days.min():.1f}, worst 5 days = {100 * days.nsmallest(5).sum() / dd:.0f}% of the DD")
            print(f"   against-H4-trend share: DD {100 * D['against'].mean():.0f}% (R {D[D['against']]['rw'].mean():.3f}) vs rest {100 * rest['against'].mean():.0f}%")


if __name__ == "__main__":
    main()
