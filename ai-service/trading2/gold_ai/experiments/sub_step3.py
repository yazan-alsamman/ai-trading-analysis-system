"""SUBENGINE_PLAN step 3 (+ AMEND1): per-engine model and threshold, chosen on the 5 DEV folds.
`train`  -> quarterly out-of-sample scores 2020-01 .. 2025-06 per (engine, combo)  -> sub/step3_scores.parquet
`choose` -> monthly top-q selection, fold Sharpes, joint choice                     -> sub/step3_choice.csv"""
from __future__ import annotations

import sys
import time

import numpy as np
import pandas as pd
import xgboost as xgb

from ..registry import log_run, verify
from .cand_lab import load
from .mp_train import SEEDS
from .sub_step1 import PLAN, REPORTS, SUB, V2
from .sub_step2 import FOLDS, fold_sharpes
from .unified_stage0 import DEST
from .unified_stage2 import opportunity
from .unified_stage3 import XGB

AMEND1 = PLAN.parent / "SUBENGINE_PLAN_AMEND1.md"
QS = (0.40, 0.20, 0.10)
QS_BIG_V2 = (0.10, 0.05, 0.02)
BIG_PER_DAY = 3.0


def candidates(b):
    """The step-2 candidate table, rebuilt with the row id into trades/features (checked against sim.parquet)."""
    T = pd.read_parquet(DEST / "trades.parquet", columns=["pos", "side", "family", "force", "t"])
    T["tid"] = np.arange(len(T))
    T["cid"] = opportunity(b, T)["cid"].to_numpy()
    T["engine"] = T["family"].map(pd.read_csv(SUB / "engines.csv").set_index("family")["engine"])
    C = T.sort_values(["pos", "side"], kind="stable").drop_duplicates(["engine", "pos", "side"]).reset_index(drop=True)
    S = pd.read_parquet(SUB / "sim.parquet")
    assert len(S) == len(C) and (S[["pos", "side"]].to_numpy() == C[["pos", "side"]].to_numpy()).all() \
        and (S["engine"].fillna("").to_numpy() == C["engine"].fillna("").to_numpy()).all()   # NaN = family not used (v2)
    for c in S.columns:
        if c.startswith(("src_", "A075_", "A125_")):
            C[c] = S[c].to_numpy()
    return C


def options():
    """Per engine: list of combos to model (AMEND1: top 3 for engines with > 3 DEV entries/day)."""
    ch = pd.read_csv(SUB / "step2_choice.csv").set_index("engine")["combo"]
    allc = pd.read_csv(REPORTS / "sub_step2_all_combos.csv")
    per_day = pd.read_csv(REPORTS / "sub_step1_summary.csv").set_index("engine")["per_day"]
    out = {}
    for e, c0 in ch.items():
        if per_day[e] > BIG_PER_DAY:
            g = allc[(allc["engine"] == e) & (allc["combo"] != c0)].sort_values(["median_fold_sharpe", "DEV_trades"], ascending=False)
            out[e] = [c0] + list(g["combo"].head(2))
        else:
            out[e] = [c0]
    return out


def fit_predict(Xtr, y, w, Xte):
    s = np.zeros(len(Xte)); mw = float(np.mean(w))
    Xtr = np.asarray(Xtr, dtype=np.float32); Xte = np.asarray(Xte, dtype=np.float32)
    for sd in SEEDS:
        r = xgb.XGBRegressor(random_state=sd, objective="reg:squarederror", min_child_weight=200 * mw, **XGB)
        s += r.fit(Xtr, np.clip(y, -1.5, 5), sample_weight=w).predict(Xte)
    return s / len(SEEDS)


PARTS = SUB / "step3_parts"


def part_path(e: str):
    return PARTS / (e.replace(":", "__").replace("$", "D") + ".parquet")


def shard(opts: dict, k: int, n: int) -> list:
    """Balanced split of engines over n processes (load = combos x DEV entries/day); same results as one process."""
    per_day = pd.read_csv(REPORTS / "sub_step1_summary.csv").set_index("engine")["per_day"]
    load_ = {e: len(c) * (1.0 + per_day[e]) for e, c in opts.items()}
    bins = [[] for _ in range(n)]; tot = [0.0] * n
    for e in sorted(load_, key=load_.get, reverse=True):
        j = tot.index(min(tot)); bins[j].append(e); tot[j] += load_[e]
    return sorted(bins[k])


def merge() -> None:
    opts = options()
    P = pd.concat([pd.read_parquet(part_path(e)) for e in sorted(opts)], ignore_index=True)
    P.to_parquet(SUB / "step3_scores.parquet"); print("merged", len(P), "rows from", len(opts), "engines")


