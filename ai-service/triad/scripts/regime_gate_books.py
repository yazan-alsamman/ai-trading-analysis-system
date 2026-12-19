"""REGIME GATE (docs/REGIME_GATE.md) step 1: rebuild the SWARM proxy books 2017-01 -> 2026-11 with the Phase H machinery
(TOP-7, frozen INTRA-F-6 spec, monthly walk-forward, 3 seeds) and SAVE them. Two stop variants ($15 literal, 0.9 H1 ATR).
Skip rule stop/ATR < 0.6 is applied afterwards in the gate script (on the $15 book). Arm F is not available before 2025."""
import pandas as pd

from tsr import config

P = config.DATA / "processed"
base_src = open("scripts/intra_f_b.py", encoding="utf-8").read().split("rows_out, mons = [], []")[0]
base_src = (base_src.replace("intra_f_a2_rows.parquet", "intra_f_h_rows.parquet").replace("intra_f_a2_fam.parquet", "intra_f_h_fam.parquet")
            .replace('SCORED = pd.period_range("2025-01", "2025-12", freq="M")', 'SCORED = pd.period_range("2016-06", "2026-11", freq="M")')
            .replace('TRADED = pd.period_range("2025-04", "2025-12", freq="M")', 'TRADED = pd.period_range("2017-01", "2026-11", freq="M")'))
ATR_PATCH = 'R["m"] = R.entry_time'
out = []
for var in ("$15", "0.9 ATR"):
    src = base_src
    if var == "0.9 ATR":
        src = src.replace(ATR_PATCH, 'R["r"] = R["r_atr"]; R["exit_idx"] = R["exit_idx_atr"]\n' + ATR_PATCH, 1)
    ns = {}
    exec(src, ns)
    FIVE = ns["FIVE"]
    allrows = []
    for f in FIVE:
        X, feats = ns["rows"]([f]); p = ns["score"](X, feats)
        allrows.append(X.assign(score=p, fam=f)); print(var, f, "scored", flush=True)
    ALL = pd.concat(allrows, ignore_index=True)
    U = ALL.sort_values("score", ascending=False).drop_duplicates(["i", "side"]).reset_index(drop=True)
    TOP = ns["one_side"](ns["select"](U.drop(columns="score"), U.score.to_numpy(), 7))
    keep = [c for c in ["i", "side", "entry_idx", "exit_idx", "entry_time", "d", "m", "r", "stop_atr", "fam", "score"] if c in TOP.columns]
    out.append(TOP[keep].assign(stop=var))
B = pd.concat(out, ignore_index=True); B["m"] = B.m.astype(str)
B.to_parquet(P / "regime_gate_swarm_books.parquet")
print(B.groupby(["stop", B.entry_time.dt.year]).r.agg(["size", "mean", "sum"]).round(3))
