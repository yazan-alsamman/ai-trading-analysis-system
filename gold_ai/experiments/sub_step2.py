"""SUBENGINE_PLAN step 2: per engine, simulate its unique entries with 3 stops x 3 targets (TRIAD cost, source forced exit)
and choose the combo with the highest median daily Sharpe over the 5 DEV folds (no model). Ties within 0.05 -> more trades."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .unified_stage0 import DEST, DS, TRIAD_COST, run_sim
from .unified_stage2 import opportunity
from .sub_step1 import PLAN, REPORTS, SUB, V2

FOLDS = {"F1": ("2021-01-01", "2021-12-31"), "F2": ("2022-01-01", "2022-12-31"), "F3": ("2023-01-01", "2023-12-31"),
         "F4": ("2024-01-01", "2024-12-31"), "F5": ("2025-01-01", "2025-06-30")}
STOPS = ("src", "A075", "A125")
TGTS = (1.0, 2.0, None)


def combos():
    return [(s, t) for s in STOPS for t in TGTS]


def cname(s, t):
    return f"{s}_{'none' if t is None else f'tp{t:g}'}"


def fold_sharpes(d: pd.DataFrame, col: str) -> dict:
    out = {}
    for f, (a, z) in FOLDS.items():
        x = d[(d["t"] >= a) & (d["t"] <= z)].groupby("t")[col].sum().reindex(pd.bdate_range(a, z), fill_value=0.0)
        out[f] = x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan
    return out


def main() -> None:
    sha = verify(PLAN)
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet", columns=["pos", "side", "family", "sl_dist", "force", "t"])
    T["cid"] = opportunity(b, T)["cid"].to_numpy()
    eng = pd.read_csv(SUB / "engines.csv").set_index("family")["engine"]
    T["engine"] = T["family"].map(eng)
    C = T.sort_values(["pos", "side"], kind="stable").drop_duplicates(["engine", "pos", "side"]).reset_index(drop=True)
    spec = pd.read_parquet(DS / "raw_cands" / "triad_bar_specs.parquet")
    A = spec["A"].reindex(b.index).to_numpy()
    a_sig = A[np.clip(C["pos"].to_numpy() - 1, 0, len(A) - 1)]
    stop = {"src": C["sl_dist"].to_numpy(), "A075": 0.75 * a_sig, "A125": 1.25 * a_sig}
    for s, t in combos():
        S = C[["pos", "side", "force"]].assign(sl_dist=stop[s])
        r, *_ = run_sim(b, S, TRIAD_COST, np.full(len(C), np.nan if t is None else t))
        C[cname(s, t)] = r
        print("simulated", cname(s, t), "mean R", round(float(np.nanmean(r)), 4), flush=True)
    C.to_parquet(SUB / "sim.parquet")
    rows = []
    for e, g in C.groupby("engine"):
        g1 = g.drop_duplicates("cid")                               # one trade per opportunity inside the engine
        for s, t in combos():
            c = cname(s, t)
            fs = fold_sharpes(g1.dropna(subset=[c]), c)
            dv = g1[(g1["t"] >= "2021-01-01") & (g1["t"] <= "2025-06-30")]
            rows.append({"engine": e, "combo": c, "median_fold_sharpe": np.nanmedian(list(fs.values())), **fs,
                         "DEV_trades": int(dv[c].notna().sum()), "DEV_R_per_trade": dv[c].mean()})
    R = pd.DataFrame(rows)
    ch = []
    for e, g in R.groupby("engine"):
        best = g["median_fold_sharpe"].max()
        near = g[g["median_fold_sharpe"] >= best - 0.05].sort_values("DEV_trades", ascending=False)
        ch.append(near.iloc[0])
    CH = pd.DataFrame(ch).sort_values("median_fold_sharpe", ascending=False)
    R.to_csv(REPORTS / "sub_step2_all_combos.csv", index=False); CH.to_csv(SUB / "step2_choice.csv", index=False)
    CH.to_csv(REPORTS / "sub_step2_choice.csv", index=False)
    pd.set_option("display.width", 220)
    print(CH[["engine", "combo", "median_fold_sharpe", "F1", "F2", "F3", "F4", "F5", "DEV_trades", "DEV_R_per_trade"]].round(3).to_string(index=False))
    log_run("SUB_STEP2", "finished", plan=sha[:12], engines=int(len(CH)))


if __name__ == "__main__":
    main()
