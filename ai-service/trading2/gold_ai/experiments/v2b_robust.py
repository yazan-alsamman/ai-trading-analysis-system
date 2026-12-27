"""V2B_ROBUST_PLAN: the v2b book (26 engines) under extra cost and delayed entry, same definitions as ref_robust."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates
from .sub_step45 import sharpe
from .sub_test import ALL, TEST, V2B_DROP, stats
from .unified_book_build import eq_risk
from .unified_stage0 import DEST, DS

PLAN = "gold_ai/plans/V2B_ROBUST_PLAN.md"
WINS = {"DEV 2021-07..2025-06": ("2021-07-01", "2025-06-30"), "TEST 2025-07..2026-11": TEST}


def main() -> None:
    sha = verify(PLAN); log_run("V2B_ROBUST", "started", plan=sha[:12])
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    eng = [e for e in pd.read_csv(SUB / "step5_choice.csv", index_col=0).iloc[:, 0]["engines"].split(",") if e not in V2B_DROP]
    Xm = pd.read_parquet(SUB / "agree_test_picks.parquet")
    U = pd.read_parquet(DEST / "trades.parquet", columns=["pos", "side", "sl_dist"]).groupby(["pos", "side"])["sl_dist"].median()
    A = pd.read_parquet(DS / "raw_cands" / "triad_bar_specs.parquet")["A"].reindex(b.index).to_numpy()
    op = b["open"].to_numpy(); spr = b["spread"].to_numpy() * 0.01; N = len(b)
    T = {}
    for e in eng:
        opt, col = CH.loc[e, "option"], CH.loc[e, "combo"]
        if opt == "no_model":
            d = C[C["engine"] == e].sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])
            d = pd.DataFrame({"pos": d["pos"].to_numpy(), "side": d["side"].to_numpy(), "t": d["t"].to_numpy(), "r": d[col].to_numpy()})
        else:
            d = Xm[Xm["engine"] == e][["pos", "side", "t", "r"]].reset_index(drop=True)
        d = d[(d["t"] >= "2021-01-01") & (d["t"] <= TEST[1])].reset_index(drop=True)
        p = d["pos"].to_numpy(); a = A[np.clip(p - 1, 0, N - 1)]; st = col.split("_")[0]
        stop = {"A075": 0.75 * a, "A125": 1.25 * a}.get(st)
        if stop is None:
            stop = U.reindex(pd.MultiIndex.from_arrays([d["pos"], d["side"]])).to_numpy()
            stop = np.where(np.isfinite(stop), stop, np.nanmedian(stop / a) * a)
        d["stop"] = stop; d["cost"] = (spr[np.clip(p, 0, N - 1)] + 0.07) / stop
        for k in (1, 2, 5):
            d[f"dl{k}"] = d["side"].to_numpy() * (op[np.clip(p + k, 0, N - 1)] - op[np.clip(p, 0, N - 1)]) / stop
        T[e] = d
    allT = pd.concat(T.values())
    for w, (a_, z_) in WINS.items():
        x = allT[(allT["t"] >= a_) & (allT["t"] <= z_)]
        print(f"{w}: trades {len(x)} | median stop ${x['stop'].median():.2f} | cost median {x['cost'].median():.3f}R mean {x['cost'].mean():.3f}R")
    variants = {"v2b as is": lambda d: d["r"], "cost x2": lambda d: d["r"] - d["cost"], "cost x3": lambda d: d["r"] - 2 * d["cost"],
                "delay 1 bar": lambda d: d["r"] - d["dl1"], "delay 2 bars": lambda d: d["r"] - d["dl2"], "delay 5 bars": lambda d: d["r"] - d["dl5"],
                "WORST: cost x2 + delay 2": lambda d: d["r"] - d["cost"] - d["dl2"]}
    rows = []
    for vn, f in variants.items():
        D = pd.DataFrame({e: d.assign(r=np.nan_to_num(f(d))).groupby("t")["r"].sum().reindex(ALL, fill_value=0.0) for e, d in T.items()})
        bk = eq_risk(D, {c: pd.Timestamp("2021-01-01") for c in D}); s = stats(bk)
        rt = pd.concat([np.nan_to_num(f(d))[(d["t"] >= TEST[0]).to_numpy()] for d in T.values()] if False else
                       [pd.Series(np.nan_to_num(f(d)))[(d["t"] >= TEST[0]).to_numpy()] for d in T.values()])
        rows.append({"variant": vn, **{w: sharpe(bk[a_:z_]) for w, (a_, z_) in WINS.items()}, "TEST R/trade": rt.mean(),
                     "TEST maxDD/vol": s["maxDD/vol"], "TEST win_months%": s["win_months%"], "TEST top10%": s["top10_days%"]})
    O = pd.DataFrame(rows); pd.set_option("display.width", 240); print(O.round(3).to_string(index=False))
    ok = abs(O.loc[0, "TEST 2025-07..2026-11"] - 2.018) <= 0.02; print("reproduces TEST 2.02:", ok)
    O.to_csv(REPORTS / "v2b_robust.csv", index=False); log_run("V2B_ROBUST", "finished", plan=sha[:12], reproduces=bool(ok))


if __name__ == "__main__":
    main()
