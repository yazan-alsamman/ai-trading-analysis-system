"""Plan AGREE_SELECTOR_PLAN.md: causal cross-engine agreement / conflict (other source, previous 30 min incl. same minute)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .book_triad import END, st
from .cand_lab import load
from .new_engine_screen import equal_risk
from .trend_filter import OURS, TRI, trades

PLAN = PKG / "plans" / "AGREE_SELECTOR_PLAN.md"
GROUP = {"MODEL": "MODEL", "$50": "$50", "ZONES": "ZONES", "LEVELS": "LEV", "T_LEVELS": "LEV", "COMP": "COMP",
         "T_TREND": "T_TREND", "T_SWARM": "T_SWARM"}
ENG_A = ["MODEL", "$50", "LEVELS", "COMP", "T_LEVELS", "T_TREND"]
WIN_NS = 30 * 60 * 10**9


def label(T: dict, engines: list[str], tri_from) -> dict[str, pd.DataFrame]:
    """Adds 'cls' in {confirmed, conflict, alone} using only `engines` as sources (TRIAD sources only from tri_from)."""
    src = []
    for n in engines:
        d = T[n]
        if n.startswith("T_") and tri_from is not None:
            d = d[d["t"] >= tri_from]
        src.append(pd.DataFrame({"g": GROUP[n], "side": d["side"].to_numpy(), "ns": d["ns"].to_numpy()}))
    S = pd.concat(src)
    arr = {(g, s): np.sort(x["ns"].to_numpy()) for (g, s), x in S.groupby(["g", "side"])}
    out = {}
    for n in engines:
        d = T[n].copy(); ns = d["ns"].to_numpy(); sd = d["side"].to_numpy()
        conf = np.zeros(len(d), bool); conl = np.zeros(len(d), bool)
        for (g, s), a in arr.items():
            if g == GROUP[n]:
                continue
            cnt = np.searchsorted(a, ns, "right") - np.searchsorted(a, ns - WIN_NS, "left")
            conf |= (cnt > 0) & (sd == s); conl |= (cnt > 0) & (sd == -s)
        d["cls"] = np.where(conl, "conflict", np.where(conf, "confirmed", "alone"))
        out[n] = d
    return out


def mult(cls: np.ndarray, arm: str) -> np.ndarray:
    w = np.ones(len(cls))
    if arm in ("W_AGREE", "BOTH"):
        w[cls == "confirmed"] = 2.0
    if arm in ("D_CONFLICT", "BOTH"):
        w[cls == "conflict"] = 0.0
    return w


def main() -> None:
    sha = verify(PLAN)
    log_run("AGREE_SELECTOR", "started", plan=sha[:12])
    b = load(); T = trades(b)
    ix = b.index.as_unit("ns").asi8
    for n in T:
        T[n]["ns"] = ix[T[n]["pos"].to_numpy()]
    LA = label(T, ENG_A, None)
    LB = label(T, OURS + list(TRI), pd.Timestamp("2025-01-01"))
    days = pd.bdate_range("2018-01-01", END)
    kA = (days >= "2019-01-01") & (days <= "2023-12-31"); kB = (days >= "2025-07-01") & (days <= END)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    desc = []
    for w, L, (a, z) in (("A", LA, ("2019-01-01", "2023-12-31")), ("B", LB, ("2025-07-01", END))):
        for n, d in L.items():
            x = d[(d["t"] >= a) & (d["t"] <= z)]
            for c in ("confirmed", "alone", "conflict"):
                y = x[x["cls"] == c]
                desc.append({"window": w, "engine": n, "class": c, "share%": 100 * len(y) / max(len(x), 1), "n": len(y), "R": y["r"].mean()})
    rows = []
    for arm in ("BASE", "W_AGREE", "D_CONFLICT", "BOTH"):
        def daily(L):
            return pd.DataFrame({n: pd.Series(d["r"].to_numpy() * mult(d["cls"].to_numpy(), arm), index=d["t"]).groupby(level=0).sum()
                                 .reindex(days, fill_value=0.0) for n, d in L.items()})
        DB = daily(LB)
        b5 = equal_risk(DB, start, OURS, "2024-01")
        tri = (DB[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
        sB = equal_risk(pd.DataFrame({"BOOK5": b5, "TRIAD": tri}), {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")},
                        ["BOOK5", "TRIAD"], "2024-01")
        DA = daily(LA)
        oA = equal_risk(DA, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
        sA = equal_risk(pd.DataFrame({"OURS": oA, "TRIAD": DA["T_LEVELS"] + 0.5 * DA["T_TREND"]}),
                        {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
        for w, s, k in (("A", sA, kA), ("B", sB, kB)):
            rows.append({"arm": arm, "window": w, **st(s[k]), "total": s[k].sum()})
    R = pd.DataFrame(rows); X = pd.DataFrame(desc)
    R.to_csv(REPORTS / "agree_selector.csv", index=False); X.to_csv(REPORTS / "agree_selector_desc.csv", index=False)
    pd.set_option("display.width", 260)
    print(X.pivot_table(index=["window", "engine"], columns="class", values=["share%", "R"]).round(3).to_string())
    for w in ("A", "B"):
        x = X[X["window"] == w]
        print(w, "pooled R by class:", {c: round((g["R"] * g["n"]).sum() / g["n"].sum(), 3) for c, g in x.groupby("class")})
    print(R.round(3).to_string(index=False))
    S = R.pivot(index="arm", columns="window", values="dSharpe"); Tp = R.pivot(index="arm", columns="window", values="top10%")
    base = S.loc["BASE"]; ok = []
    for a in S.index.drop("BASE"):
        ca = S.loc[a, "A"] >= base["A"] + 0.10 and S.loc[a, "B"] >= base["B"]
        cb = S.loc[a, "B"] >= base["B"] + 0.10 and S.loc[a, "A"] >= base["A"]
        if (ca or cb) and Tp.loc[a, "B"] <= Tp.loc["BASE", "B"] + 3:
            ok.append(a)
    ch = max(ok, key=lambda a: S.loc[a, "B"]) if ok else None
    print("PASSING:", ok, "| CHOSEN:", ch or "none -> BOOK5 as is")
    log_run("AGREE_SELECTOR", "finished", plan=sha[:12], chosen=str(ch))


if __name__ == "__main__":
    main()
