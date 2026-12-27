"""UNIFIED_BOOK_BUILD_PLAN: build the book engine by engine, adding an engine only if it raises the book's daily Sharpe on A.
Engines from M1 scores: one per family that has its own model at the last A cut (2023-10-01), one per class for the rest.
Selection inside each engine = AMEND3 rules. Equal risk monthly from 2019-01 (engine with zero std in its 12-month window
gets weight 0). Greedy build from scratch (A) and on top of the reference (B), +0.05 Sharpe minimum gain.
Luck check: the same build A on engines whose trades are drawn at random (same per-day counts), 10 seeds."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .trend_filter import trades as ref_trades
from .unified_eoe import Q, class_weight
from .unified_scorecard import reference, scorecard
from .unified_stage0 import DEST, PLAN
from .unified_stage2 import opportunity
from .unified_stage3 import spec_for_year
from .unified_stage4 import daily, realised, run

BPLAN = PLAN.parent / "UNIFIED_BOOK_BUILD_PLAN.md"
A0, A1 = pd.Timestamp("2019-01-01"), pd.Timestamp("2023-12-31")
DAYS = pd.bdate_range("2018-01-01", "2023-12-31")
MIN_GAIN = 0.05


def engine_of(T: pd.DataFrame, b) -> pd.Series:
    C = pd.Timestamp("2023-10-01")
    yR, y1, _ = spec_for_year(T, 2023)
    force_t = b.index[np.minimum(T["force"].to_numpy(), len(b) - 1)]
    tr = (T["t"] < C).to_numpy() & (force_t < C.tz_localize("UTC")) & np.isfinite(yR) & ~pd.isna(y1)
    cnt = T.loc[tr, "family"].value_counts()
    big = set(cnt[cnt >= 2000].index)
    return pd.Series(np.where(T["family"].isin(big), T["family"], "cls_" + T["class"]), index=T.index)


def books(T: pd.DataFrame, P: pd.DataFrame) -> pd.DataFrame:
    P = P.assign(wr=P["w"] * P["rr"])
    return pd.DataFrame({e: daily(g, "wr").reindex(DAYS, fill_value=0.0) for e, g in P.groupby("engine")})


def eq_risk(D: pd.DataFrame, start: dict | None = None) -> pd.Series:
    """Monthly inverse-vol weights from the previous 12 months (>= 120 days in the window); zero-std engine -> weight 0."""
    X = D.to_numpy(); days = D.index; n = X.shape[1]
    st = np.array([np.datetime64((start or {}).get(c, pd.Timestamp("2018-01-01"))) for c in D.columns])
    W = np.ones_like(X)
    per = days.to_period("M")
    for M in pd.period_range("2019-01", days[-1].to_period("M"), freq="M"):
        a, z = (M.start_time - pd.DateOffset(months=12)).to_datetime64(), M.start_time.to_datetime64()
        cur = per == M
        w = np.zeros(n)
        for j in range(n):
            h = (days.values >= max(a, st[j])) & (days.values < z)
            if h.sum() < 120:
                continue
            sd = X[h, j].std(ddof=1)
            if sd > 0:
                w[j] = 1 / sd
        if (w > 0).any():
            W[cur] = (w > 0).sum() * w / w.sum()
    return pd.Series((W * X).sum(1), index=days)


def sharpe_A(d: pd.Series) -> float:
    x = d[(d.index >= A0) & (d.index <= A1)]
    return float(x.mean() / x.std() * np.sqrt(252)) if x.std() > 0 else -np.inf


def eligible(D: pd.DataFrame) -> list[str]:
    out = []
    for e in D.columns:
        x = D[e][(D.index >= A0) & (D.index <= A1)]
        yrs = [g.mean() / g.std() if g.std() > 0 else -1 for _, g in x.groupby(x.index.year)]
        if sharpe_A(D[e]) > 0 and sum(v > 0 for v in yrs) >= 3:
            out.append(e)
    return out


def greedy(D: pd.DataFrame, base: list[str], cands: list[str], start: dict | None = None) -> tuple[list[str], list[float]]:
    chosen = list(base); path = []
    if not chosen:
        if not cands:
            return [], []
        first = max(cands, key=lambda e: sharpe_A(D[e])); chosen = [first]
    cur = sharpe_A(eq_risk(D[chosen], start)); path.append(cur)
    left = [e for e in cands if e not in chosen]
    while left:
        sc = {e: sharpe_A(eq_risk(D[chosen + [e]], start)) for e in left}
        e = max(sc, key=sc.get)
        if sc[e] < cur + MIN_GAIN:
            break
        chosen.append(e); left.remove(e); cur = sc[e]; path.append(cur)
    return chosen, path


def random_inside(T: pd.DataFrame, P: pd.DataFrame, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed); out = []
    per = P.groupby(["engine", "t"]).size()
    for e in P["engine"].unique():
        pe = per.loc[e]
        U = T[(T["engine"] == e) & T["t"].isin(pe.index)].sort_values("pos").drop_duplicates("cid")
        U = U.assign(u=rng.random(len(U))).sort_values(["t", "u"])
        U = U[U.groupby("t").cumcount().to_numpy() < U["t"].map(pe).to_numpy()]
        out.append(U)
    return pd.concat(out)


def gap_map(b) -> pd.DataFrame:
    R = ref_trades(b); rows = []
    for n in ("MODEL", "$50", "LEVELS", "COMP", "T_LEVELS", "T_TREND"):
        d = R[n]; d = d[(d["t"] >= A0) & (d["t"] <= A1)]
        rows.append(d.assign(engine=n, hour=b.index[d["pos"].to_numpy()].hour))
    G = pd.concat(rows)
    return G.groupby(["hour"])["r"].agg(["size", "sum", "mean"]).round(3)


def main() -> None:
    sha = verify(PLAN); bsha = verify(BPLAN)
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet")
    T["cid"] = opportunity(b, T)["cid"].to_numpy(); T["rr"] = realised(T); T["w"] = class_weight(T)
    T["engine"] = engine_of(T, b).to_numpy()
    S = pd.read_parquet(DEST / "stage3_scores_M1.parquet")
    eng = T.loc[S["tid"], "engine"].to_numpy()
    P = pd.concat([run(T, S[eng == e], q_fixed=Q, p1_floor=False)[0].assign(engine=e) for e in sorted(set(eng))])
    D = books(T, P)
    ref = reference(b).reindex(DAYS, fill_value=0.0)
    el = eligible(D)
    info = pd.DataFrame({"A_sharpe": {e: sharpe_A(D[e]) for e in D.columns},
                         "trades_per_day_A": P[(P["t"] >= A0) & (P["t"] <= A1)].groupby("engine").size() / 1305,
                         "corr_with_REF_A": {e: float(np.corrcoef(ref[(ref.index >= A0)], D[e][(D.index >= A0)])[0, 1]) for e in D.columns}})
    info["eligible"] = info.index.isin(el)
    print(info.sort_values("A_sharpe", ascending=False).round(3).to_string(), flush=True)

    chosenA, pathA = greedy(D, [], el)
    DB = D.assign(REF=ref)
    chosenB, pathB = greedy(DB, ["REF"], el, {"REF": pd.Timestamp("2019-01-01")})
    bookA = eq_risk(D[chosenA]) if chosenA else pd.Series(0.0, index=DAYS)
    bookB = eq_risk(DB[chosenB], {"REF": pd.Timestamp("2019-01-01")})
    print("BUILD A (from scratch):", chosenA, [round(x, 3) for x in pathA], flush=True)
    print("BUILD B (on top of REF):", chosenB, [round(x, 3) for x in pathB], flush=True)

    luck = []
    for sd in range(10):
        Dr = books(T, random_inside(T, P, sd)).reindex(columns=D.columns, fill_value=0.0)
        c, p = greedy(Dr, [], eligible(Dr))
        luck.append({"seed": sd, "engines": len(c), "A_sharpe": p[-1] if p else np.nan})
        print("luck seed", sd, len(c), round(p[-1], 3) if p else None, flush=True)
    L = pd.DataFrame(luck)

    rows = [{"book": "BUILD_A_from_scratch", "engines": len(chosenA), **scorecard(bookA)},
            {"book": "BUILD_B_on_REF", "engines": len(chosenB), **scorecard(bookB)},
            {"book": "ALL_eligible_equal_risk", "engines": len(el), **scorecard(eq_risk(D[el]) if el else pd.Series(0.0, index=DAYS))},
            {"book": "REFERENCE BOOK5+TRIAD", "engines": 8, **scorecard(ref)}]
    R = pd.DataFrame(rows)
    pd.set_option("display.width", 250)
    cols = ["book", "engines", "A_sharpe", "A_top10%", "A_win_days%", "A_win_months%", "A_maxDD/vol"]
    cols += [c for c in R.columns if c.startswith("sharpe_") and 2019 <= int(c[-4:]) <= 2023]
    print(R[cols].round(3).to_string(index=False))
    print("luck check (random engines, same build):", L["A_sharpe"].round(3).tolist(),
          "| real build A beats", int((L["A_sharpe"] < (pathA[-1] if pathA else -np.inf)).sum()), "of", len(L))
    print("gap map, reference on A by entry hour (UTC):"); print(gap_map(b).to_string())
    R.to_csv(REPORTS / "unified_book_build.csv", index=False)
    info.to_csv(REPORTS / "unified_book_build_engines.csv"); L.to_csv(REPORTS / "unified_book_build_luck.csv", index=False)
    log_run("UNIFIED_BOOK_BUILD", "finished", plan=sha[:12], bplan=bsha[:12], chosenA=",".join(chosenA), chosenB=",".join(chosenB))


if __name__ == "__main__":
    main()
