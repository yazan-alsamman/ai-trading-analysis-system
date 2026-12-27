"""Foundation check 6: the fixed scorecard for the unified engine, plus the reference (BOOK5 + TRIAD) built the same
way as TREND_FILTER's BASE arm. Use: scorecard(daily_R, trades=None) -> dict. Written and tested BEFORE any model."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .book_triad import END, st
from .cand_lab import load
from .new_engine_screen import equal_risk
from .trend_filter import OURS, TRI, trades

A = ("2019-01-01", "2023-12-31"); B = ("2025-07-01", str(END.date()) if hasattr(END, "date") else END)


def _win(s: pd.Series, w) -> pd.Series:
    return s[(s.index >= w[0]) & (s.index <= w[1])]


def scorecard(daily: pd.Series, trades: pd.DataFrame | None = None) -> dict:
    """daily: R per business day (0 on days without trades). trades: optional (t, r) to add per-trade numbers."""
    out = {}
    for name, w in (("A", A), ("B", B)):
        d = _win(daily, w)
        s = st(d)
        vol = d.std() * np.sqrt(252)
        eq = d.cumsum(); dd = (eq - eq.cummax()).min()
        mon = d.groupby(d.index.to_period("M")).sum()
        out |= {f"{name}_sharpe": s["dSharpe"], f"{name}_top10%": s["top10%"], f"{name}_win_days%": 100 * (d[d != 0] > 0).mean(),
                f"{name}_win_months%": 100 * (mon > 0).mean(), f"{name}_maxDD/vol": dd / vol if vol else np.nan,
                f"{name}_worst_month/vol": mon.min() / vol if vol else np.nan}
        if trades is not None:
            x = trades[(trades["t"] >= w[0]) & (trades["t"] <= w[1])]
            out |= {f"{name}_R/trade": x["r"].mean(), f"{name}_trades/day": len(x) / max(1, (d.index.size))}
    for y, d in daily[daily.index >= A[0]].groupby(daily[daily.index >= A[0]].index.year):
        out[f"sharpe_{y}"] = st(d)["dSharpe"]
    return out


def reference(b=None) -> pd.Series:
    """BOOK5 + TRIAD daily R, A rules for 2019-23 and B rules from 2024 (as in TREND_FILTER BASE)."""
    b = load() if b is None else b
    T = trades(b)
    days = pd.bdate_range("2018-01-01", END)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    D = pd.DataFrame({n: d.groupby("t")["r"].sum().reindex(days, fill_value=0.0) for n, d in T.items()})
    b5 = equal_risk(D, start, OURS, "2024-01")
    tri = (D[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
    rB = equal_risk(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")},
                    ["BOOK5", "TRIAD"], "2024-01")
    oA = equal_risk(D, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
    rA = equal_risk(pd.DataFrame({"OURS": oA, "TRIAD": D["T_LEVELS"] + 0.5 * D["T_TREND"]}),
                    {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
    return pd.concat([rA[rA.index < "2024-01-01"], rB[rB.index >= "2024-01-01"]])


def random_same_count(U: pd.DataFrame, picked_per_day: pd.Series, seed: int = 0) -> pd.Series:
    """Placebo: per day, the same number of trades drawn at random from that day's candidates. U: (t, r)."""
    rng = np.random.default_rng(seed); out = {}
    for t, g in U.groupby("t"):
        n = int(picked_per_day.get(t, 0))
        out[t] = g["r"].to_numpy()[rng.choice(len(g), size=min(n, len(g)), replace=False)].sum() if n else 0.0
    return pd.Series(out)


def main() -> None:
    ref = reference()
    sc = scorecard(ref)
    ref.to_frame("R").to_parquet(REPORTS / "unified_reference_daily.parquet")
    pd.Series(sc).to_csv(REPORTS / "unified_reference_scorecard.csv")
    print({k: round(v, 3) for k, v in sc.items()})


if __name__ == "__main__":
    main()
