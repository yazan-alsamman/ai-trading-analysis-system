"""Quick check before the unified engine: do opportunity / agreement features rank candidates WITHIN a day better than
the historical ~0.02? Raw universe (all TRIAD + BOOK5 families), 2019-2023 only. Descriptive, no model, no fitting.
Features at a candidate's bar, from candidates at the same or earlier bars only (causal):
  same30 / opp30 = distinct OTHER families with a same-side / opposite-side candidate in the last 30 minutes
  net30 = same30 - opp30; rows30 = all same-side rows in the last 30 minutes; first = no same-side row in last 30 min
  trend = side x H4 EMA50-slope sign (reference feature)
IC = Spearman(feature, R) per day, averaged over days. Also per family-day (removes family mix) and deduped."""
from __future__ import annotations

import numba
import numpy as np
import pandas as pd

from ..settings import REPORTS
from .cand_families2 import trend_sign
from .cand_lab import load
from .cand_redundancy import _cluster, universe

A0, A1 = "2019-01-01", "2023-12-31"
WIN_NS = np.int64(30 * 60 * 10**9)


@numba.njit(cache=True)
def _agree(ns, side, fid, nfam):
    n = len(ns); same = np.zeros(n, np.int32); opp = np.zeros(n, np.int32); rows = np.zeros(n, np.int32)
    seen_s = np.full(nfam, -1, np.int64); seen_o = np.full(nfam, -1, np.int64)
    j0 = 0
    for i in range(n):
        while ns[i] - ns[j0] > WIN_NS:
            j0 += 1
        k = i
        while k + 1 < n and ns[k + 1] == ns[i]:   # same bar counts as known
            k += 1
        for j in range(j0, k + 1):
            if j == i:
                continue
            f = fid[j]
            if side[j] == side[i]:
                rows[i] += 1
                if f != fid[i] and seen_s[f] != i:
                    seen_s[f] = i; same[i] += 1
            else:
                if f != fid[i] and seen_o[f] != i:
                    seen_o[f] = i; opp[i] += 1
    return same, opp, rows


def day_ic(X: pd.DataFrame, feat: str, by: list[str]) -> float:
    def sp(g):
        if len(g) < 5 or g[feat].nunique() < 2:
            return np.nan
        return g[feat].rank().corr(g["r"].rank())
    return float(X.groupby(by).apply(sp).mean())


def main() -> None:
    b = load(); U = universe(b)
    ns = b.index.as_unit("ns").asi8
    U["ns"] = ns[U["pos"]]; U["t"] = pd.to_datetime(b["tday"].to_numpy()[U["pos"]])
    U = U[(U["t"] >= A0) & (U["t"] <= A1)].sort_values("ns", kind="stable").reset_index(drop=True)
    U["fid"] = U["family"].astype("category").cat.codes
    same, opp, rows = _agree(U["ns"].to_numpy(), U["side"].to_numpy().astype(np.int64), U["fid"].to_numpy().astype(np.int64),
                             int(U["fid"].max()) + 1)
    U["same30"], U["opp30"], U["rows30"] = same, opp, rows
    U["net30"] = U["same30"] - U["opp30"]; U["first"] = (U["rows30"] == 0).astype(int)
    U["trend"] = U["side"].to_numpy() * trend_sign(b, "4h")[U["pos"]]
    # dedup: first candidate of each opportunity (30 min, 0.5 ATR, any family)
    o, atr = b["open"].to_numpy(), b["atr"].to_numpy()
    g = U["side"].to_numpy() * 10_000; oo = np.lexsort((U["ns"].to_numpy(), g)); cid = np.empty(len(U), np.int64)
    cid[oo] = _cluster(U["ns"].to_numpy()[oo], o[U["pos"]][oo], atr[U["pos"]][oo], g[oo], WIN_NS, 0.5)
    U["cid"] = cid
    D = U.sort_values("ns").drop_duplicates("cid")
    feats = ["same30", "opp30", "net30", "rows30", "first", "trend"]
    res = []
    for f in feats:
        res.append({"feature": f, "IC_day_all": day_ic(U, f, ["t"]), "IC_family_day": day_ic(U, f, ["t", "family"]),
                    "IC_day_dedup": day_ic(D, f, ["t"])})
    R = pd.DataFrame(res)
    # by year (net30, all rows, per family-day)
    U["y"] = U["t"].dt.year
    yr = {y: day_ic(g_, "net30", ["t", "family"]) for y, g_ in U.groupby("y")}
    # mean R by net30 bucket, demeaned per family (so family mix does not drive it)
    U["r_dm"] = U["r"] - U.groupby("family")["r"].transform("mean")
    U["bucket"] = pd.cut(U["net30"], [-99, -3, -1, 0, 2, 5, 99], labels=["<=-3", "-2..-1", "0", "1..2", "3..5", ">=6"])
    bk = U.groupby("bucket", observed=True).agg(rows=("r", "size"), r_minus_family_mean=("r_dm", "mean"))
    pd.set_option("display.width", 200)
    out = [R.round(4).to_string(index=False), "net30 IC per family-day by year: " + str({k: round(v, 4) for k, v in yr.items()}),
           bk.round(4).to_string()]
    txt = "\n\n".join(out); print(txt)
    R.to_csv(REPORTS / "unified_quickcheck.csv", index=False)
    (REPORTS / "unified_quickcheck_log.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
