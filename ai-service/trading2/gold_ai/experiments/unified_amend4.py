"""AMEND4: out-of-sample test on 2024-01 .. 2026-11-05 of the 3 family engines chosen by the book build on A.
Monthly M1-style family models (same fit as stage 3), AMEND3 selection, book-build equal risk, luck check (20 seeds)."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .unified_book_build import eq_risk, random_inside
from .unified_eoe import Q, class_weight
from .unified_scorecard import reference
from .unified_stage0 import DEST, PLAN
from .unified_stage2 import opportunity
from .unified_stage3 import fit_predict, spec_for_year
from .unified_stage4 import daily, realised, run

AMEND4 = PLAN.parent / "UNIFIED_ENGINE_PLAN_AMEND4.md"
FAMS = ["MODEL:drop_from_high_trend", "LEVELS:break_ROUND", "MODEL:vwap_pullback"]
WIN = {"2024-01..2025-06": ("2024-01-01", "2025-06-30"), "2025-07..2026-11": ("2025-07-01", "2026-11-05"),
       "2024-01..2026-11": ("2024-01-01", "2026-11-05"), "A 2019-23 (info)": ("2019-01-01", "2023-12-31")}


def scores(T: pd.DataFrame, F: pd.DataFrame, b) -> pd.DataFrame:
    old = pd.read_parquet(DEST / "stage3_scores_M1.parquet")
    old = old[T.loc[old["tid"], "family"].isin(FAMS).to_numpy() & (T.loc[old["tid"], "t"] < "2024-01-01").to_numpy()]
    t = T["t"]; force_t = b.index[np.minimum(T["force"].to_numpy(), len(b) - 1)]
    out = [old]; cache = {}
    for C in pd.date_range("2024-01-01", "2026-11-01", freq="MS"):
        t0 = time.time()
        if C.year not in cache:
            cache = {C.year: spec_for_year(T, C.year)}
        yR, y1, extra = cache[C.year]
        X = pd.concat([F, extra], axis=1)
        tr = (t < C).to_numpy() & (force_t < C.tz_localize("UTC")) & np.isfinite(yR) & ~pd.isna(y1)
        te = ((t >= C) & (t < C + pd.DateOffset(months=1))).to_numpy()
        for f in FAMS:
            m = (T["family"] == f).to_numpy(); a, e = tr & m, te & m
            if e.sum() == 0 or a.sum() < 500:
                continue
            s, p = fit_predict(X[a], yR[a], y1[a].astype(int), T["w_opp"].to_numpy()[a], X[e])
            out.append(pd.DataFrame({"tid": np.flatnonzero(e), "cut": C, "score": s, "p1": p}))
        print("cut", C.date(), f"{time.time() - t0:.0f}s", flush=True)
    return pd.concat(out, ignore_index=True)


def metrics(d: pd.Series) -> dict:
    out = {}
    for name, (a, z) in WIN.items():
        x = d[(d.index >= a) & (d.index <= z)]
        mo = x.groupby(x.index.to_period("M")).sum(); vol = x.std() * np.sqrt(252); eq = x.cumsum()
        out |= {f"{name} sharpe": x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan,
                f"{name} win_days%": 100 * (x[x != 0] > 0).mean(), f"{name} win_months%": 100 * (mo > 0).mean(),
                f"{name} maxDD/vol": (eq - eq.cummax()).min() / vol if vol else np.nan}
    return out


def books(P: pd.DataFrame) -> pd.DataFrame:
    P = P.assign(wr=P["w"] * P["rr"])
    return pd.DataFrame({f: daily(P[P["engine"] == f], "wr") for f in FAMS})


def main() -> None:
    sha = verify(PLAN); s4 = verify(AMEND4)
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet"); F = pd.read_parquet(DEST / "features.parquet")
    opp = opportunity(b, T); T["cid"] = opp["cid"].to_numpy()
    T["w_opp"] = 1.0 / T["cid"].map(T["cid"].value_counts()).to_numpy()
    T["rr"] = realised(T); T["w"] = class_weight(T); T["engine"] = T["family"]
    S = scores(T, F, b); S.to_parquet(DEST / "amend4_scores.parquet")
    fam_of = T.loc[S["tid"], "family"].to_numpy()
    P = pd.concat([run(T, S[fam_of == f], q_fixed=Q, p1_floor=False)[0].assign(engine=f) for f in FAMS])
    P.to_parquet(DEST / "amend4_selected.parquet")
    D = books(P)
    ref = reference(b); D = D.reindex(ref.index, fill_value=0.0)
    three = eq_risk(D)
    both = eq_risk(D.assign(REF=ref)[["REF"] + FAMS], {"REF": pd.Timestamp("2019-01-01")})
    luck3, luckB = [], []
    for sd in range(20):
        Dr = books(random_inside(T, P, sd)).reindex(ref.index, fill_value=0.0)
        luck3.append(eq_risk(Dr)); luckB.append(eq_risk(Dr.assign(REF=ref)[["REF"] + FAMS], {"REF": pd.Timestamp("2019-01-01")}))
    rows = [{"book": "REFERENCE BOOK5+TRIAD", **metrics(ref)}, {"book": "REF + 3 engines", **metrics(both)},
            {"book": "3 engines", **metrics(three)}]
    rows += [{"book": "engine " + f, **metrics(D[f])} for f in FAMS]
    L3 = pd.DataFrame([metrics(x) for x in luck3]); LB = pd.DataFrame([metrics(x) for x in luckB])
    rows += [{"book": "luck median: 3 random-inside", **L3.median().to_dict()}, {"book": "luck median: REF + 3 random-inside", **LB.median().to_dict()}]
    R = pd.DataFrame(rows)
    sel = (P["t"] >= "2024-01-01")
    print("trades 2024-01..2026-11 per engine:", P[sel].groupby("engine").size().to_dict())
    k = ref.index >= "2024-01-01"
    print("corr(3 engines, REF) 2024-26:", round(float(np.corrcoef(three[k], ref[k])[0, 1]), 3))
    for w in ("2024-01..2025-06", "2025-07..2026-11"):
        c = f"{w} sharpe"
        print(f"luck {w}: 3-book beats {int((L3[c] < metrics(three)[c]).sum())}/20, REF+3 beats {int((LB[c] < metrics(both)[c]).sum())}/20")
    pd.set_option("display.width", 260)
    for w in WIN:
        print(f"\n== {w}"); print(R[["book"] + [c for c in R.columns if c.startswith(w)]].round(3).to_string(index=False))
    R.to_csv(REPORTS / "unified_amend4_scorecard.csv", index=False)
    log_run("UNIFIED_AMEND4", "finished", plan=sha[:12], amend4=s4[:12], engines=",".join(FAMS))


if __name__ == "__main__":
    main()
