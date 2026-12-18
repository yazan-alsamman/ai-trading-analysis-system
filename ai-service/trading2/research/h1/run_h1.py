"""Official H1 test (research/design/controls/PREREGISTRATION.md v1.0), trial #1.

Question: does the ML filter on the structured generator v1 (arm A) select better trades
than the same filter on matched random-time candidates (arm B, 10 replicates)?

Fixed choices (from research/DESIGN_PLAN.md, decided before this run):
- candidates: generator v1, 5-minute de-duplicated DEV table (research/design/generator/out/v1_dedup_dev.parquet),
  decision hours 03:00-05:00 and 08:00-22:00 server, shared eligibility mask (controls.eligible_mask)
- geometry: geometry.standard_geometry -> SL = 1.0 VU from the fill, TP = 0.75 x SL, 120 M1 bars,
  market entry at the next bar, close 15 min before category-A news; no cost floor (cost share is a feature)
- labels: geometry.label_events, recorded Raw spread + 2 pts + $7/lot, win = r > 0
- features: C = generator context features (side aligned), G = setup (category) + cost_share,
  E = ev_* descriptors. A uses C+G+E, A_CG and B use C+G.
- filter: filter.pipeline.walk_forward, LightGBM only, yearly test folds 2018..2023 (retrain "YS"),
  expanding window, purge t_exit < fold start - 1 day, uniqueness weights, isotonic calibration.
- comparison: fixed coverage 5.5 trades/day per fold (top p_win, tie-break by raw score).
HOLDOUT and VAL are never loaded (build_ctx stops at DEV end).

Usage:  python research/h1/run_h1.py            (all stages, cached per arm in research/h1/out/)
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
import importlib.util  # noqa: E402

for p in ("research/design/controls", "research/design/filter", "research/design/generator", "research"):
    sys.path.insert(0, os.path.join(ROOT, p))     # generator before geometry: its label.py is imported by study2

from engine.config import PERIODS, Costs  # noqa: E402
from generators import build_ctx  # noqa: E402
from study2 import context_features  # noqa: E402

_spec = importlib.util.spec_from_file_location("geom_label", os.path.join(ROOT, "research/design/geometry/label.py"))
G = importlib.util.module_from_spec(_spec)
sys.modules["geom_label"] = G
_spec.loader.exec_module(G)
import pipeline as P  # noqa: E402
import matched_random as MR  # noqa: E402
import evaluate as EV  # noqa: E402
import stats as S  # noqa: E402

OUT = "research/h1/out"
SEEDS_B = list(range(9101, 9111))
HOURS = lambda mod: ((mod >= 180) & (mod < 300)) | ((mod >= 480) & (mod < 1320))  # noqa: E731
CTX_DROP = []
log_f = None


def log(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    log_f.write(s + "\n")
    log_f.flush()


def label_module_check():
    # geometry/label.py and generator/label.py share a name; make sure we use the geometry one
    assert hasattr(G, "standard_geometry"), f"wrong label module: {G.__file__}"


def build_arm(ctx, mkt, costs, pos, side, setup, ev=None):
    """Geometry + labels + features for one arm. Returns (events, F_CG, F_E)."""
    df = ctx.m
    g = G.standard_geometry(df, pos, side)
    g["setup"] = setup
    lab = G.label_events(mkt, g, costs, anchor="fill")
    ok = lab["win"].notna().to_numpy() & np.isfinite(g["sl_dist"].to_numpy())
    lab = lab[ok].reset_index(drop=True)
    pos_k = lab["pos"].to_numpy(int)
    side_k = lab["side"].to_numpy(int)
    exit_pos = lab["fill_pos"].to_numpy(int) + lab["bars"].to_numpy(int) - 1
    exit_pos = np.minimum(exit_pos, len(df) - 1)
    e = pd.DataFrame({
        "event_id": np.arange(len(lab)), "t": df.index[pos_k], "pos": pos_k, "setup": lab["setup"].to_numpy(),
        "side": side_k, "win": lab["win"].to_numpy(), "r": lab["r"].to_numpy(),
        "entry_pos": lab["fill_pos"].to_numpy(int), "exit_pos": exit_pos, "t_exit": df.index[exit_pos],
        "exit_reason": lab["exit_reason"].to_numpy(), "cost_share": lab["cost_share"].to_numpy(),
        "sl_dist": lab["sl_dist"].to_numpy(), "mfe_r": lab["mfe_r"].to_numpy(),
    })
    e["r_gross"] = gross_r(lab)
    C = context_features(ctx, pos_k, side_k.astype(float)).reset_index(drop=True)
    C["vu_atr15"] = lab["sl_dist"].to_numpy() / df["atr15"].to_numpy()[pos_k]
    C["minute"] = df.index[pos_k].minute
    C["setup"] = pd.Categorical(lab["setup"].to_numpy(), categories=SETUPS)
    C["cost_share"] = lab["cost_share"].to_numpy()
    Fe = None
    if ev is not None:
        Fe = ev[ok].reset_index(drop=True)
    return e, C, Fe


def gross_r(lab):
    """Net R plus the round-trip cost in R (spread + safety + commission) for a rough zero-cost view."""
    return lab["r"].to_numpy() + lab["cost_share"].to_numpy() * 1.0


def ev_features(A):
    cols = [c for c in A.columns if c.startswith("ev_") and c != "ev_setups"]
    E = pd.DataFrame(index=A.index)
    for c in cols:
        if A[c].dtype == object or str(A[c].dtype) in ("str", "string"):
            E[c] = pd.Categorical(A[c].astype("string").fillna("na"))
        else:
            E[c] = A[c].astype(float)
    return E


def run_filter(name, e, F):
    path = f"{OUT}/oos_{name}.parquet"
    if os.path.exists(path):
        return pd.read_parquet(path)
    cfg = P.Config(retrain="YS", n_jobs=6, calib="isotonic")
    t0 = time.time()
    oos, folds = P.walk_forward(e, F, cfg, models=("lgb",), log=lambda s: log(f"  [{name}] {s}"))
    oos["day"] = pd.to_datetime(oos["t"]).dt.normalize()
    oos["p_win"] = oos["p_lgb"] + 1e-9 * oos["s_lgb"]     # tie-break isotonic plateaus by raw score
    oos["sel_trade"] = oos["sel_lgb"]
    g = e.set_index("event_id")
    oos["r_gross"] = g.loc[oos["event_id"], "r_gross"].to_numpy()
    oos.to_parquet(path)
    folds.to_csv(f"{OUT}/folds_{name}.csv", index=False)
    log(f"  [{name}] done in {time.time()-t0:.0f}s, {len(oos):,} OOS rows")
    return oos


SETUPS: list = []


def main():
    global log_f, SETUPS
    os.makedirs(OUT, exist_ok=True)
    log_f = open(f"{OUT}/log.txt", "a", encoding="utf-8")
    label_module_check()
    t0 = time.time()
    prereg = open("research/design/controls/PREREGISTRATION.md", "rb").read()
    h = hashlib.sha256(prereg).hexdigest()
    frozen = open("research/design/controls/out/prereg_hash.txt").read().split()[0]
    assert h == frozen, "PREREGISTRATION.md changed since it was frozen"
    log(f"=== H1 run {pd.Timestamp.now()}  prereg sha256 {h[:16]} (matches frozen)")

    costs = Costs()
    ctx = build_ctx()                                   # DEV only
    df = ctx.m
    assert df.index.max() <= PERIODS["DEV"][1]
    mkt = G.Market.from_frame(df, costs, news_close_min=15)
    n = len(df)
    vu_all = G.vu_at(df, np.arange(n))
    elig = MR.eligible_mask(df, atr_at=vu_all)
    log(f"bars {n:,}  eligible {elig.mean():.3f}  ({time.time()-t0:.0f}s)")

    # ---------------- arm A source table
    v1 = pd.read_parquet("research/design/generator/out/v1_dedup_dev.parquet")
    v1 = v1[v1["traded"]].copy()
    pos = v1["pos"].to_numpy(int)
    assert (df.index[pos] == pd.DatetimeIndex(v1["t"])).all(), "position mismatch with build_ctx bars"
    keep = elig[pos] & HOURS(df["mod"].to_numpy()[pos])
    v1 = v1[keep].sort_values("pos").reset_index(drop=True)
    v1["event_id"] = np.arange(len(v1))
    SETUPS = sorted(v1["setup"].unique())
    days = v1["t"].dt.normalize().nunique()
    log(f"arm A source: {len(v1):,} candidates, {days} days, {len(v1)/days:.1f}/day, {len(SETUPS)} setups")

    # ---------------- arm A (and A_CG / A0 share the same labelled events)
    pA = f"{OUT}/arm_A.parquet"
    if os.path.exists(pA):
        A = pd.read_parquet(pA)
    else:
        e, C, E = build_arm(ctx, mkt, costs, v1["pos"].to_numpy(int), v1["side"].to_numpy(int),
                            v1["setup"].to_numpy(), ev=ev_features(v1))
        A = pd.concat([e, C.add_prefix("c_"), E], axis=1)
        A.to_parquet(pA)
    log(f"arm A labelled: {len(A):,}  win {A['win'].mean():.3f}  mean r {A['r'].mean():+.4f}  "
        f"gross~ {A['r_gross'].mean():+.4f}  ({time.time()-t0:.0f}s)")

    # ---------------- arms B (matched random)
    src = pd.DataFrame({"event_id": v1["event_id"], "t": v1["t"], "pos": v1["pos"], "setup": v1["setup"],
                        "side": v1["side"].astype(int), "entry_kind": "market"})
    close = df["close"].to_numpy()
    vu_p = vu_all[src["pos"].to_numpy()]
    src["entry_price"] = close[src["pos"].to_numpy()]
    src["sl"] = src["entry_price"] - src["side"] * vu_p
    src["tp"] = src["entry_price"] + src["side"] * 0.75 * vu_p
    src["max_bars"] = 120
    src["atr_ref"] = vu_p
    Bs = {}
    for k, seed in enumerate(SEEDS_B):
        pB = f"{OUT}/arm_B{k}.parquet"
        if os.path.exists(pB):
            Bs[k] = pd.read_parquet(pB)
            continue
        rb = MR.matched_random(src, df, vu_all, seed=seed, rep=k, eligible=elig)
        lvl0 = (rb["match_level"] == 0).mean()
        bal = MR.balance_report(src.assign(hour=src["t"].dt.hour, dow=src["t"].dt.dayofweek),
                                rb.assign(hour=rb["t"].dt.hour, dow=rb["t"].dt.dayofweek), ["hour", "dow", "side"])
        e, C, _ = build_arm(ctx, mkt, costs, rb["pos"].to_numpy(int), rb["side"].to_numpy(int), rb["setup"].to_numpy())
        B = pd.concat([e, C.add_prefix("c_")], axis=1)
        B.to_parquet(pB)
        Bs[k] = B
        log(f"arm B{k} seed {seed}: match level0 {lvl0:.3f}  max|SMD| {bal['smd'].abs().max():.3f}  "
            f"labelled {len(B):,}  win {B['win'].mean():.3f}  mean r {B['r'].mean():+.4f}  ({time.time()-t0:.0f}s)")

    # ---------------- filter walk-forward
    cg_cols = [c for c in A.columns if c.startswith("c_")]
    e_cols = [c for c in A.columns if c.startswith("ev_")]
    base = ["event_id", "t", "setup", "side", "win", "r", "entry_pos", "exit_pos", "t_exit", "r_gross"]
    oA = run_filter("A", A[base], A[cg_cols + e_cols])
    oACG = run_filter("A_CG", A[base], A[cg_cols])
    oB = [run_filter(f"B{k}", Bs[k][base], Bs[k][cg_cols]) for k in range(len(SEEDS_B))]
    log(f"filters done ({time.time()-t0:.0f}s)")

    # ---------------- evaluation (pre-registered)
    oA0 = oA.copy()
    res = EV.evaluate({"A": [oA], "A0": [oA0], "B": oB}, n_boot=5000)
    sec = {}
    days_grid = pd.DatetimeIndex(np.sort(oA["day"].unique()))
    sA = oA[S.fixed_coverage(oA)]
    sACG = oACG[S.fixed_coverage(oACG)]
    sB = [b[S.fixed_coverage(b)] for b in oB]
    sec["S3_ACG_minus_B"] = S.boot_diff(S.day_table(sACG, days_grid), [S.day_table(b, days_grid) for b in sB], n_boot=5000)
    sec["S4_A_minus_ACG"] = S.boot_diff(S.day_table(sA, days_grid), [S.day_table(sACG, days_grid)], n_boot=5000)
    sec["S10_gross_A_minus_B"] = S.boot_diff(S.day_table(sA, days_grid, "r_gross"),
                                             [S.day_table(b, days_grid, "r_gross") for b in sB], n_boot=5000)
    for cov in (3.0, 8.0):
        sa = oA[S.fixed_coverage(oA, cov)]
        sb = [b[S.fixed_coverage(b, cov)] for b in oB]
        sec[f"S8_cov{cov:g}"] = S.boot_diff(S.day_table(sa, days_grid), [S.day_table(b, days_grid) for b in sb],
                                            n_boot=5000)
    from sklearn.metrics import roc_auc_score
    aucA = roc_auc_score(oA["win"], oA["s_lgb"])
    aucB = [roc_auc_score(b["win"], b["s_lgb"]) for b in oB]
    sec["S2_auc"] = {"A": aucA, "B_mean": float(np.mean(aucB)), "B_min": float(np.min(aucB)), "B_max": float(np.max(aucB))}

    # per-year table at fixed coverage
    rows = []
    for y in range(2018, 2024):
        ra = sA[sA["day"].dt.year == y]
        rb = pd.concat([b[b["day"].dt.year == y] for b in sB])
        rows.append({"year": y, "A_n": len(ra), "A_win": ra["win"].mean(), "A_r": ra["r"].mean(),
                     "B_win": rb["win"].mean(), "B_r": rb["r"].mean(), "delta_r": ra["r"].mean() - rb["r"].mean(),
                     "A0_r": oA[oA["day"].dt.year == y]["r"].mean()})
    yt = pd.DataFrame(rows)
    yt.to_csv(f"{OUT}/h1_by_year.csv", index=False)

    def clean(d):
        if isinstance(d, dict):
            return {k: clean(v) for k, v in d.items()}
        if isinstance(d, (np.floating, np.integer)):
            return d.item()
        return d
    report = clean({"primary": res, "secondary": sec, "n_A": len(oA), "n_B_mean": float(np.mean([len(b) for b in oB]))})
    json.dump(report, open(f"{OUT}/h1_result.json", "w"), indent=1, default=str)

    # trial registry (PREREGISTRATION section 5)
    reg = "research/design/controls/out/trials.csv"
    tA = S.day_table(sA, days_grid)
    tB = np.stack([S.day_table(b, days_grid) for b in sB]).mean(0)
    row = pd.DataFrame([{"trial": 1, "date": str(pd.Timestamp.now()), "generator": "v1_dedup5",
                         "geometry": "VU1.0_tp0.75_120", "features": "C+G+E vs B:C+G", "model": "lgb_YS",
                         "coverage": 5.5, "delta": res["H1"]["delta"], "verdict": res["H1"]["verdict"]}])
    row.to_csv(reg, mode="a", header=not os.path.exists(reg), index=False)
    np.save(f"{OUT}/trial1_daily_A.npy", tA)
    np.save(f"{OUT}/trial1_daily_B.npy", tB)

    log("\n=== H1 RESULT")
    log(json.dumps(clean(res["H1"]), indent=1, default=str))
    log("\n=== H3 (lift over all candidates)")
    log(json.dumps(clean(res["H3"]), indent=1, default=str))
    if "H2" in res:
        log("\n=== H2 (tradable threshold, DEV)")
        log(json.dumps(clean(res["H2"]), indent=1, default=str))
    log("\n=== secondary")
    log(json.dumps(clean(sec), indent=1, default=str))
    log("\n=== by year (fixed coverage 5.5/day)")
    log(yt.round(4).to_string(index=False))
    log(f"\ntotal {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
