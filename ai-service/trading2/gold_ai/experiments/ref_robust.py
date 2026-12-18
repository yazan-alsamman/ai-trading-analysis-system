"""REF_ROBUST_PLAN: reference (BOOK5 + TRIAD) under extra cost, delayed entry and a moment cap. No choice is made."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .agree_ref_variants import cap_weights
from .cand_lab import load
from .sub_agree_checks import ref_book, sh
from .sub_step1 import REPORTS
from .sub_test import stats
from .trend_filter import trades as ref_trades
from .unified_stage0 import DEST, DS

PLAN = "gold_ai/plans/REF_ROBUST_PLAN.md"
WINS = {"DEV 2021-07..2025-06": ("2021-07-01", "2025-06-30"), "2024-01..2026-11": ("2024-01-01", "2026-11-05"),
        "TEST 2025-07..2026-11": ("2025-07-01", "2026-11-05")}


def main() -> None:
    sha = verify(PLAN); log_run("REF_ROBUST", "started", plan=sha[:12])
    b = load(); Tall = ref_trades(b)
    U = pd.read_parquet(DEST / "trades.parquet", columns=["pos", "side", "sl_dist"]).groupby(["pos", "side"])["sl_dist"].median()
    A = pd.read_parquet(DS / "raw_cands" / "triad_bar_specs.parquet")["A"].reindex(b.index).to_numpy()
    op = b["open"].to_numpy(); spr = b["spread"].to_numpy() * 0.01; N = len(b)
    risk, ratios = {}, {}
    for n, d in Tall.items():
        key = pd.MultiIndex.from_arrays([d["pos"], d["side"]]); sl = U.reindex(key).to_numpy()
        a = A[np.clip(d["pos"].to_numpy() - 1, 0, N - 1)]; ok = np.isfinite(sl) & (sl > 0) & np.isfinite(a) & (a > 0)
        ratios[n] = (np.nanmedian(sl[ok] / a[ok]) if ok.sum() >= 30 else np.nan, 100 * ok.mean()); risk[n] = (sl, a, ok)
    gen = np.nanmedian([v[0] for v in ratios.values()])
    R = {}
    for n, d in Tall.items():
        sl, a, ok = risk[n]; q = ratios[n][0] if np.isfinite(ratios[n][0]) else gen
        R[n] = np.where(ok, sl, q * a)
        print(f"{n}: matched {ratios[n][1]:.0f}% | stop/ATR24 median {q:.2f} | median stop ${np.nanmedian(R[n]):.2f}", flush=True)
    cost = {n: (spr[np.clip(d["pos"].to_numpy(), 0, N - 1)] + 0.07) / R[n] for n, d in Tall.items()}
    allc = np.concatenate([c for c in cost.values()]); print(f"current cost estimate per trade: median {np.nanmedian(allc):.3f}R, mean {np.nanmean(allc):.3f}R")

    def delay(n, d, k):
        p = d["pos"].to_numpy(); return d["side"].to_numpy() * (op[np.clip(p + k, 0, N - 1)] - op[np.clip(p, 0, N - 1)]) / R[n]

    variants = {"REF as is": lambda n, d: d["r"].to_numpy(),
                "cost x2": lambda n, d: d["r"].to_numpy() - cost[n], "cost x3": lambda n, d: d["r"].to_numpy() - 2 * cost[n],
                "delay 1 bar": lambda n, d: d["r"].to_numpy() - delay(n, d, 1), "delay 2 bars": lambda n, d: d["r"].to_numpy() - delay(n, d, 2),
                "delay 5 bars": lambda n, d: d["r"].to_numpy() - delay(n, d, 5),
                "moment cap 1": lambda n, d: d["r"].to_numpy() * cap_weights(d, np.ones(len(d), bool), 1),
                "moment cap 2": lambda n, d: d["r"].to_numpy() * cap_weights(d, np.ones(len(d), bool), 2),
                "WORST: cost x2 + delay 2": lambda n, d: d["r"].to_numpy() - cost[n] - delay(n, d, 2)}
    rows = []
    for vn, f in variants.items():
        T = {n: d.assign(r=np.nan_to_num(f(n, d))) for n, d in Tall.items()}; bk = ref_book(T)
        rt = pd.concat([d[(d["t"] >= "2025-07-01") & (d["t"] <= "2026-11-05")] for d in T.values()])
        st = stats(bk)
        rows.append({"variant": vn, **{w: sh(bk[a:z]) for w, (a, z) in WINS.items()}, "TEST R/trade": rt["r"].mean(),
                     "TEST maxDD/vol": st["maxDD/vol"], "TEST win_months%": st["win_months%"], "TEST top10%": st["top10_days%"]})
        print(vn, {k: round(v, 3) for k, v in rows[-1].items() if k != "variant"}, flush=True)
    O = pd.DataFrame(rows); pd.set_option("display.width", 240); print(O.round(3).to_string(index=False))
    w = O.set_index("variant").loc[["cost x2", "delay 2 bars"]]
    print("WARNING FLAG:", bool(((w["TEST 2025-07..2026-11"] < 2) | (w["TEST R/trade"] < 0.10)).any()))
    O.to_csv(REPORTS / "ref_robust.csv", index=False); log_run("REF_ROBUST", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
