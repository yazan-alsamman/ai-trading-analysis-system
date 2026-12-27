"""UNIFIED_ENGINE_PLAN AMEND3: engine of engines.
Each of the 5 classes is an independent engine: per-family monthly threshold (top 10% of the family's previous 12 months of
scores, >= 50), 24-month pause rule from 2021, one trade per opportunity inside the engine. Trade weight = number of distinct
classes among the families that produced it. Engines combined with equal risk (new_engine_screen.equal_risk) from 2019-01.
Shown: the layer vs the reference, a flat book (same q, no engines/weights), random inside each engine, correlation, and
reference + layer as a two-engine equal-risk book."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .new_engine_screen import equal_risk
from .unified_scorecard import reference, scorecard
from .unified_stage0 import DEST, PLAN
from .unified_stage2 import AMEND, CLASS_CODE, opportunity
from .unified_stage4 import daily, realised, run

AMEND3 = PLAN.parent / "UNIFIED_ENGINE_PLAN_AMEND3.md"
Q = 0.10
ENG = list(CLASS_CODE)


def class_weight(T: pd.DataFrame) -> np.ndarray:
    fc = pd.read_csv(DEST / "family_class.csv").set_index("family")["class"]
    return np.array([len({fc.get(f, c) for f in fs}) for fs, c in zip(T["fams"], T["class"])], dtype=float)


def engines_select(T: pd.DataFrame, S: pd.DataFrame) -> pd.DataFrame:
    out = []
    for e in ENG:
        Se = S[T.loc[S["tid"], "class"].to_numpy() == e]
        P, _ = run(T, Se, q_fixed=Q, p1_floor=False)
        out.append(P.assign(engine=e))
    return pd.concat(out)


def book(P: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    D = pd.DataFrame({e: daily(P[P["engine"] == e].assign(wr=lambda x: x["w"] * x["rr"]), "wr") for e in ENG})
    start = {e: pd.Timestamp("2018-01-01") for e in ENG}
    return equal_risk(D, start, ENG, "2019-01"), D


def random_inside(T: pd.DataFrame, P: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Per engine and day: the same number of trades drawn at random from that engine's candidates that day (one per cid)."""
    rng = np.random.default_rng(seed); out = []
    per = P.groupby(["engine", "t"]).size()
    for e in ENG:
        U = T[(T["class"] == e) & T["t"].isin(per.loc[e].index)].sort_values("pos").drop_duplicates("cid")
        U = U.assign(u=rng.random(len(U))).sort_values(["t", "u"])
        U = U[U.groupby("t").cumcount().to_numpy() < U["t"].map(per.loc[e]).to_numpy()]
        out.append(U.assign(engine=e))
    return pd.concat(out)


def main() -> None:
    arms = [a for a in sys.argv[1:]] or ["M2", "M1"]
    sha = verify(PLAN); verify(AMEND); sha3 = verify(AMEND3)
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet")
    T["cid"] = opportunity(b, T)["cid"].to_numpy(); T["rr"] = realised(T); T["w"] = class_weight(T)
    ref = reference(b)
    rows = []
    for arm in arms:
        S = pd.read_parquet(DEST / f"stage3_scores_{arm}.parquet")
        P = engines_select(T, S)
        lay, D = book(P)
        flat, _ = run(T, S, q_fixed=Q, p1_floor=False)
        rnd = []
        for sd in range(20):
            R = random_inside(T, P, sd)
            rnd.append(book(R)[0])
        rnd = pd.concat(rnd, axis=1).mean(1)
        both = equal_risk(pd.DataFrame({"REF": ref, "EOE": lay.reindex(ref.index, fill_value=0.0)}),
                          {"REF": pd.Timestamp("2019-01-01"), "EOE": pd.Timestamp("2019-01-01")}, ["REF", "EOE"], "2019-01")
        A = (ref.index >= "2019-01-01") & (ref.index < "2024-01-01")
        corr = float(np.corrcoef(ref[A], lay.reindex(ref.index, fill_value=0.0)[A])[0, 1])
        for name, d, tr in (("layer", lay, None), ("flat_q10", daily(flat), None), ("random_inside_mean20", rnd, None),
                            ("REF+layer", both, None)):
            rows.append({"arm": arm, "book": name, **scorecard(d)})
        for e in ENG:
            rows.append({"arm": arm, "book": "engine:" + e, **scorecard(D[e])})
        print(arm, "trades/day per engine on A:",
              P[(P["t"] >= "2019-01-01") & (P["t"] < "2024-01-01")].groupby("engine").size().div(1305).round(2).to_dict(),
              "corr with REF on A:", round(corr, 3), flush=True)
        P.to_parquet(DEST / f"eoe_selected_{arm}.parquet")
    rows.append({"arm": "-", "book": "REFERENCE BOOK5+TRIAD", **scorecard(ref)})
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "unified_eoe_scorecard.csv", index=False)
    pd.set_option("display.width", 250)
    cols = ["arm", "book", "A_sharpe", "A_top10%", "A_win_days%", "A_win_months%", "A_maxDD/vol", "B_sharpe", "B_top10%"]
    cols += [c for c in R.columns if c.startswith("sharpe_") and int(c[-4:]) <= 2023]
    print(R[cols].round(3).to_string(index=False))
    log_run("UNIFIED_EOE", "finished", plan=sha[:12], amend3=sha3[:12], arms=",".join(arms))


if __name__ == "__main__":
    main()
