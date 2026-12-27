"""How many v2b / v2 book trades are also reference (BOOK5 + TRIAD) trades? DEV 2021-01-01 .. 2025-06-30 only
(TEST selections were not saved trade by trade). Exact = same entry bar and side; near = same side within 15 bars."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import load
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates, select
from .sub_test import V2B_DROP
from .trend_filter import trades as ref_trades

DEV = ("2021-01-01", "2025-06-30")


def book_trades(b, C):
    P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    eng = pd.read_csv(SUB / "step5_choice.csv", index_col=0).iloc[:, 0]["engines"].split(",")
    out = []
    for e in eng:
        opt, col = CH.loc[e, "option"], CH.loc[e, "combo"]
        if opt == "no_model":
            d = C[C["engine"] == e].sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[col])
        else:
            d = select(C, P[(P["engine"] == e) & (P["combo"] == col)], col, float(opt[1:])).dropna(subset=[col])
        d = d[(pd.to_datetime(d["t"]) >= DEV[0]) & (pd.to_datetime(d["t"]) <= DEV[1])]
        out.append(pd.DataFrame({"engine": e, "pos": C.loc[d.index, "pos"].to_numpy(), "side": C.loc[d.index, "side"].to_numpy(),
                                 "t": pd.to_datetime(d["t"]).to_numpy(), "r": d[col].to_numpy()}))
    return pd.concat(out, ignore_index=True)


def near(pos: np.ndarray, side: np.ndarray, ref_pos: np.ndarray, ref_side: np.ndarray, w: int) -> np.ndarray:
    hit = np.zeros(len(pos), bool)
    for s in (1, -1):
        rp = np.sort(ref_pos[ref_side == s]); m = side == s
        i = np.searchsorted(rp, pos[m] - w); j = np.searchsorted(rp, pos[m] + w, side="right")
        hit[np.flatnonzero(m)] = j > i
    return hit


def main() -> None:
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    V = book_trades(b, C)
    R = ref_trades(b)
    R = pd.concat([d.assign(src=n) for n, d in R.items()], ignore_index=True)
    R = R[(R["t"] >= DEV[0]) & (R["t"] <= DEV[1])]
    rows = []
    for name, keep in (("v2b", ~V["engine"].isin(V2B_DROP)), ("v2", np.ones(len(V), bool))):
        X = V[keep].copy()
        X["exact"] = pd.MultiIndex.from_arrays([X["pos"], X["side"]]).isin(pd.MultiIndex.from_arrays([R["pos"], R["side"]]))
        X["near15"] = near(X["pos"].to_numpy(), X["side"].to_numpy(), R["pos"].to_numpy(), R["side"].to_numpy(), 15)
        for src in ["ALL REF"] + sorted(R["src"].unique()):
            Rs = R if src == "ALL REF" else R[R["src"] == src]
            ex = pd.MultiIndex.from_arrays([X["pos"], X["side"]]).isin(pd.MultiIndex.from_arrays([Rs["pos"], Rs["side"]]))
            nr = near(X["pos"].to_numpy(), X["side"].to_numpy(), Rs["pos"].to_numpy(), Rs["side"].to_numpy(), 15)
            rows.append({"book": name, "vs": src, "book_trades": len(X), "exact_%": 100 * ex.mean(), "near15_%": 100 * nr.mean(),
                         "R_exact": X.loc[ex, "r"].mean(), "R_near15": X.loc[nr, "r"].mean(), "R_rest": X.loc[~nr, "r"].mean()})
        dd = X.groupby("t")["exact"].sum()
        print(name, "days with >= 5 exact shared trades:", int((dd >= 5).sum()), "of", X["t"].nunique(),
              "| max shared in one day:", int(dd.max()))
        top = X[X["exact"]].groupby("engine").size().sort_values(ascending=False).head(6)
        print(name, "engines with most exact overlaps:", top.to_dict())
    O = pd.DataFrame(rows)
    pd.set_option("display.width", 220); print(O.round(3).to_string(index=False))
    O.to_csv(REPORTS / "sub_overlap_dev.csv", index=False)


if __name__ == "__main__":
    main()
