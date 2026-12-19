"""TREND-BREAK LAG (user question 2026-12-03): when the trend TRIAD trades breaks, how fast do TREND / SWARM stop the old side and
start the new one, and what do the late old-side trades cost? Descriptive, hindsight pivots (not a strategy). Live stack untouched.

Pivots: zigzag on M1 closes with a reversal size of K x H1 ATR (K = 2, sensitivity K = 3). A pivot is a top (old side = BUY) or a
bottom (old side = SELL); "confirmed" = the moment price has moved K x ATR from the pivot (the earliest anyone could know).
Only pivots where the book traded the old side in the 2 h before the pivot ("TRIAD was in that trend").
Per pivot: old-side entries after the pivot (before / after confirmation) and their R; minutes pivot -> last old-side entry;
minutes pivot -> first new-side entry. Reference: the book's average R per trade in the same window.
Books: TREND = stored C+D TP2 book (2024->end); SWARM = stored ARM F book (2026). Writes reports/trend_break_lag.md.
"""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402

P = config.DATA / "processed"
from tsr.levels import htf_atr  # noqa: E402
D = load(); bars = D["bars"]; c = bars.close.to_numpy(); A = htf_atr(bars, "1h", 24).to_numpy()
idx = bars.index


def zigzag(k, lo_i, hi_i):
    """[(pivot_i, +1 top / -1 bottom, confirm_i)]: reversal of k x H1 ATR from the running extreme."""
    piv, d, hi, lo = [], 0, lo_i, lo_i
    for j in range(lo_i, hi_i):
        a = A[j]
        if not np.isfinite(a):
            continue
        if d >= 0 and c[j] > c[hi]:
            hi = j
        if d <= 0 and c[j] < c[lo]:
            lo = j
        if d >= 0 and c[hi] - c[j] >= k * a:
            piv.append((hi, 1, j)); d = -1; lo = j
        elif d <= 0 and c[j] - c[lo] >= k * a:
            piv.append((lo, -1, j)); d = 1; hi = j
    return piv


def books():
    T = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").rename(columns={"r_tp2": "r"})
    T = T[T.entry_time >= "2024-01-01"][["entry_time", "side", "r"]].assign(book="TREND")
    S = pd.read_parquet(P / "intra_fx_step3_books.parquet")
    S = S[S.book.str.startswith("ARM F")][["entry_time", "side", "r"]].assign(book="SWARM")
    out = []
    for B in (T, S):
        B = B.copy(); B["j"] = idx.searchsorted(pd.DatetimeIndex(B.entry_time)) - 1   # signal bar = entry bar - 1
        out.append(B.sort_values("j").reset_index(drop=True))
    return out


rows, per = [], []
for B in books():
    name = B.book.iloc[0]
    lo, hi = int(B.j.min()) - 2000, int(B.j.max()) + 2000
    for K in (2, 3):
        pv = zigzag(K, max(lo, 0), min(hi, len(c)))
        J, S_, R = B.j.to_numpy(), B.side.to_numpy(), B.r.to_numpy()
        for p_i, kind, cf_i in pv:
            old = kind                                  # top -> old side BUY (+1); bottom -> SELL (-1)
            pre = (J >= p_i - 120) & (J < p_i) & (S_ == old)
            if pre.sum() == 0:
                continue
            nxt = [q for q in pv if q[0] > p_i]
            end = nxt[0][2] if nxt else p_i + 1440          # until the next pivot is confirmed
            after = (J >= p_i) & (J < end)
            o_bc = after & (S_ == old) & (J < cf_i); o_ac = after & (S_ == old) & (J >= cf_i)
            new = after & (S_ == -old)
            first_new = (J[new].min() - p_i) if new.any() else np.nan
            last_old = (J[after & (S_ == old)].max() - p_i) if (after & (S_ == old)).any() else 0
            per.append({"book": name, "K": K, "pivot": idx[p_i], "confirm_min": cf_i - p_i, "pre_old": int(pre.sum()),
                        "old_before_conf": int(o_bc.sum()), "R_old_before_conf": R[o_bc].sum(),
                        "old_after_conf": int(o_ac.sum()), "R_old_after_conf": R[o_ac].sum(),
                        "min_to_last_old": last_old, "min_to_first_new": first_new,
                        "new_n": int(new.sum()), "R_new": R[new].sum()})
X = pd.DataFrame(per)
avg = {n: B.r.mean() for n, B in zip(("TREND", "SWARM"), books())}
for (b, K), g in X.groupby(["book", "K"]):
    n_ob, n_oa = g.old_before_conf.sum(), g.old_after_conf.sum()
    rows.append({"book": b, "K x ATR": K, "pivots (TRIAD in trend)": len(g),
                 "median min to confirm": g.confirm_min.median(),
                 "old-side entries after pivot / pivot": (n_ob + n_oa) / len(g),
                 "… of them after confirmation": n_oa / len(g),
                 "R/trade old side before conf": g.R_old_before_conf.sum() / max(n_ob, 1),
                 "R/trade old side after conf": g.R_old_after_conf.sum() / max(n_oa, 1),
                 "total R old side after pivot": g.R_old_before_conf.sum() + g.R_old_after_conf.sum(),
                 "median min to last old entry": g.min_to_last_old.median(),
                 "median min to first new entry": g.min_to_first_new.median(),
                 "pivots with no new-side entry": g.min_to_first_new.isna().mean(),
                 "R/trade new side": g.R_new.sum() / max(g.new_n.sum(), 1),
                 "book avg R/trade": avg[b]})
T = pd.DataFrame(rows)
out = [__doc__.replace("\n", "  \n"), "", T.round(3).T.to_markdown(), "",
       "## Worst 10 pivots by old-side R after the pivot (K = 2)", "",
       X[X.K == 2].assign(old_R=lambda x: x.R_old_before_conf + x.R_old_after_conf).nsmallest(10, "old_R")
       [["book", "pivot", "confirm_min", "old_before_conf", "old_after_conf", "old_R", "min_to_first_new"]].round(2).to_markdown(index=False), ""]
(config.ROOT / "reports" / "trend_break_lag.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out[2:]))
