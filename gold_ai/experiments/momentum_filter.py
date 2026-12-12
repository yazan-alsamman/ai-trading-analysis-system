"""Plan MOMENTUM_FILTER_PLAN.md: drop low-momentum selected trades; BOOK5 + TRIAD daily Sharpe in A (2019-23) and B (2025-07..2026-11)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import PKG, REPORTS
from .book_triad import END, st
from .cand_lab import load
from .mp_features import market_context, market_features
from .new_engine_screen import equal_risk
from .trend_filter import OURS, TRI, trades

PLAN = PKG / "plans" / "MOMENTUM_FILTER_PLAN.md"
F3 = ["slope_h1", "slope_h4", "pd_behind"]
A0, A1 = "2019-01-01", "2023-12-31"


def scores(b, T: dict) -> dict:
    ctx = market_context(b)
    X = {n: market_features(ctx, (d["pos"] - 1).clip(lower=0).to_numpy(), d["side"].to_numpy())[F3].replace([np.inf, -np.inf], np.nan)
         for n, d in T.items()}
    allA = pd.concat([X[n][((d["t"] >= A0) & (d["t"] <= A1)).to_numpy()] for n, d in T.items()], ignore_index=True)
    ref = {f: np.sort(allA[f].dropna().to_numpy()) for f in F3}
    cdf = lambda f, v: np.where(np.isfinite(v), np.searchsorted(ref[f], v, "right") / len(ref[f]), np.nan)  # noqa: E731
    P = {n: pd.DataFrame({f: cdf(f, X[n][f].to_numpy()) for f in F3}) for n in T}
    PA = pd.concat([P[n][((d["t"] >= A0) & (d["t"] <= A1)).to_numpy()] for n, d in T.items()], ignore_index=True)
    sA = PA.mean(1)
    c20, c40 = np.nanquantile(sA, 0.2), np.nanquantile(sA, 0.4)
    out = {}
    for n, d in T.items():
        p = P[n]; sc = p.mean(1).to_numpy()
        d = d.copy()
        d["score"] = sc
        d["drop_M20"] = np.isfinite(sc) & (sc < c20)
        d["drop_M40"] = np.isfinite(sc) & (sc < c40)
        d["drop_LOW3"] = (p < 0.4).all(1).to_numpy() & p.notna().all(1).to_numpy()
        out[n] = d
    print("score cuts from A: 20% =", round(c20, 3), "40% =", round(c40, 3), flush=True)
    return out


def main(plan=PLAN, tag: str = "MOMENTUM_FILTER", only: list[str] | None = None, prefix: str = "") -> None:
    """only: engines the filter applies to (None = all); arm names get `prefix`."""
    sha = verify(plan)
    log_run(tag, "started", plan=sha[:12])
    b = load(); T = scores(b, trades(b))
    days = pd.bdate_range("2018-01-01", END)
    kA = (days >= A0) & (days <= A1); kB = (days >= "2025-07-01") & (days <= END)
    start = {"MODEL": pd.Timestamp("2018-01-01"), "$50": pd.Timestamp("2018-01-01"), "LEVELS": pd.Timestamp("2019-01-01"),
             "COMP": pd.Timestamp("2016-01-01"), "ZONES": T["ZONES"]["t"].min()}
    rows, removed = [], []
    for arm in ["BASE", "M20", "M40", "LOW3"]:
        D = {}
        for n, d in T.items():
            use = arm != "BASE" and (only is None or n in only)
            drop = d[f"drop_{arm}"] if use else pd.Series(False, index=d.index)
            for w, k in (("A", (d["t"] >= A0) & (d["t"] <= A1)), ("B", (d["t"] >= "2025-07-01") & (d["t"] <= END))):
                y = d[k & drop]
                removed.append({"arm": arm if arm == "BASE" else prefix + arm, "engine": n, "window": w, "removed": len(y), "of": int(k.sum()),
                                "R_removed": y["r"].sum(), "R_removed_mean": y["r"].mean(), "R_kept_mean": d[k & ~drop]["r"].mean()})
            D[n] = d[~drop].groupby("t")["r"].sum().reindex(days, fill_value=0.0)
        D = pd.DataFrame(D)
        res = {}
        b5 = equal_risk(D, start, OURS, "2024-01")
        tri = (D[list(TRI)] * pd.Series(TRI)).sum(1); tri[tri.index < "2025-01-01"] = 0.0
        BK = pd.DataFrame({"BOOK5": b5, "TRIAD": tri})
        res["B"] = equal_risk(BK, {"BOOK5": pd.Timestamp("2024-01-01"), "TRIAD": pd.Timestamp("2025-01-01")}, ["BOOK5", "TRIAD"], "2024-01")
        oA = equal_risk(D, start, ["MODEL", "$50", "LEVELS", "COMP"], "2019-01")
        tA = D["T_LEVELS"] + 0.5 * D["T_TREND"]
        BA = pd.DataFrame({"OURS": oA, "TRIAD": tA})
        res["A"] = equal_risk(BA, {"OURS": pd.Timestamp("2019-01-01"), "TRIAD": pd.Timestamp("2019-01-01")}, ["OURS", "TRIAD"], "2019-01")
        for w, k in (("A", kA), ("B", kB)):
            rows.append({"arm": arm if arm == "BASE" else prefix + arm, "window": w, **st(res[w][k]), "total": res[w][k].sum()})
    R = pd.DataFrame(rows); X = pd.DataFrame(removed)
    out = tag.lower()
    R.to_csv(REPORTS / f"{out}.csv", index=False); X.to_csv(REPORTS / f"{out}_removed.csv", index=False)
    pd.set_option("display.width", 260)
    print(R.round(3).to_string(index=False)); print(X[X["arm"] != "BASE"].round(3).to_string(index=False))
    S = R.pivot(index="arm", columns="window", values="dSharpe"); Tp = R.pivot(index="arm", columns="window", values="top10%")
    base = S.loc["BASE"]; ok = []
    for a in S.index.drop("BASE"):
        ca = S.loc[a, "A"] >= base["A"] + 0.10 and S.loc[a, "B"] >= base["B"]
        cb = S.loc[a, "B"] >= base["B"] + 0.10 and S.loc[a, "A"] >= base["A"]
        if (ca or cb) and Tp.loc[a, "B"] <= Tp.loc["BASE", "B"] + 3:
            ok.append(a)
    ch = max(ok, key=lambda a: S.loc[a, "B"]) if ok else None
    print("PASSING:", ok, "| CHOSEN (candidate only, needs FORWARD):", ch or "none -> no filter")
    log_run(tag, "finished", plan=sha[:12], chosen=str(ch))


if __name__ == "__main__":
    main()
