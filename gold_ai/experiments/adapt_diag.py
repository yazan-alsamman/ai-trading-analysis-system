"""Info only (no choice): where do ADAPT's ~65 trades/day come from, and which subsets carry the result?
Rebuilds ADAPT's quarterly choices at trade level (must reproduce adapt_run's book), tags each trade and shows
R/trade and book Sharpe for subsets on 2021-07..2025-06, 2023-01..2025-06 and TEST (info)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .cand_lab import load
from .sub_step1 import REPORTS, SUB, V2
from .sub_step3 import QS, QS_BIG_V2, candidates, options
from .sub_step45 import sharpe
from .sub_test import TEST

assert V2, "run with SUBV=2"
DAYS = pd.bdate_range("2020-01-01", TEST[1])
WINS = {"DEV 2021-07..2025-06": ("2021-07-01", "2025-06-30"), "2023-01..2025-06": ("2023-01-01", "2025-06-30"), "TEST(info)": TEST}


def select_pct(d: pd.DataFrame, q: float, months) -> pd.DataFrame:
    """sub_test.select plus the trade's percentile inside the trailing-12-month scores."""
    d = d.copy(); d["M"] = d["t"].dt.to_period("M"); sel = []
    for M in months:
        h = np.sort(d[(d["M"] >= M - 12) & (d["M"] < M)]["score"].to_numpy())
        if len(h) < 50:
            continue
        cur = d[d["M"] == M]; thr = np.quantile(h, 1 - q)
        x = cur[cur["score"] >= thr].sort_values("score", ascending=False).drop_duplicates("cid").copy()
        x["pct"] = np.searchsorted(h, x["score"].to_numpy(), side="right") / len(h); sel.append(x)
    return pd.concat(sel) if sel else d.iloc[:0]


def main() -> None:
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.concat([pd.read_parquet(SUB / "step3_scores.parquet")[["row", "engine", "combo", "score"]],
                   pd.read_parquet(SUB / "adapt_test_scores.parquet")[["row", "engine", "combo", "score"]]], ignore_index=True)
    months = pd.period_range("2020-01", "2026-11", freq="M"); opts = options(); TR = {}; RD = {}
    for e, combos in sorted(opts.items()):
        Ce = C[C["engine"] == e]
        raw = Ce.sort_values("pos", kind="stable").drop_duplicates("cid").dropna(subset=[combos[0]]).assign(pct=np.nan)
        cand = [("no_model", combos[0], raw)]
        for q in (QS_BIG_V2 if len(combos) > 1 else QS):
            for c in combos:
                Pe = P[(P["engine"] == e) & (P["combo"] == c)].drop_duplicates("row", keep="last")
                d = Ce.loc[Ce.index.intersection(Pe["row"])].copy(); d["score"] = Pe.set_index("row").loc[d.index, "score"].to_numpy()
                cand.append((f"q{q:g}|{c}", c, select_pct(d.dropna(subset=["score"]), q, months).dropna(subset=[c])))
        for rank, (nm, c, d) in enumerate(cand):
            TR[(e, nm)] = d.assign(r=d[c], opt=nm, eng=e)[["pos", "side", "t", "cid", "r", "pct", "opt", "eng"]]
            RD[(e, nm)] = d.groupby("t")[c].sum().reindex(DAYS, fill_value=0.0)
    L = pd.read_csv(REPORTS / "adapt_choices.csv"); L["quarter"] = pd.to_datetime(L["quarter"])
    parts, W = [], []
    for M in pd.period_range("2021-07", "2026-11", freq="M"):
        Q = pd.Timestamp(M.start_time).to_period("Q").start_time
        ch = L[(L["quarter"] == Q) & L["on"]]; w = {}
        for _, r in ch.iterrows():
            h = RD[(r["engine"], r["option"])]; h = h[(h.index >= M.start_time - pd.DateOffset(months=12)) & (h.index < M.start_time)]
            if len(h) >= 120 and h.std(ddof=1) > 0:
                w[r["engine"]] = (1 / h.std(ddof=1), r["option"], r["trail_sharpe"])
        if not w:
            continue
        s = sum(v[0] for v in w.values()); rk = pd.Series({e: v[2] for e, v in w.items()}).rank(ascending=False)
        for e, (v, opt, ts) in w.items():
            d = TR[(e, opt)]; d = d[(d["t"] >= M.start_time) & (d["t"] <= M.end_time)]
            parts.append(d.assign(w=len(w) * v / s, trail_rank=rk[e], n_on=len(w)))
    X = pd.concat(parts, ignore_index=True).sort_values(["side", "pos"], kind="stable").reset_index(drop=True)
    X["wr"] = X["w"] * X["r"]
    book = X.groupby("t")["wr"].sum().reindex(DAYS, fill_value=0.0)
    ref = pd.read_csv(REPORTS / "adapt_compare.csv"); print("reproduce adapt_run:", {k: round(sharpe(book[a:z]), 3) for k, (a, z) in WINS.items()})
    print(ref[ref["book"].str.startswith("ADAPTIVE")][["period", "sharpe", "trades/day"]].to_string(index=False))
    # tags
    X["kind"] = np.where(X["opt"] == "no_model", "no_model", "model")
    X["fam"] = X["eng"].str.split(":").str[0]
    X["strength"] = pd.cut(X["pct"], [0, 0.95, 0.98, 0.99, 1.0001], labels=["<95%", "95-98%", "98-99%", ">=99%"])
    X["top_rank"] = pd.cut(X["trail_rank"], [0, 5, 10, 20, 100], labels=["top5", "6-10", "11-20", "21+"])
    wit = np.zeros(len(X), dtype=int); pos = X["pos"].to_numpy(); side = X["side"].to_numpy(); eng = X["eng"].to_numpy()
    for s in (-1, 1):
        idx = np.flatnonzero(side == s); lo = 0
        for k, i in enumerate(idx):
            while pos[idx[lo]] < pos[i] - 15:
                lo += 1
            wit[i] = len({eng[j] for j in idx[lo:k + 1] if eng[j] != eng[i] and pos[j] <= pos[i]})
    X["witness"] = pd.cut(wit, [-1, 0, 1, 3, 100], labels=["0", "1", "2-3", "4+"])
    days_n = {k: len(DAYS[(DAYS >= a) & (DAYS <= z)]) for k, (a, z) in WINS.items()}
    pd.set_option("display.width", 240)
    for tag in ("kind", "fam", "strength", "top_rank", "witness"):
        rows = []
        for wn, (a, z) in WINS.items():
            Y = X[(X["t"] >= a) & (X["t"] <= z)]; base = sharpe(book[a:z])
            for g, G in Y.groupby(tag, observed=True):
                only = G.groupby("t")["wr"].sum().reindex(book[a:z].index, fill_value=0.0)
                rows.append({"window": wn, tag: g, "trades/day": len(G) / days_n[wn], "R/trade": G["r"].mean(),
                             "share_of_book_R%": 100 * G["wr"].sum() / Y["wr"].sum(), "Sharpe only this": sharpe(only),
                             "Sharpe without": sharpe(book[a:z] - only), "book": base})
        print(f"\n=== by {tag}\n", pd.DataFrame(rows).round(3).to_string(index=False))
    X.to_parquet(SUB / "adapt_trades_diag.parquet")


if __name__ == "__main__":
    main()