def train() -> None:
    sha = verify(PLAN); sa = sha if V2 else verify(AMEND1)
    k, n = (int(x) for x in sys.argv[2].split("/")) if len(sys.argv) > 2 else (0, 1)
    log_run("SUB_STEP3_TRAIN", "started", plan=sha[:12], amend1=sa[:12], shard=f"{k}/{n}")
    b = load(); C = candidates(b); opts = options(); PARTS.mkdir(parents=True, exist_ok=True)
    mine = shard(opts, k, n)
    F = pd.read_parquet(DEST / "features.parquet")
    t = pd.to_datetime(C["t"]); force_t = b.index[np.minimum(C["force"].to_numpy(), len(b) - 1)]
    cuts = pd.date_range("2020-01-01", "2025-04-01", freq="QS"); step = pd.DateOffset(months=3)
    for e in mine:
        if part_path(e).exists():
            print(e, "already done", flush=True); continue
        out = []
        m = (C["engine"] == e).to_numpy()
        Ce = C[m]; te_t = t[m]; fe = force_t[m]
        X = F.iloc[Ce["tid"].to_numpy()].reset_index(drop=True)
        w = 1.0 / Ce["cid"].map(Ce["cid"].value_counts()).to_numpy()
        for combo in opts[e]:
            y = Ce[combo].to_numpy(); t0 = time.time(); nc = 0
            for Cu in cuts:
                tr = ((te_t < Cu).to_numpy() & (fe < Cu.tz_localize("UTC")) & np.isfinite(y))
                te = ((te_t >= Cu) & (te_t < Cu + step)).to_numpy()
                if te.sum() == 0 or tr.sum() < 500:
                    continue
                s = fit_predict(X[tr], y[tr], w[tr], X[te]); nc += 1
                out.append(pd.DataFrame({"row": np.flatnonzero(m)[te], "engine": e, "combo": combo, "cut": Cu, "score": s}))
            print(e, combo, "cuts", nc, f"{time.time() - t0:.0f}s", flush=True)
        pd.concat(out, ignore_index=True).to_parquet(part_path(e))
    log_run("SUB_STEP3_TRAIN", "finished", plan=sha[:12], amend1=sa[:12], shard=f"{k}/{n}")


def select(C: pd.DataFrame, P: pd.DataFrame, combo: str, q: float) -> pd.DataFrame:
    """Monthly threshold = (1-q) quantile of the previous 12 months of scores (>= 50), one trade per opportunity."""
    d = C.loc[P["row"].to_numpy(), ["t", "cid", combo]].assign(score=P["score"].to_numpy())
    d["t"] = pd.to_datetime(d["t"]); d["M"] = d["t"].dt.to_period("M")
    sel = []
    for M in pd.period_range("2021-01", "2025-06", freq="M"):
        h = d[(d["M"] >= M - 12) & (d["M"] < M)]["score"]
        if len(h) < 50:
            continue
        cur = d[d["M"] == M]
        cur = cur[cur["score"] >= h.quantile(1 - q)]
        sel.append(cur.sort_values("score", ascending=False).drop_duplicates("cid"))
    return pd.concat(sel) if sel else d.iloc[:0]


def choose() -> None:
    sha = verify(PLAN); sa = sha if V2 else verify(AMEND1)
    b = load(); C = candidates(b); opts = options()
    P = pd.read_parquet(SUB / "step3_scores.parquet")
    rows = []
    for e, combos in sorted(opts.items()):
        Ce = C[C["engine"] == e].copy(); Ce["t"] = pd.to_datetime(Ce["t"])
        raw = Ce.sort_values("pos", kind="stable").drop_duplicates("cid")
        c0 = combos[0]
        cand = [("no_model", c0, None, raw.dropna(subset=[c0]))]
        for q in (QS_BIG_V2 if (V2 and len(combos) > 1) else QS):
            for c in combos:
                Pe = P[(P["engine"] == e) & (P["combo"] == c)]
                cand.append((f"q{q:g}", c, q, select(C, Pe, c, q).dropna(subset=[c])))
        for rank, (name, c, q, d) in enumerate(cand):
            fs = fold_sharpes(d.assign(t=d["t"]), c)
            dv = d[(d["t"] >= "2021-01-01") & (d["t"] <= "2025-06-30")]
            rows.append({"engine": e, "option": name, "combo": c, "rank": rank, "median_fold_sharpe": np.nanmedian(list(fs.values())),
                         **fs, "DEV_trades": int(len(dv)), "per_day": round(len(dv) / len(pd.bdate_range("2021-01-01", "2025-06-30")), 2),
                         "DEV_R_per_trade": dv[c].mean() if len(dv) else np.nan})
    R = pd.DataFrame(rows)
    ch = []
    for e, g in R.groupby("engine"):
        best = g["median_fold_sharpe"].max()
        ch.append(g[g["median_fold_sharpe"] >= best - 0.05].sort_values("rank").iloc[0])
    CH = pd.DataFrame(ch).sort_values("median_fold_sharpe", ascending=False)
    R.to_csv(REPORTS / "sub_step3_all_options.csv", index=False); CH.to_csv(SUB / "step3_choice.csv", index=False)
    CH.to_csv(REPORTS / "sub_step3_choice.csv", index=False)
    pd.set_option("display.width", 240)
    print(CH[["engine", "option", "combo", "median_fold_sharpe"] + list(FOLDS) + ["DEV_trades", "per_day", "DEV_R_per_trade"]].round(3).to_string(index=False))
    log_run("SUB_STEP3_CHOOSE", "finished", plan=sha[:12], amend1=sa[:12])


if __name__ == "__main__":
    {"train": train, "choose": choose, "merge": merge}[sys.argv[1]]()
