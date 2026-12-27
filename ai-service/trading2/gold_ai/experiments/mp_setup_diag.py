"""Ceiling test for the setup ("identity card") features of plan MODEL_POOLS_PLAN_v2 (requested 2026-12-12).

Same method as mp_diag / mp_xmkt: pools v1 candidates, label and LightGBM settings, 1 seed.
  ceiling     = 5-fold CV by whole weeks inside the period, 3 fold shuffles averaged
  walk-forward = monthly W12 from 2017-07
Sets: v1 features / v1 + setup / v1 + setup shuffled within month (placebo).
Reads datasets/model_pools_v2/setup.parquet (built by `mp_v2 build`, cut test passed). Does not train the v2 plan.
Run: python -m gold_ai.experiments.mp_setup_diag -> reports/mp_setup_diag.txt
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import PKG, REPORTS
from .mp_diag import ic, walk
from .mp_xmkt import P18, P24, ceiling

SRC = PKG / "datasets" / "model_pools"


def main() -> None:
    cand = pd.read_parquet(SRC / "cands.parquet")
    X = pd.read_parquet(SRC / "features.parquet")
    S = pd.read_parquet(PKG / "datasets" / "model_pools_v2" / "setup.parquet").astype(np.float32)
    S = S.replace([np.inf, -np.inf], np.nan)
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    t = pd.to_datetime(cand["tday"])
    month = t.dt.to_period("M")
    y, r = cand["label"].to_numpy(), cand["r"].to_numpy()

    rng = np.random.default_rng(7)
    SS = S.copy()
    for _, ix in pd.Series(np.arange(len(S))).groupby(month.to_numpy()).groups.items():
        ix = np.asarray(ix)
        SS.iloc[ix] = S.iloc[rng.permutation(ix)].to_numpy()
    sets = {"v1 features": X, "v1 + setup": pd.concat([X, S], axis=1),
            "v1 + setup SHUFFLED (placebo)": pd.concat([X, SS], axis=1)}

    rows = []
    for per in (P24, P18):
        for nm, XX in sets.items():
            mu, sd = ceiling(XX, y, r, t, per)
            rows.append({"test": "ceiling (CV by weeks, 3 shuffles)", "set": nm,
                         "period": f"{per[0][:4]}-{per[1][2:4]}", "IC": mu, "sd": sd})
            print(rows[-1], flush=True)
    for nm in ("v1 features", "v1 + setup"):
        p = walk(sets[nm], y, month, start="2017-07")
        for per in (P24, P18):
            a, pos, lift = ic(t, p, r, per)
            rows.append({"test": "walk-forward W12", "set": nm, "period": f"{per[0][:4]}-{per[1][2:4]}", "IC": a,
                         "IC>0 months": pos, "top20 lift": lift})
            print(rows[-1], flush=True)

    single = []
    for col in S.columns:
        v = S[col].to_numpy(dtype=float)
        single.append({"feature": col, "IC 2018-23": ic(t, v, r, P18)[0], "IC 2024-26": ic(t, v, r, P24)[0]})
    F = pd.DataFrame(single)
    F["same sign, both |IC|>0.01"] = (np.sign(F["IC 2018-23"]) == np.sign(F["IC 2024-26"])) & \
        (F[["IC 2018-23", "IC 2024-26"]].abs().min(axis=1) > 0.01)
    F = F.sort_values("IC 2024-26", key=np.abs, ascending=False)
    pd.set_option("display.width", 220)
    txt = pd.DataFrame(rows).round(4).to_string(index=False) + "\n\nsetup features alone (monthly Spearman IC vs trade R):\n" \
        + F.round(4).to_string(index=False)
    (REPORTS / "mp_setup_diag.txt").write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
