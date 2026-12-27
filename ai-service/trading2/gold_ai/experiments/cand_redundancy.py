"""Descriptive: how many of the ~1.4M raw candidates are really distinct opportunities?
Clusters = same side, joined to the cluster's first candidate if within T minutes and |price diff| <= K x ATR_H1."""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from ..settings import REPORTS
from .cand_lab import load
from .raw_traits2 import TS, at, units

DEFS = {"D1 same family, 5 min": (5, None, True), "D2 any family, 5 min, 0.25 ATR": (5, 0.25, False),
        "D3 any family, 30 min, 0.5 ATR": (30, 0.5, False)}
WIN = {"2019-23": ("2019-01-01", "2023-12-31"), "2024-26": ("2024-01-01", "2026-11-05")}


@numba.njit(cache=True)
def _cluster(ns, px, atr, grp, tmax_ns, k):
    """Input sorted by (grp, ns). Greedy: start a cluster at the first unassigned row; rows join while same grp,
    within tmax of the start and |px - px_start| <= k*atr_start (k < 0 = no price rule)."""
    n = len(ns); cid = np.empty(n, np.int64); c = -1; s = 0
    for i in range(n):
        if i == 0 or grp[i] != grp[s] or ns[i] - ns[s] > tmax_ns or (k >= 0 and abs(px[i] - px[s]) > k * atr[s]):
            c += 1; s = i
        cid[i] = c
    return cid


def universe(b) -> pd.DataFrame:
    parts = [d.assign(family=f"{e}:{f}") for e, f, d in units(b) if e != "T_SWARM"]
    rows = pd.read_parquet(TS + "intra_f_h_rows.parquet", columns=["i", "side", "r", "entry_time"])
    fam = pd.read_parquet(TS + "intra_f_h_fam.parquet", columns=["i", "family"]).drop_duplicates()
    sw = rows.merge(fam, on="i")
    parts.append(pd.DataFrame({"pos": at(b.index, sw["entry_time"]), "side": sw["side"].to_numpy(), "r": sw["r"].to_numpy(),
                               "family": "T_SWARM:" + sw["family"].astype(str)}))
    U = pd.concat([p[["pos", "side", "r", "family"]] for p in parts], ignore_index=True)
    return U[(U["pos"] >= 0) & U["r"].notna()].reset_index(drop=True)


def main() -> None:
    b = load(); U = universe(b)
    ns = b.index.as_unit("ns").asi8; o = b["open"].to_numpy(); atr = b["atr"].to_numpy()
    U["ns"] = ns[U["pos"]]; U["px"] = o[U["pos"]]; U["atr"] = atr[U["pos"]]
    U["t"] = pd.to_datetime(b["tday"].to_numpy()[U["pos"]])
    U["fid"] = U["family"].astype("category").cat.codes
    alld = pd.DatetimeIndex(sorted(set(pd.to_datetime(b["tday"].to_numpy()))))
    rows = []
    for w, (a, z) in WIN.items():
        X = U[(U["t"] >= a) & (U["t"] <= z)].copy()
        nd = ((alld >= a) & (alld <= z)).sum()
        rows.append({"window": w, "def": "raw rows", "per_day": len(X) / nd, "avg_size": 1.0, "ICC_R": np.nan})
        for name, (tm, k, by_fam) in DEFS.items():
            g = X["side"].to_numpy() * 10_000 + (X["fid"].to_numpy() if by_fam else 0)
            o_ = np.lexsort((X["ns"].to_numpy(), g))
            cid = np.empty(len(X), np.int64)
            cid[o_] = _cluster(X["ns"].to_numpy()[o_], X["px"].to_numpy()[o_], X["atr"].to_numpy()[o_], g[o_],
                               np.int64(tm * 60 * 10**9), -1.0 if k is None else float(k))
            X["cid"] = cid
            m = X.groupby("cid")["r"].transform("mean"); sz = X.groupby("cid")["r"].transform("size")
            multi = sz > 1
            icc = 1 - ((X.loc[multi, "r"] - m[multi]) ** 2).mean() / X.loc[multi, "r"].var()
            nfam = X.groupby("cid")["family"].nunique()
            rows.append({"window": w, "def": name, "per_day": X["cid"].nunique() / nd, "avg_size": len(X) / X["cid"].nunique(),
                         "ICC_R": icc, "share_rows_in_multi%": 100 * multi.mean(), "clusters_multi_family%": 100 * (nfam > 1).mean()})
        fam_day = X.groupby("family").size().div(nd).sort_values(ascending=False)
        print(w, "top families per day:", fam_day.head(12).round(1).to_dict(), flush=True)
    R = pd.DataFrame(rows)
    R.to_csv(REPORTS / "cand_redundancy.csv", index=False)
    pd.set_option("display.width", 220)
    print(R.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
