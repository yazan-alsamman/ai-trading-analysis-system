"""Plan DEDUP_PLAN.md: same-side cross-engine duplicates within W minutes; keep first or split risk. BOOK5 + TRIAD Sharpe A / B."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .book_triad import END, st
from .cand_lab import load
from .momentum_filter import scores
from .new_engine_screen import equal_risk
from .trend_filter import OURS, TRI, trades

PLAN = PKG / "plans" / "DEDUP_PLAN.md"
ORDER = ["MODEL", "$50", "ZONES", "LEVELS", "COMP", "T_LEVELS", "T_TREND", "T_SWARM"]
ENG_A = ["MODEL", "$50", "LEVELS", "COMP", "T_LEVELS", "T_TREND"]
A0, A1, B0 = "2019-01-01", "2023-12-31", "2025-07-01"


def clusters(q: pd.DataFrame, w_min: int) -> np.ndarray:
    """Cluster id per trade (q has ts, side, eng). Chronological per side; join the earliest open cluster whose
    anchor is within w_min and has no trade of this engine; else open a new cluster."""
    cid = np.full(len(q), -1, np.int64)
    pri = q["eng"].map({e: i for i, e in enumerate(ORDER)}).to_numpy()
    ts = q["ts"].to_numpy().astype("datetime64[ns]").astype(np.int64)
    W = w_min * 60_000_000_000
    nxt = 0
    for s in (1, -1):
        idx = np.flatnonzero(q["side"].to_numpy() == s)
        idx = idx[np.lexsort((pri[idx], ts[idx]))]
        open_ = []                                   # [anchor_ts, cluster id, set of engines]
        for i in idx:
            open_ = [c for c in open_ if ts[i] - c[0] <= W]
            e = q["eng"].iat[i]
            for c in open_:
                if e not in c[2]:
                    c[2].add(e); cid[i] = c[1]; break
            else:
                open_.append([ts[i], nxt, {e}]); cid[i] = nxt; nxt += 1
    return cid


def weights(T: dict, names: list[str], b, arm: str) -> dict:
    """Per-engine weight per trade (0 = dropped) for one book's engine set."""
    q = pd.concat([T[n].assign(eng=n, row=np.arange(len(T[n]))) for n in names], ignore_index=True)
    q["ts"] = b.index[q["pos"].to_numpy()]
    out = {n: np.ones(len(T[n])) for n in names}
    if arm == "BASE":
        return out, q.assign(k=1, w=1.0)
    W = 15 if arm == "FIRST15" else 30
    q["cid"] = clusters(q, W)
    q["k"] = q.groupby("cid")["cid"].transform("size")
    if arm.startswith("FIRST"):
        pri = q["eng"].map({e: i for i, e in enumerate(ORDER)})
        first = q.assign(p=pri).sort_values(["ts", "p"]).groupby("cid").head(1).index
        q["w"] = 0.0; q.loc[first, "w"] = 1.0
    else:
        q["w"] = 1.0 / q["k"]
    for n in names:
        g = q[q["eng"] == n]
        out[n][g["row"].to_numpy()] = g["w"].to_numpy()
    return out, q


def book(T: dict, WB: dict, WA: dict, days) -> dict:
    DB = pd.DataFrame({n: (T[n]["r"] * WB[n]).groupby(T[n]["t"]).sum().reindex(days, fill_value=0.0) for n in WB})
    DA = pd.DataFrame({n: (T[n]["r"] * WA[n]).groupby(T[n]["t"]).sum().reindex(days, fill_value=0.0) for n in WA})
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    b5 = equal_risk(DB, start, OURS, "2024-01")
    tri = (DB[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
    rB = equal_risk(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")},
                    ["BOOK5", "TRIAD"], "2024-01")
    oA = equal_risk(DA, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
    tA = DA["T_LEVELS"] + 0.5 * DA["T_TREND"]
    rA = equal_risk(pd.DataFrame({"OURS": oA, "TRIAD": tA}), {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")},
                    ["OURS", "TRIAD"], "2019-01")
    return {"A": rA, "B": rB}


def main() -> None:
    sha = verify(PLAN)
    log_run("DEDUP", "started", plan=sha[:12])
    b = load(); T0 = trades(b)
    S = scores(b, T0)
    days = pd.bdate_range("2018-01-01", END)
    kA = (days >= A0) & (days <= A1); kB = (days >= B0) & (days <= END)
    rows, rem, sizes = [], [], []
    res_all = {}
    for combo in (False, True):
        T = {n: (S[n][~S[n]["drop_LOW3"]].reset_index(drop=True) if (combo and n == "MODEL") else T0[n]) for n in T0}
        for arm in ["BASE", "FIRST15", "FIRST30", "SPLIT30"]:
            WB, qB = weights(T, ORDER, b, arm)
            WA, qA = weights(T, ENG_A, b, arm)
            res = book(T, WB, WA, days)
            name = ("LOW3+" if combo else "") + arm
            res_all[name] = res
            for w, k in (("A", kA), ("B", kB)):
                rows.append({"arm": name, "window": w, **st(res[w][k]), "total": res[w][k].sum()})
            if not combo and arm != "BASE":
                for w, q, lo, hi in (("A", qA, A0, A1), ("B", qB, B0, END)):
                    z = q[(q["t"] >= lo) & (q["t"] <= hi)]
                    for n, g in z.groupby("eng"):
                        h = g[g["w"] < 1]
                        rem.append({"arm": arm, "window": w, "engine": n, "trades": len(g), "touched": len(h),
                                    "touched%": 100 * len(h) / len(g), "R_touched": h["r"].sum(), "R_touched_mean": h["r"].mean(),
                                    "R_removed_eff": (h["r"] * (1 - h["w"])).sum()})
                    ks = z.drop_duplicates("cid")["k"].value_counts().sort_index()
                    sizes.append({"arm": arm, "window": w, **{f"k{int(i)}": int(v) for i, v in ks.items()}})
    R = pd.DataFrame(rows); X = pd.DataFrame(rem); Z = pd.DataFrame(sizes)
    R.to_csv(REPORTS / "dedup.csv", index=False); X.to_csv(REPORTS / "dedup_removed.csv", index=False); Z.to_csv(REPORTS / "dedup_sizes.csv", index=False)
    pd.set_option("display.width", 260)
    print(R.round(3).to_string(index=False)); print(X.round(3).to_string(index=False)); print(Z.to_string(index=False))
    P = R[~R["arm"].str.startswith("LOW3+")]
    Sh = P.pivot(index="arm", columns="window", values="dSharpe"); Tp = P.pivot(index="arm", columns="window", values="top10%")
    base = Sh.loc["BASE"]; ok = []
    for a in Sh.index.drop("BASE"):
        ca = Sh.loc[a, "A"] >= base["A"] + 0.10 and Sh.loc[a, "B"] >= base["B"]
        cb = Sh.loc[a, "B"] >= base["B"] + 0.10 and Sh.loc[a, "A"] >= base["A"]
        if (ca or cb) and Tp.loc[a, "B"] <= Tp.loc["BASE", "B"] + 3:
            ok.append(a)
    ch = max(ok, key=lambda a: Sh.loc[a, "B"]) if ok else None
    print("PASSING:", ok, "| CHOSEN (candidate, needs FORWARD):", ch or "none -> BOOK5 unchanged")
    log_run("DEDUP", "finished", plan=sha[:12], chosen=str(ch))


if __name__ == "__main__":
    main()
