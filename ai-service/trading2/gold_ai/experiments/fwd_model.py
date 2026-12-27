"""FORWARD runners, stage 1: the MODEL engine (no-target pools model) regenerated from any bars.

Chain (same code as the research, fed with regenerated candidates instead of the saved parquets):
  fwd_cands families -> mp_data.raw_candidates order -> fixed-exit label -> mp_features.build -> no-target sim
  -> monthly LightGBM (previous 12 months, seeds 1-3, threshold = 80% quantile of the training predictions)
  -> mp_eval.take (max 5 open). Only the months asked for are trained (models never see their own month).

Run (checks, no FORWARD): python -m gold_ai.experiments.fwd_model check
  1) full rebuild (research order): candidates, features, predictions 2026-05..11 == saved files; trades == REF MODEL
  2) pseudo-forward: history frozen through 2026-10-05, the last month built as new days, trades vs REF
  3) truncation: bars cut at 2026-10-20 give the same new-day trades before 2026-10-19
"""
from __future__ import annotations

import sys

import lightgbm as lgb
import numpy as np
import pandas as pd

from ..settings import REPORTS, costs
from .exit_lab import context, sim_dyn, stops_targets
from .cand_lab import entries_ok
from .cand_pool import DIP8, POOL16, X6
from .fwd_cands import build_all
from .fwd_data import load_bars
from .mp_data import CLIP, OUT, STOP, TARGET
from .mp_eval import take
from .mp_features import build as build_features, recent_perf
from .mp_train import PARAMS

SEEDS = (1, 2, 3)


def _pool(fr: dict, names, kind: str) -> pd.DataFrame:
    p = pd.concat([fr[f].assign(family=f) for f in names], ignore_index=True).sort_values("m", kind=kind)
    return p.drop_duplicates(["m", "side"]).reset_index(drop=True)


def raw_candidates(fr: dict, kind: str = "mergesort") -> pd.DataFrame:
    """mp_data.raw_candidates (v1) with regenerated family frames.
    The research code sorts with pandas' default quicksort, which is not stable: when two families fire on the same
    minute and side, which one is kept as `family` depends on the length of the whole table (3.3% of rows). So the
    history is never rebuilt (the saved table is kept as it is) and new rows use a stable sort: family = the first
    in the research order POOL16 > DIP8 > X6 > r50_retouch > composite_macd (kind="quicksort" = the research code)."""
    parts = [_pool(fr, POOL16, kind).assign(pool="POOL16"), _pool(fr, DIP8, kind).assign(pool="DIP8"),
             _pool(fr, X6, kind).assign(pool="X6")]
    r50 = fr["r50_retouch"][["m", "side"]].drop_duplicates()
    cmp_ = fr["composite_macd"][["m", "side"]].drop_duplicates()
    parts += [r50.assign(family="r50_retouch", pool="STRONG"), cmp_.assign(family="composite_macd", pool="STRONG")]
    c = pd.concat(parts, ignore_index=True)[["m", "side", "family", "pool"]]
    c["n_agree"] = c.groupby(["m", "side"])["family"].transform("size")
    return c.drop_duplicates(["m", "side"]).sort_values("m", kind=kind).reset_index(drop=True)


