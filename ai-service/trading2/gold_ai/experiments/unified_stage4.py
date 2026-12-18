"""UNIFIED_ENGINE_PLAN stage 4 (+ AMEND1): selection from out-of-sample scores, then the scorecard.
Per month M and family: threshold = quantile (1 - q) of the family's scores in [M - 12 months, M) (>= 50 scores, else the
family does not trade that month); P1 floor = median of the family's p1 in the same window.
q in {2, 5, 10, 20}% chosen each January Y >= 2019 by the daily Sharpe of year Y-1 selections (2019 from 2018 scores).
From 2021: a family pauses in month M if its selected trades in [M - 24 months, M) sum below 0.
One trade per opportunity (D3, first qualifying trade). Each trade 1R. Realised R = chosen-exit R of its year's spec.
Baselines (same trades per day as the engine): BL1 top net30, BL2 top family past-12-month mean yR, BL3 random (20 seeds)."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .unified_scorecard import reference, scorecard
from .unified_stage0 import DEST, PLAN
from .unified_stage2 import AMEND, opportunity
from .unified_stage3 import spec_for_year

QS = (0.02, 0.05, 0.10, 0.20)


def realised(T: pd.DataFrame) -> np.ndarray:
    r = np.full(len(T), np.nan); yr = T["t"].dt.year.to_numpy()
    for Y in np.unique(yr):
        yR, _, _ = spec_for_year(T, int(Y)); k = yr == Y; r[k] = yR[k]
    return r


def select_month(D: pd.DataFrame, hist: pd.DataFrame, q: float, paused: set, p1_floor: bool = True) -> np.ndarray:
    """D: this month's scored trades; hist: scored trades of the previous 12 months. Returns a boolean keep mask."""
    g = hist.groupby("family")
    thr = g["score"].quantile(1 - q); p1m = g["p1"].median(); n = g.size()
    ok_f = n[n >= 50].index.difference(list(paused))
    keep = D["family"].isin(ok_f).to_numpy()
    keep &= D["score"].to_numpy() >= D["family"].map(thr).to_numpy()
    if p1_floor:
        keep &= D["p1"].to_numpy() >= D["family"].map(p1m).to_numpy()
    return keep


def run(T: pd.DataFrame, S: pd.DataFrame, q_fixed: float | None = None, p1_floor: bool = True) -> tuple[pd.DataFrame, dict]:
    """Sequential month loop. S: tid, score, p1 (out of sample). Returns selected trades and the q per year."""
    X = T.loc[S["tid"]].assign(score=S["score"].to_numpy(), p1=S["p1"].to_numpy()).dropna(subset=["score", "p1"])
    X["M"] = X["t"].dt.to_period("M")
    months = sorted(X["M"].unique())
    qs = (q_fixed,) if q_fixed is not None else QS
    sel_by_q = {q: [] for q in qs}; qy = {}; chosen = []
    for M in months:
        hist = X[(X["M"] >= M - 12) & (X["M"] < M)]
        D = X[X["M"] == M]
        for q in qs:
            past = pd.concat(sel_by_q[q]) if sel_by_q[q] else X.iloc[:0]
            paused = set()
            if M.year >= 2021 and len(past):
                w = past[(past["M"] >= M - 24) & (past["M"] < M)]
                s = w.groupby("family")["rr"].sum(); paused = set(s[s < 0].index)
            k = select_month(D, hist, q, paused, p1_floor)
            sel_by_q[q].append(D[k])
        Y = M.year
        if Y not in qy:
            if q_fixed is not None:
                qy[Y] = q_fixed
            elif Y <= 2018:
                qy[Y] = 0.05
            else:
                best, bs = None, -np.inf
                for q in QS:
                    p = pd.concat(sel_by_q[q]); p = p[p["t"].dt.year == Y - 1]
                    d = p.groupby("t")["rr"].sum().reindex(pd.bdate_range(f"{Y - 1}-01-01", f"{Y - 1}-12-31"), fill_value=0.0)
                    sh = d.mean() / d.std() * np.sqrt(252) if d.std() > 0 else -np.inf
                    if sh > bs:
                        best, bs = q, sh
                qy[Y] = best
        chosen.append(sel_by_q[qy[Y]][-1])
    P = pd.concat(chosen)
    P = P.sort_values("pos", kind="stable").drop_duplicates("cid")          # one trade per opportunity
    return P, qy


