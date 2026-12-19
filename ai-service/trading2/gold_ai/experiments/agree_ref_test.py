"""AGREE_REF_PLAN on TEST (2025-07-01 .. 2026-11-05): rebuild the picks of the 18 v2b model engines exactly as sub_test
(DEV quarterly scores + monthly retrains in TEST), save them, then the REF book with only agreed trades (same side,
within 15 bars) vs full REF, R agreed vs not, and a luck check (same agreed count per REF engine per day, random)."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .sub_agree_checks import ref_book, split
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates, fit_predict
from .sub_test import TEST, V2B_DROP, select, stats
from .sub_step45 import sharpe
from .trend_filter import trades as ref_trades
from .unified_stage0 import DEST

PLAN = "gold_ai/plans/AGREE_REF_PLAN.md"
W = 15; START = "2021-01-01"


def picks() -> pd.DataFrame:
    out = SUB / "agree_test_picks.parquet"
    if out.exists():
        return pd.read_parquet(out)
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    F = pd.read_parquet(DEST / "features.parquet"); force_t = b.index[np.minimum(C["force"].to_numpy(), len(b) - 1)]
    P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    eng = pd.read_csv(SUB / "step5_choice.csv", index_col=0).iloc[:, 0]["engines"].split(",")
    eng = [e for e in eng if e not in V2B_DROP and CH.loc[e, "option"] != "no_model"]
    print("agreement engines:", len(eng), flush=True)
    cuts = pd.date_range("2025-07-01", "2026-11-01", freq="MS"); months_all = pd.period_range("2021-01", "2026-11", freq="M")
    res = []
    for e in eng:
        t0 = time.time(); opt, col = CH.loc[e, "option"], CH.loc[e, "combo"]
        m = (C["engine"] == e).to_numpy(); Ce = C[m].copy()
        X = F.iloc[Ce["tid"].to_numpy()].reset_index(drop=True)
        w = 1.0 / Ce["cid"].map(Ce["cid"].value_counts()).to_numpy(); y = Ce[col].to_numpy(); tt = Ce["t"]; ft = force_t[m]
        sc = pd.Series(np.nan, index=Ce.index); old = P[(P["engine"] == e) & (P["combo"] == col)]
        sc.loc[old["row"].to_numpy()] = old["score"].to_numpy()
        for Cu in cuts:
            tr = (tt < Cu).to_numpy() & (ft < Cu.tz_localize("UTC")) & np.isfinite(y)
            te = ((tt >= Cu) & (tt < Cu + pd.DateOffset(months=1))).to_numpy()
            if te.sum() == 0 or tr.sum() < 500:
                continue
            sc.iloc[np.flatnonzero(te)] = fit_predict(X[tr], y[tr], w[tr], X[te])
        Ce["score"] = sc.to_numpy()
        d = select(Ce.dropna(subset=["score"]), col, float(opt[1:]), months_all).dropna(subset=[col])
        d = d[(d["t"] >= START) & (d["t"] <= TEST[1])]
        res.append(pd.DataFrame({"engine": e, "pos": d["pos"].to_numpy(), "side": d["side"].to_numpy(), "t": d["t"].to_numpy(),
                                 "r": d[col].to_numpy()}))
        print(e, len(d), f"{time.time() - t0:.0f}s", flush=True)
    X = pd.concat(res, ignore_index=True); X.to_parquet(out); return X


def main() -> None:
    sha = verify(PLAN); log_run("AGREE_REF_TEST", "started", plan=sha[:12])
    X = picks(); b = load(); Tall = ref_trades(b)
    inn = lambda d: ((d["t"] >= START) & (d["t"] <= TEST[1])).to_numpy()
    T, ag_all = {}, []
    for n, d in Tall.items():
        d = d.copy(); a = split(d, X, W) & inn(d); d["agreed"] = a
        T[n] = d; ag_all.append(d.assign(src=n))
    A = pd.concat(ag_all); At = A[(A["t"] >= TEST[0]) & (A["t"] <= TEST[1])]
    print("== REF trades on TEST: agreed vs not")
    tab = At.groupby("src").apply(lambda g: pd.Series({"trades": len(g), "agreed_%": 100 * g["agreed"].mean(),
                                                     "R_agreed": g.loc[g["agreed"], "r"].mean(), "R_not": g.loc[~g["agreed"], "r"].mean()}))
    tab.loc["ALL"] = [len(At), 100 * At["agreed"].mean(), At.loc[At["agreed"], "r"].mean(), At.loc[~At["agreed"], "r"].mean()]
    pd.set_option("display.width", 220); print(tab.round(3).to_string())
    for h, (a_, z_) in {"2025-07..12": ("2025-07-01", "2025-12-31"), "2026-01..11": ("2026-01-01", TEST[1])}.items():
        g = At[(At["t"] >= a_) & (At["t"] <= z_)]
        print(h, "R agreed", round(g.loc[g["agreed"], "r"].mean(), 3), "| R not", round(g.loc[~g["agreed"], "r"].mean(), 3))
    full = ref_book(Tall)
    Tf = {n: d.assign(r=np.where(inn(d) & ~d["agreed"].to_numpy(), 0.0, d["r"])) for n, d in T.items()}
    agr = ref_book(Tf)
    luck = []
    for sd in range(20):
        rng = np.random.default_rng(sd); Tr = {}
        for n, d in T.items():
            d = d.copy(); keep = np.zeros(len(d), bool); ii = np.flatnonzero(inn(d))
            for _, g in d.iloc[ii].groupby("t"):
                k = int(g["agreed"].sum())
                if k:
                    keep[d.index.get_indexer(rng.choice(g.index.to_numpy(), size=k, replace=False))] = True
            d["r"] = np.where(inn(d) & ~keep, 0.0, d["r"]); Tr[n] = d
        luck.append(stats(ref_book(Tr))["TEST_sharpe"])
    nT = lambda TT: sum(int(((d["t"] >= TEST[0]) & (d["t"] <= TEST[1]) & (d["r"] != 0)).sum()) for d in TT.values())
    days = len(pd.bdate_range(*TEST))
    B = pd.DataFrame([{"book": "REF full", **stats(full), "trades/day": round(nT(Tall) / days, 1)},
                      {"book": "REF agreed only (w=15)", **stats(agr), "trades/day": round(nT(Tf) / days, 1)},
                      {"book": "luck median (random, same count)", "TEST_sharpe": np.median(luck)}])
    print("\n== books on TEST"); print(B.round(3).to_string(index=False))
    sa = stats(agr)["TEST_sharpe"]; print(f"agreed book beats {sum(sa > v for v in luck)}/20 random; luck range {min(luck):.2f}..{max(luck):.2f}")
    for h, (a_, z_) in {"2025-07..12": ("2025-07-01", "2025-12-31"), "2026-01..11": ("2026-01-01", TEST[1])}.items():
        print(h, "REF full", round(sharpe(full[a_:z_]), 3), "| REF agreed", round(sharpe(agr[a_:z_]), 3))
    tab.to_csv(REPORTS / "agree_ref_test_trades.csv"); B.to_csv(REPORTS / "agree_ref_test_books.csv", index=False)
    log_run("AGREE_REF_TEST", "finished", plan=sha[:12])


if __name__ == "__main__":
    main()