def cands(b: pd.DataFrame, fr: dict, hist_end: str | None = "2026-11-05") -> pd.DataFrame:
    """mp_data.build on the given bars (fixed exit: banded 1.25 ATR stop + partial at the dynamic target).
    hist_end: trading days up to it come from the saved table (unchanged); later days are built here.
    hist_end=None rebuilds everything with the research (quicksort) order."""
    c_ = costs(); comm = c_["commission_lot_rt"] / c_["contract_oz"]
    cand = raw_candidates(fr, "quicksort" if hist_end is None else "mergesort")
    cand = cand[entries_ok(b, cand["m"].to_numpy())].reset_index(drop=True)
    if hist_end is not None:
        td = pd.to_datetime(b["tday"].to_numpy()[cand["m"].to_numpy() + 1])
        cand = cand[td > pd.Timestamp(hist_end)].reset_index(drop=True)
    risks, tg = stops_targets(b, cand, context(b), comm)
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    spr = b["spread_px"].to_numpy(np.float64); t = b.index.as_unit("ns").asi8
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()
    js = (cand["m"].to_numpy() + 1).astype(np.int64)
    r, why, mfe, xi = sim_dyn(o, h, l, spr, t, flat, js, cand["side"].to_numpy().astype(np.int64),
                              risks[STOP].astype(np.float64), tg[STOP][TARGET].astype(np.float64), 1, comm)
    cand = cand.assign(j=js, xi=xi, tday=b["tday"].to_numpy()[js], risk=risks[STOP], tdist=tg[STOP][TARGET],
                       cost=spr[js] + comm, r=r, why=why, mfe=mfe)
    cand = cand.dropna(subset=["r"]).reset_index(drop=True)
    cand["label"] = cand["r"].clip(*CLIP)
    if hist_end is not None:
        h_ = pd.read_parquet(OUT / "cands.parquet")
        h_ = h_[pd.to_datetime(h_["tday"]) <= pd.Timestamp(hist_end)]
        if len(h_) and h_["j"].max() >= len(b):
            raise RuntimeError("saved history reaches past the bars given")
        cand = pd.concat([h_, cand[h_.columns]], ignore_index=True)
    return cand


def predict(b: pd.DataFrame, cand: pd.DataFrame, X: pd.DataFrame, months) -> tuple[pd.DataFrame, pd.DataFrame]:
    """mp_notarget: no-target labels, recent-performance features, monthly models for `months` only."""
    c_ = costs(); comm = c_["commission_lot_rt"] / c_["contract_oz"]
    o, h, l = (b[x].to_numpy(np.float64) for x in ("open", "high", "low"))
    r, why, mfe, xi = sim_dyn(o, h, l, b["spread_px"].to_numpy(np.float64), b.index.as_unit("ns").asi8,
                              b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy(), cand["j"].to_numpy().astype(np.int64),
                              cand["side"].to_numpy().astype(np.int64), cand["risk"].to_numpy().astype(np.float64),
                              np.full(len(cand), np.nan), 0, comm)
    nt = cand.copy(); nt["r"], nt["why"], nt["mfe"], nt["xi"] = r, why, mfe, xi
    nt["label"] = nt["r"].clip(*CLIP); nt["t"] = pd.to_datetime(nt["tday"])
    X = X.copy()
    for k in ("family", "pool"):
        X[k] = X[k].astype("category")
    X["fam_recent20"] = recent_perf(nt, "family", 20)
    X["pool_recent50"] = recent_perf(nt, "pool", 50)
    month = nt["t"].dt.to_period("M"); y = nt["label"].to_numpy()
    pred = np.full(len(nt), np.nan); thr = np.full(len(nt), np.nan)
    for M in months:
        M = pd.Period(M, "M")
        tr = ((month >= M - 12) & (month < M)).to_numpy(); te = (month == M).to_numpy()
        if tr.sum() < 2000 or not te.any():
            continue
        pt, pr = np.zeros(te.sum()), np.zeros(tr.sum())
        for sd in SEEDS:
            mdl = lgb.LGBMRegressor(random_state=sd, **PARAMS).fit(X[tr], y[tr])
            pt += mdl.predict(X[te]) / 3; pr += mdl.predict(X[tr]) / 3
        pred[te], thr[te] = pt, np.quantile(pr, 0.8)
    P = pd.DataFrame({"pred": pred, "thr": thr, "r": nt["r"], "xi": nt["xi"]})
    return nt, P


def trades(cand: pd.DataFrame, P: pd.DataFrame) -> pd.DataFrame:
    """As trend_filter.trades (the REF definition): open-position count uses the candidate table's exit (xi of
    the partial-target exit), R is the no-target R."""
    p, t = P["pred"].to_numpy(), P["thr"].to_numpy()
    nt = cand
    k = take(nt, np.nan_to_num(p, nan=-np.inf), np.where(np.isfinite(p), t, np.inf))
    return pd.DataFrame({"m": nt["m"].to_numpy()[k], "side": nt["side"].to_numpy()[k], "r": P["r"].to_numpy()[k],
                         "pos": nt["m"].to_numpy()[k] + 1, "t": pd.to_datetime(nt["tday"].to_numpy()[k])})


