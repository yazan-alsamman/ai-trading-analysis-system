"""Three DEV-only checks before freezing an agreement rule (REF trades x v2b model picks), 2021-01-01 .. 2025-06-30.
1) is the agreement effect real, or selection bias? -> agreement with the engines that FAILED the gate, and with all
   47 engines at a fixed q=0.10 on their step-2 combo (no choice at all).
2) is it just 'with the H4 trend'? -> split by trend.
3) book-level rule shapes: REF rebuilt the same way with agreed-only / weighted trades, window 0 / 15 / 30 bars."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .book_triad import END
from .cand_lab import load
from .new_engine_screen import equal_risk
from .sub_overlap import DEV, near
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates, options, select
from .sub_test import V2B_DROP
from .trend_filter import OURS, TRI, trades as ref_trades

CMP = ("2021-07-01", "2025-06-30")


def picks(C, P, engine, col, q, opt="model"):
    if opt == "no_model":
        d = C[C["engine"] == engine].sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])
    else:
        d = select(C, P[(P["engine"] == engine) & (P["combo"] == col)], col, q).dropna(subset=[col])
    d = d[(pd.to_datetime(d["t"]) >= DEV[0]) & (pd.to_datetime(d["t"]) <= DEV[1])]
    return pd.DataFrame({"engine": engine, "pos": C.loc[d.index, "pos"].to_numpy(), "side": C.loc[d.index, "side"].to_numpy()})


def ref_book(T: dict) -> pd.Series:
    """unified_scorecard.reference with a given trade dict (same weights and windows)."""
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


def sh(x):
    return x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan


def split(R, X, w):
    return near(R["pos"].to_numpy(), R["side"].to_numpy(), X["pos"].to_numpy(), X["side"].to_numpy(), w)


def main() -> None:
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    G = pd.read_csv(REPORTS / "sub_step4_gate.csv").set_index("engine")
    passed = [e for e in G.index[G["PASS"]] if e not in V2B_DROP and CH.loc[e, "option"] != "no_model"]
    failed = [e for e in G.index[~G["PASS"]] if CH.loc[e, "option"] != "no_model"]
    sets = {"v2b model engines (passed)": pd.concat([picks(C, P, e, CH.loc[e, "combo"], float(CH.loc[e, "option"][1:])) for e in passed]),
            "engines that FAILED the gate": pd.concat([picks(C, P, e, CH.loc[e, "combo"], float(CH.loc[e, "option"][1:])) for e in failed]),
            "all 47, fixed q=0.10, step-2 combo": pd.concat([picks(C, P, e, c[0], 0.10) for e, c in options().items()])}
    Tall = ref_trades(b)
    R = pd.concat([d.assign(src=n) for n, d in Tall.items()], ignore_index=True)
    R = R[(R["t"] >= DEV[0]) & (R["t"] <= DEV[1])].reset_index(drop=True)
    print("== CHECK 1: REF trades, agreed (same side within 15 bars) vs not")
    rows = []
    for name, X in sets.items():
        a = split(R, X, 15); yr = R.groupby([R["t"].dt.year, a])["r"].mean().unstack()
        rows.append({"agree with": name, "engines": X["engine"].nunique(), "agreed_%": 100 * a.mean(), "R_agreed": R.loc[a, "r"].mean(),
                     "R_not": R.loc[~a, "r"].mean(), "years agreed>not": int((yr[True] > yr[False]).sum())})
    pd.set_option("display.width", 220); print(pd.DataFrame(rows).round(3).to_string(index=False))
    print("\n== CHECK 2: inside with-trend / against-trend (H4), agreement with passed v2b model engines")
    a = split(R, sets["v2b model engines (passed)"], 15)
    t2 = R.assign(agreed=a).groupby(["against", "agreed"])["r"].agg(["size", "mean"]).round(3)
    print(t2.to_string())
    print("\n== CHECK 3: REF book variants (agreement only from 2021-01; compared on 2021-07..2025-06)")
    X = sets["v2b model engines (passed)"]; out = []
    variants = [("full REF", None, None)] + [(f"agreed only, w={w}", "filter", w) for w in (0, 15, 30)] \
        + [(f"agreed 1.5 / rest 0.5, w={w}", "weight", w) for w in (0, 15, 30)]
    for name, kind, w in variants:
        T = {}
        for n, d in Tall.items():
            d = d.copy()
            if kind:
                inn = (d["t"] >= DEV[0]) & (d["t"] <= DEV[1])
                ag = split(d, X, w)
                if kind == "filter":
                    d.loc[inn & ~ag, "r"] = 0.0
                else:
                    d.loc[inn & ag, "r"] *= 1.5; d.loc[inn & ~ag, "r"] *= 0.5
            T[n] = d
        x = ref_book(T); x = x[(x.index >= CMP[0]) & (x.index <= CMP[1])]
        kept = sum(int(((d["t"] >= CMP[0]) & (d["t"] <= CMP[1]) & (d["r"] != 0)).sum()) for d in T.values())
        out.append({"variant": name, "sharpe": sh(x), **{str(y): sh(x[x.index.year == y]) for y in range(2021, 2026)},
                    "top10_days%": 100 * x.nlargest(10).sum() / x.sum() if x.sum() > 0 else np.nan,
                    "win_months%": 100 * (x.groupby(x.index.to_period("M")).sum() > 0).mean(),
                    "trades/day": round(kept / len(pd.bdate_range(*CMP)), 1)})
    O = pd.DataFrame(out); print(O.round(3).to_string(index=False))
    O.to_csv(REPORTS / "sub_agree_checks_dev.csv", index=False)


if __name__ == "__main__":
    main()