def daily(P: pd.DataFrame, col: str = "rr") -> pd.Series:
    return P.groupby("t")[col].sum().reindex(pd.bdate_range("2018-01-01", "2026-11-05"), fill_value=0.0)


def baselines(T: pd.DataFrame, P: pd.DataFrame, F: pd.DataFrame) -> dict[str, pd.Series]:
    """Same number of trades per day as the engine, one per opportunity, from all eligible trades that day."""
    per_day = P.groupby("t").size()
    U = T[T["t"].isin(per_day.index)].copy()
    U["net30"] = F.loc[U.index, "net30"].to_numpy()
    U["M"] = U["t"].dt.to_period("M")
    fm = U.groupby(["family", "M"])["rr"].mean().rename("fm").reset_index()
    fm["fam12"] = fm.groupby("family")["fm"].transform(lambda s: s.shift(1).rolling(12, min_periods=3).mean())
    U = U.merge(fm[["family", "M", "fam12"]], on=["family", "M"], how="left")
    U = U.sort_values("pos").drop_duplicates("cid")
    out = {}
    for name, col in (("BL1_net30", "net30"), ("BL2_family_past", "fam12")):
        top = U.sort_values(["t", col], ascending=[True, False]).groupby("t").head(1_000_000)
        top["rk"] = top.groupby("t").cumcount()
        top = top[top["rk"] < top["t"].map(per_day).to_numpy()]
        out[name] = daily(top)
    rs = []
    for sd in range(20):
        rng = np.random.default_rng(sd)
        r = U.assign(u=rng.random(len(U))).sort_values(["t", "u"])
        r["rk"] = r.groupby("t").cumcount(); r = r[r["rk"] < r["t"].map(per_day).to_numpy()]
        rs.append(daily(r))
    out["BL3_random_mean20"] = pd.concat(rs, axis=1).mean(1)
    return out


def main() -> None:
    arms = sys.argv[1:] or ["M3", "M2", "M1"]
    monthly = "--monthly" in arms; arms = [a for a in arms if not a.startswith("--")]
    sha = verify(PLAN); sha2 = verify(AMEND)
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet"); F = pd.read_parquet(DEST / "features.parquet")
    T["cid"] = opportunity(b, T)["cid"].to_numpy(); T["rr"] = realised(T)
    ref = reference(b)
    rows, extra = [], []
    for arm in arms:
        S = pd.read_parquet(DEST / f"stage3_scores_{arm}{'_monthly' if monthly else ''}.parquet")
        P, qy = run(T, S)
        d = daily(P)
        sc = scorecard(d, P[["t", "rr"]].rename(columns={"rr": "r"}))
        rows.append({"arm": arm, **sc, "q_by_year": qy, "trades": len(P)})
        for name, s in baselines(T, P, F).items():
            extra.append({"arm": arm, "baseline": name, **{k: v for k, v in scorecard(s).items() if k.startswith(("A_sharpe", "B_sharpe", "A_top", "B_top"))}})
        P.to_parquet(DEST / f"stage4_selected_{arm}{'_monthly' if monthly else ''}.parquet")
        print(arm, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in rows[-1].items() if k.startswith(("A_", "B_", "q_", "trades"))}, flush=True)
    R = pd.DataFrame(rows); E = pd.DataFrame(extra)
    R = pd.concat([R, pd.DataFrame([{"arm": "REFERENCE BOOK5+TRIAD", **scorecard(ref)}])], ignore_index=True)
    tag = "_monthly" if monthly else ""
    R.to_csv(REPORTS / f"unified_stage4_scorecard{tag}.csv", index=False); E.to_csv(REPORTS / f"unified_stage4_baselines{tag}.csv", index=False)
    pd.set_option("display.width", 250)
    print(R[[c for c in R.columns if c.startswith(("arm", "A_sharpe", "A_top", "B_sharpe", "B_top", "A_R/", "B_R/", "A_trades", "B_trades", "sharpe_"))]].round(3).to_string(index=False))
    print(E.round(3).to_string(index=False))
    log_run("UNIFIED_STAGE4", "finished", plan=sha[:12], amend=sha2[:12], arms=",".join(arms), monthly=monthly)


if __name__ == "__main__":
    main()