def run(b: pd.DataFrame, months, hist_end: str | None = "2026-11-05") -> dict:
    fr = build_all(b)
    cand = cands(b, fr, hist_end)
    X = build_features(b, cand)
    nt, P = predict(b, cand, X, months)
    return {"families": fr, "cands": cand, "X": X, "nt": nt, "P": P, "trades": trades(cand, P)}


def _cmp(a: pd.DataFrame, z: pd.DataFrame) -> str:
    mm = a.merge(z, on=["pos", "side"], how="outer", indicator=True, suffixes=("", "_2"))
    v = mm["_merge"].value_counts().to_dict()
    both = mm[mm["_merge"] == "both"]
    return (f"{len(a)} vs {len(z)} | both {v.get('both', 0)} only-1st {v.get('left_only', 0)} only-2nd "
            f"{v.get('right_only', 0)} | max |dr| {np.abs(both['r'] - both['r_2']).max():.1e} | "
            f"sumR {a['r'].sum():+.2f} vs {z['r'].sum():+.2f}")


def check() -> None:
    out = []
    say = lambda s: (print(s, flush=True), out.append(s))     # noqa: E731
    from .trend_filter import trades as ref_trades
    b = load_bars()
    ref = ref_trades(b)["MODEL"]
    # 1) full rebuild with the research order reproduces the saved tables and REF's MODEL trades exactly
    months = pd.period_range("2026-05", "2026-11", freq="M")
    R = run(b, months, hist_end=None)
    sc = pd.read_parquet(OUT / "cands.parquet"); sX = pd.read_parquet(OUT / "features.parquet")
    sP = pd.read_parquet(OUT / "preds_notarget.parquet")
    c = R["cands"]
    same_c = len(c) == len(sc) and all(c[k].astype(str).equals(sc[k].astype(str)) if c[k].dtype == object
                                       else np.allclose(c[k].to_numpy(float), sc[k].to_numpy(float), equal_nan=True)
                                       for k in sc.columns)
    say(f"[1] full rebuild: cands saved {len(sc)} new {len(c)} identical {same_c}")
    num = [k for k in sX.columns if k not in ("family", "pool")]
    say(f"[1] features max |diff| {np.nanmax(np.abs(R['X'][num].to_numpy(float) - sX[num].to_numpy(float))):.1e}")
    w = pd.to_datetime(c["tday"]).dt.to_period("M").isin(months).to_numpy()
    say(f"[1] predictions 2026-05..11: max |dpred| {np.nanmax(np.abs(R['P']['pred'].to_numpy()[w] - sP['pred'].to_numpy()[w])):.1e}")
    say("[1] MODEL trades 2026-05..11 ref vs rebuilt: " + _cmp(ref[ref["t"] >= "2026-05-01"], R["trades"][R["trades"]["t"] >= "2026-05-01"]))
    # 2) pseudo-forward: history frozen through 2026-10-05, 2026-10-06..11-05 built as new days (stable order)
    P = run(b, pd.period_range("2026-10", "2026-11", freq="M"), hist_end="2026-10-05")
    a = ref[ref["t"] >= "2026-10-06"]; z = P["trades"][P["trades"]["t"] >= "2026-10-06"]
    say("[2] pseudo-forward 2026-10-06..11-05, REF vs runner: " + _cmp(a, z))
    nn = P["cands"]; nn = nn[pd.to_datetime(nn["tday"]) >= "2026-10-06"]
    so = sc[pd.to_datetime(sc["tday"]) >= "2026-10-06"]
    mg = so.merge(nn, on=["m", "side"], suffixes=("", "_n"))
    say(f"[2] new-day candidates {len(nn)} (saved {len(so)}), family label differs (tie order) {int((mg['family'] != mg['family_n']).sum())}")
    # 3) truncation: the runner on bars cut at 2026-10-20 gives the same trades before 2026-10-19
    C = run(load_bars(cut="2026-10-20"), pd.period_range("2026-10", "2026-10", freq="M"), hist_end="2026-10-05")
    a = z[(z["t"] < "2026-10-19")]; q = C["trades"]; q = q[(q["t"] >= "2026-10-06") & (q["t"] < "2026-10-19")]
    say("[3] cut 2026-10-20, trades 2026-10-06..10-18, full vs cut: " + _cmp(a, q))
    (REPORTS / "fwd_model_check.txt").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        check()
