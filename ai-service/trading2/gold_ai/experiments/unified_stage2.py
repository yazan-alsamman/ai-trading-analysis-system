"""UNIFIED_ENGINE_PLAN stage 2 (+ AMEND1): features for every trade in datasets/unified/trades.parquet, all known at the
close of the signal bar m = pos - 1. Year-dependent columns (targets, chosen exit) are joined in stage 3.
Run as a module: builds datasets/unified/features.parquet and runs the leakage (truncation) test."""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from ..settings import REPORTS
from .cand_lab import load
from .cand_redundancy import _cluster
from .mp_features import market_context, market_features, recent_perf
from .unified_stage0 import DEST, PLAN
from .unified_universe import agreement

AMEND = PLAN.parent / "UNIFIED_ENGINE_PLAN_AMEND1.md"
CLASS_CODE = {"levels_breaks": 0, "trend_pullbacks": 1, "momentum_extremes": 2, "cross_time": 3, "r50_composite": 4}


def opportunity(b, T: pd.DataFrame) -> pd.DataFrame:
    """D3 opportunities built in time order (same side, 30 min, +-0.5 ATR of the first trade). Causal features: trades and
    distinct families in the opportunity at bars <= this one, and whether this trade's bar is the opportunity's first."""
    ns = b.index.as_unit("ns").asi8[T["pos"].to_numpy()]
    px = b["open"].to_numpy()[T["pos"].to_numpy()]; atr = b["atr"].to_numpy()[T["pos"].to_numpy() - 1]
    g = T["side"].to_numpy() * 10_000
    o = np.lexsort((ns, g)); cid = np.empty(len(T), np.int64)
    cid[o] = _cluster(ns[o], px[o], atr[o], g[o], np.int64(30 * 60 * 10**9), 0.5)
    D = pd.DataFrame({"cid": cid, "pos": T["pos"].to_numpy(), "fam": T["family"].to_numpy()})
    per_bar = D.groupby(["cid", "pos"]).size().rename("n").reset_index().sort_values(["cid", "pos"])
    per_bar["opp_n"] = per_bar.groupby("cid")["n"].cumsum()
    first_fam = D.drop_duplicates(["cid", "fam"]).groupby(["cid", "pos"]).size().rename("nf").reset_index()
    per_bar = per_bar.merge(first_fam, on=["cid", "pos"], how="left").fillna({"nf": 0})
    per_bar["opp_fams"] = per_bar.groupby("cid")["nf"].cumsum()
    first_pos = D.groupby("cid")["pos"].min()
    out = D[["cid", "pos"]].merge(per_bar[["cid", "pos", "opp_n", "opp_fams"]], on=["cid", "pos"], how="left")
    out["opp_first"] = (out["pos"].to_numpy() == first_pos.reindex(out["cid"]).to_numpy()).astype(np.int8)
    return out[["cid", "opp_n", "opp_fams", "opp_first"]]


def build(b, T: pd.DataFrame) -> pd.DataFrame:
    m = T["pos"].to_numpy() - 1; s = T["side"].to_numpy()
    key = pd.DataFrame({"m": m, "side": s}); u = key.drop_duplicates().reset_index(drop=True)
    MF = market_features(market_context(b), u["m"].to_numpy(), u["side"].to_numpy())
    X = key.merge(pd.concat([u, MF], axis=1), on=["m", "side"], how="left").drop(columns=["m"])
    atr = b["atr"].to_numpy()[m]; raw = b["spread"].to_numpy()[T["pos"].to_numpy()] * 0.01
    X["stop_atr"] = T["sl_dist"].to_numpy() / atr
    X["cost_risk"] = (np.maximum(raw + 0.05, 0.08) + 0.07 + 0.04) / T["sl_dist"].to_numpy()
    X["mins_to_force"] = (T["force"].to_numpy() - T["pos"].to_numpy()).astype(float)
    X["class_code"] = T["class"].map(CLASS_CODE).to_numpy()
    X["nlab"] = T["nlab"].to_numpy()
    fams = sorted({f for fs in T["fams"] for f in fs})
    for f in fams:
        X["f_" + f.replace(":", "_").replace("$", "D").replace("-", "_")] = np.fromiter((f in fs for fs in T["fams"]), bool, len(T)).astype(np.int8)
    A = agreement(b, T[["pos", "side", "fams", "nlab"]].assign(fams=T["fams"].map(tuple)))
    X["same30"], X["opp30"], X["net30"] = A["same30"].to_numpy(), A["opp30"].to_numpy(), A["net30"].to_numpy()
    X = pd.concat([X, opportunity(b, T).drop(columns="cid")], axis=1)
    rp = pd.DataFrame({"m": m, "xi": T["x_e0"].to_numpy(), "r": T["r_e0"].to_numpy(), "family": T["family"].to_numpy()})
    X["fam_recent20"] = recent_perf(rp, "family", 20)
    X["fam_recent100"] = recent_perf(rp, "family", 100)
    return X


def leakage_test(b, T: pd.DataFrame, cut: str = "2022-06-15 14:00") -> dict:
    """Truncate at `cut`: bars and trades after it are removed, outcomes of trades not closed by it are hidden.
    Every feature of the trades before the cut must be identical."""
    ci = b.index.searchsorted(pd.Timestamp(cut, tz="UTC"))
    win = T[(T["pos"] >= ci - 40000) & (T["pos"] < ci + 20000)].reset_index(drop=True)
    full = build(b, win)
    bt = b.iloc[:ci]
    wt = win[win["pos"] < ci].copy()
    wt.loc[wt["x_e0"] >= ci - 1, "r_e0"] = np.nan          # not closed at decision time of the last bar
    wt.loc[wt["x_e0"] >= ci - 1, "x_e0"] = 10**12
    part = build(bt, wt)
    a = full.iloc[: len(wt)].reset_index(drop=True); p = part.reset_index(drop=True)
    bad = {}
    for col in p.columns:
        x, y = a[col].to_numpy(float), p[col].to_numpy(float)
        diff = ~((x == y) | (np.isnan(x) & np.isnan(y)) | np.isclose(x, y, rtol=1e-9, atol=1e-12, equal_nan=True))
        if diff.any():
            bad[col] = int(diff.sum())
    return {"rows_checked": len(wt), "columns": len(p.columns), "mismatch": bad}


def main() -> None:
    sha = verify(PLAN); sha2 = verify(AMEND)
    log_run("UNIFIED_STAGE2", "started", plan=sha[:12], amend=sha2[:12])
    b = load(); T = pd.read_parquet(DEST / "trades.parquet")
    if "--leak" in sys.argv:
        r = leakage_test(b, T); print(r); (REPORTS / "unified_stage2_leakage.txt").write_text(str(r), encoding="utf-8"); return
    X = build(b, T)
    X.astype({c: "float32" for c in X.columns if X[c].dtype == "float64"}).to_parquet(DEST / "features.parquet")
    d = X.describe().T[["count", "mean", "min", "max"]]
    d.to_csv(REPORTS / "unified_stage2_feature_summary.csv")
    print(X.shape); print(d.round(3).head(40).to_string())
    log_run("UNIFIED_STAGE2", "finished", plan=sha[:12], cols=int(X.shape[1]))


if __name__ == "__main__":
    main()
