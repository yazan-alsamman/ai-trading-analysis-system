"""ADAPT_PLAN: monthly retrains in TEST (2025-07..2026-11) for all 93 engine x combo of step 3. Sharded: argv k/n.
Each engine-combo saved to SUB/adapt_parts/<engine>__<combo>.parquet (row, score); merge -> adapt_test_scores.parquet."""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd

from ..registry import verify
from .cand_lab import load
from .sub_step1 import SUB
from .sub_step3 import candidates, fit_predict, options
from .unified_stage0 import DEST

PLAN = "gold_ai/plans/ADAPT_PLAN.md"; PARTS = SUB / "adapt_parts"


def train(k: int, n: int) -> None:
    verify(PLAN); PARTS.mkdir(exist_ok=True)
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    F = pd.read_parquet(DEST / "features.parquet"); force_t = b.index[np.minimum(C["force"].to_numpy(), len(b) - 1)]
    jobs = sorted((e, c) for e, cs in options().items() for c in cs)
    cnt = C["engine"].value_counts(); jobs = sorted(jobs, key=lambda j: -cnt.get(j[0], 0))[k::n]
    cuts = pd.date_range("2025-07-01", "2026-11-01", freq="MS")
    for e, col in jobs:
        out = PARTS / f"{e.replace(':', '_').replace('$', 'D')}__{col}.parquet"
        if out.exists():
            continue
        t0 = time.time(); m = (C["engine"] == e).to_numpy(); Ce = C[m]
        X = F.iloc[Ce["tid"].to_numpy()].reset_index(drop=True)
        w = 1.0 / Ce["cid"].map(Ce["cid"].value_counts()).to_numpy(); y = Ce[col].to_numpy(); tt = Ce["t"]; ft = force_t[m]
        rows, sc = [], []
        for Cu in cuts:
            tr = (tt < Cu).to_numpy() & (ft < Cu.tz_localize("UTC")) & np.isfinite(y)
            te = ((tt >= Cu) & (tt < Cu + pd.DateOffset(months=1))).to_numpy()
            if te.sum() == 0 or tr.sum() < 500:
                continue
            rows.append(Ce.index.to_numpy()[te]); sc.append(fit_predict(X[tr], y[tr], w[tr], X[te]))
        pd.DataFrame({"row": np.concatenate(rows) if rows else [], "engine": e, "combo": col,
                      "score": np.concatenate(sc) if sc else []}).to_parquet(out)
        print(e, col, f"{time.time() - t0:.0f}s", flush=True)


def merge() -> None:
    P = pd.concat([pd.read_parquet(p) for p in sorted(PARTS.glob("*.parquet"))], ignore_index=True)
    P.to_parquet(SUB / "adapt_test_scores.parquet"); print("merged", len(P), P.groupby(["engine", "combo"]).ngroups, "engine-combos")


if __name__ == "__main__":
    if sys.argv[1] == "merge":
        merge()
    else:
        k, n = map(int, sys.argv[1].split("/")); train(k, n)
