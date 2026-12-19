"""AGREE_REF_PLAN_AMEND1 on DEV: witnesses W18 / W32, min witnesses 1 / 2, moment cap none / 1 / 2 -> 12 REF books."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .sub_agree_checks import CMP, picks, ref_book, sh
from .sub_overlap import DEV, near
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates
from .sub_test import V2B_DROP
from .trend_filter import trades as ref_trades

PLAN = "gold_ai/plans/AGREE_REF_PLAN_AMEND1.md"


def witnesses(d: pd.DataFrame, X: pd.DataFrame) -> np.ndarray:
    n = np.zeros(len(d), int)
    for _, g in X.groupby("engine"):
        n += near(d["pos"].to_numpy(), d["side"].to_numpy(), g["pos"].to_numpy(), g["side"].to_numpy(), 15)
    return n


def cap_weights(d: pd.DataFrame, keep: np.ndarray, cap) -> np.ndarray:
    w = keep.astype(float)
    if cap is None:
        return w
    for s in (1, -1):
        ii = np.flatnonzero(keep & (d["side"].to_numpy() == s))
        if not len(ii):
            continue
        ii = ii[np.argsort(d["pos"].to_numpy()[ii], kind="stable")]
        cl = np.cumsum(np.r_[0, np.diff(d["pos"].to_numpy()[ii]) > 30])
        k = np.bincount(cl)[cl]; w[ii] = np.minimum(1.0, cap / k)
    return w


def main() -> None:
    sha = verify(PLAN); log_run("AGREE_REF_VARIANTS", "started", plan=sha[:12])
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    G = pd.read_csv(REPORTS / "sub_step4_gate.csv").set_index("engine")
    model = [e for e in G.index if CH.loc[e, "option"] != "no_model"]
    W18 = [e for e in model if G.loc[e, "PASS"] and e not in V2B_DROP]; W32 = W18 + [e for e in model if not G.loc[e, "PASS"]]
    allX = {e: picks(C, P, e, CH.loc[e, "combo"], float(CH.loc[e, "option"][1:])) for e in W32}
    Tall = ref_trades(b); days = pd.bdate_range(*CMP); rows = []
    for wn, W in (("W18", W18), ("W32", W32)):
        X = pd.concat([allX[e] for e in W]); nw = {n: witnesses(d, X) for n, d in Tall.items()}
        for mn in (1, 2):
            for cap in (None, 1, 2):
                T, kept = {}, []
                for n, d in Tall.items():
                    inn = ((d["t"] >= DEV[0]) & (d["t"] <= DEV[1])).to_numpy(); keep = nw[n] >= mn
                    w = np.where(inn, cap_weights(d, keep, cap), 1.0)
                    T[n] = d.assign(r=d["r"].to_numpy() * w)
                    k = d[inn & keep & (d["t"] >= CMP[0]).to_numpy() & (d["t"] <= CMP[1]).to_numpy()]; kept.append(k)
                K = pd.concat(kept); nd = K.groupby("t").size().reindex(days, fill_value=0)
                mom = K.groupby("t")["pos"].apply(lambda s: 1 + int((np.diff(np.sort(s.to_numpy())) > 30).sum())).reindex(days, fill_value=0)
                x = ref_book(T); x = x[(x.index >= CMP[0]) & (x.index <= CMP[1])]
                rows.append({"witnesses": wn, "min_w": mn, "cap": cap or "none", "sharpe": sh(x),
                             **{str(y): sh(x[x.index.year == y]) for y in range(2021, 2026)},
                             "top10%": 100 * x.nlargest(10).sum() / x.sum(), "win_months%": 100 * (x.groupby(x.index.to_period("M")).sum() > 0).mean(),
                             "trades/day": nd.mean(), "median/day": nd.median(), "zero_days%": 100 * (nd == 0).mean(), "moments/day": mom.mean()})
                print(rows[-1]["witnesses"], mn, cap, round(rows[-1]["sharpe"], 3), flush=True)
    O = pd.DataFrame(rows); ok = O[(O["median/day"] >= 3) & (O["zero_days%"] <= 25)]
    pool = ok if len(ok) else O
    best = pool[pool["sharpe"] >= pool["sharpe"].max() - 0.05].sort_values("moments/day", ascending=False).iloc[0]
    pd.set_option("display.width", 240); print(O.round(3).to_string(index=False))
    print("\nspread condition met by", len(ok), "of 12 | CHOSEN:", best[["witnesses", "min_w", "cap"]].to_dict(), "sharpe", round(best["sharpe"], 3))
    O.to_csv(REPORTS / "agree_ref_variants_dev.csv", index=False)
    log_run("AGREE_REF_VARIANTS", "finished", plan=sha[:12], chosen=f"{best['witnesses']}/{best['min_w']}/{best['cap']}")


if __name__ == "__main__":
    main()
