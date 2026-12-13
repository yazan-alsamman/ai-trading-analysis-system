"""V2B_EXIT_PLAN: same v2b entries, exits E0 (as chosen) / P1 / P2 (half at tp, half no target) / T2; chosen on DEV."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates
from .sub_step45 import sharpe
from .sub_test import ALL, TEST, V2B_DROP
from .unified_book_build import eq_risk

PLAN = "gold_ai/plans/V2B_EXIT_PLAN.md"
WINS = {"DEV": ("2021-07-01", "2025-06-30"), "TEST": TEST}


def card(bk, R, a, z):
    x = bk[a:z]; top = x.nlargest(10); mo = x.groupby(x.index.to_period("M")).sum(); eq = x.cumsum(); vol = x.std() * np.sqrt(252)
    return {"sharpe": sharpe(x), "sharpe_ex_top10": x.drop(top.index).mean() / x.std() * np.sqrt(252), "top10%": 100 * top.sum() / x.sum(),
            "win_days%": 100 * (x[x != 0] > 0).mean(), "win_months%": 100 * (mo > 0).mean(), "maxDD/vol": (eq - eq.cummax()).min() / vol,
            "R/trade": R[(R["t"] >= a) & (R["t"] <= z)]["r"].mean()}


def main() -> None:
    sha = verify(PLAN); log_run("V2B_EXIT", "started", plan=sha[:12])
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    eng = [e for e in pd.read_csv(SUB / "step5_choice.csv", index_col=0).iloc[:, 0]["engines"].split(",") if e not in V2B_DROP]
    Xm = pd.read_parquet(SUB / "agree_test_picks.parquet")
    S = pd.read_parquet(SUB / "sim.parquet").set_index(["engine", "pos", "side"])
    T = {}
    for e in eng:
        opt, col = CH.loc[e, "option"], CH.loc[e, "combo"]
        if opt == "no_model":
            d = C[C["engine"] == e].sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])[["pos", "side", "t"]]
        else:
            d = Xm[Xm["engine"] == e][["pos", "side", "t"]]
        d = d[(d["t"] >= "2021-01-01") & (d["t"] <= TEST[1])].reset_index(drop=True)
        s_ = S.loc[e].reindex(pd.MultiIndex.from_arrays([d["pos"], d["side"]])); st = col.split("_")[0]
        d["E0"] = s_[col].to_numpy(); d["P1"] = 0.5 * s_[f"{st}_tp1"].to_numpy() + 0.5 * s_[f"{st}_none"].to_numpy()
        d["P2"] = 0.5 * s_[f"{st}_tp2"].to_numpy() + 0.5 * s_[f"{st}_none"].to_numpy(); d["T2"] = s_[f"{st}_tp2"].to_numpy()
        T[e] = d
    print("missing sim rows:", int(sum(d["E0"].isna().sum() for d in T.values())))
    rows = []
    for v in ("E0", "P1", "P2", "T2"):
        D = pd.DataFrame({e: d.groupby("t")[v].sum().reindex(ALL, fill_value=0.0) for e, d in T.items()})
        bk = eq_risk(D, {c: pd.Timestamp("2021-01-01") for c in D})
        R = pd.concat([d[["t"]].assign(r=d[v]) for d in T.values()])
        for w, (a, z) in WINS.items():
            rows.append({"exit": v, "period": w, **card(bk, R, a, z)})
    O = pd.DataFrame(rows); pd.set_option("display.width", 240); print(O.round(3).to_string(index=False))
    dev = O[O["period"] == "DEV"].set_index("exit"); ok = dev[dev["top10%"] <= 60]
    if len(ok):
        best = ok[ok["sharpe"] >= ok["sharpe"].max() - 0.05].sort_values("top10%").index[0]
    else:
        best = dev["top10%"].idxmin()
    print("\nDEV top10<=60%:", list(ok.index), "| CHOSEN:", best)
    print("E0 reproduces TEST 2.02:", abs(O[(O.exit == "E0") & (O.period == "TEST")]["sharpe"].iloc[0] - 2.018) <= 0.02)
    O.to_csv(REPORTS / "sub2" / "v2b_exit.csv", index=False); log_run("V2B_EXIT", "finished", plan=sha[:12], chosen=best)


if __name__ == "__main__":
    main()
