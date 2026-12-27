"""SWARM (INTRA-F-6 FIX + arm F): monthly vs weekly vs daily threshold updates. Research only; the live stack is not touched.

Scores = stored walk-forward arm F pool (intra_fx_step3_pool.parquet: best family score per minute/side, 3 seeds, scored
2025-01 -> 2026-11). Outcome = F15 net R (stop $15, no target, news fix; stop/ATR < 0.6 already skipped).
Every variant uses the live rule: threshold = score quantile giving PER_DAY (7) rows per trading day over a TRAILING window of
already-seen scores; only the update frequency / window change. Book = rows >= thr, one side per entry minute.
Registered rule (before running): a variant replaces MONTHLY only if it beats it on ret/DD AND Sharpe in BOTH 2025 (04-12) and 2026.
Writes reports/intraf_thr_freq.md.
"""
import numpy as np
import pandas as pd

from tsr import config, intraf

P = config.DATA / "processed"
U = pd.read_parquet(P / "intra_fx_step3_pool.parquet")
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["i", "side", "entry_time"])
L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet", columns=["i", "side", "r_F15"])
R0["r"] = L2.r_F15.to_numpy()
R = U.merge(R0, on=["i", "side"], how="left", validate="one_to_one").rename(columns={"score": "p"})
assert R.r.notna().all() and R.entry_time.notna().all()
R = R[np.isfinite(R.p)].reset_index(drop=True)
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
DAYS = pd.Index(sorted(R.d.unique()))
R["dj"] = DAYS.get_indexer(R.d)
by_day = [g.to_numpy() for _, g in R.groupby("dj").p]


def monthly() -> np.ndarray:
    """The research/live rule: per calendar month, previous 3 months' scores, 7/day."""
    months = pd.period_range(R.m.min(), R.m.max(), freq="M"); tdays = R.groupby("m").d.nunique()
    thr = np.full(len(R), np.inf)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy()
        thr[(R.m == M).to_numpy()] = intraf.threshold(R.p.to_numpy()[prev], int(tdays.reindex(months[k - 3:k]).fillna(0).sum()))
    return thr


def rolling(win: int, freq: str) -> np.ndarray:
    week = pd.DatetimeIndex(DAYS).to_period("W-SUN")
    tday = np.full(len(DAYS), np.inf); cur = np.inf
    for j in range(len(DAYS)):
        if (freq == "D" or j == 0 or week[j] != week[j - 1]) and j >= win:
            cur = intraf.threshold(np.concatenate(by_day[j - win:j]), win)
        tday[j] = cur if j >= win else np.inf
    return tday[R.dj.to_numpy()]


VARIANTS = {"MONTHLY (live)": monthly(), "WEEKLY 63d": rolling(63, "W"), "DAILY 63d": rolling(63, "D"),
            "WEEKLY 20d": rolling(20, "W"), "DAILY 20d": rolling(20, "D"), "DAILY 5d": rolling(5, "D")}
START = pd.Timestamp("2025-04-01").date()        # first month the monthly rule can trade (3 scored months before)


def book(thr):
    B = R[(R.p.to_numpy() >= thr) & (R.d >= START)]
    return B.sort_values(["entry_idx", "p"], ascending=[True, False]).drop_duplicates("entry_idx")


def metrics(B, lo, hi):
    lo_, hi_ = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
    days = DAYS[(DAYS >= lo_) & (DAYS <= hi_)]
    g = B[(B.d >= lo_) & (B.d <= hi_)]
    day = g.r.groupby(g.d).sum().reindex(days, fill_value=0.0)
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"trades": len(g), "/day": len(g) / len(days),
            "zero-days": float((g.groupby("d").size().reindex(days, fill_value=0) == 0).mean()),
            "R/trade": g.r.mean(), "totR": day.sum(), "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd,
            "ret/DD": day.sum() / abs(dd)}


WIN = {"2025 (04-12)": ("2025-04-01", "2025-12-31"), "2026": ("2026-01-01", "2026-12-31"),
       "2026 no Sunday-eve": None}
books = {k: book(v) for k, v in VARIANTS.items()}
ref = pd.read_parquet(P / "intra_fx_step3_books.parquet")
ref = ref[ref.book.str.startswith("ARM F")]
mine = books["MONTHLY (live)"]; mine26 = mine[mine.d >= pd.Timestamp("2026-01-01").date()]
same = len(set(zip(mine26.i, mine26.side)) & set(zip(ref.i, ref.side)))
print(f"parity 2026: MONTHLY {len(mine26)} trades vs stored ARM F book {len(ref)}, common {same}")


def sunday_eve(B):
    ny = B.entry_time.dt.tz_convert("America/New_York")
    return B[~((ny.dt.day_of_week == 6) & (ny.dt.hour >= 18))]


rows = []
for k, B in books.items():
    for w, rng in WIN.items():
        rows.append({"variant": k, "window": w, **(metrics(B, *rng) if rng else metrics(sunday_eve(B), "2026-01-01", "2026-12-31"))})
T = pd.DataFrame(rows)
base = T[T.variant == "MONTHLY (live)"].set_index("window")
verdict = []
for k in VARIANTS:
    if k.startswith("MONTHLY"):
        continue
    s = T[T.variant == k].set_index("window")
    ok = all((s.loc[w, "ret/DD"] > base.loc[w, "ret/DD"]) and (s.loc[w, "Sharpe"] > base.loc[w, "Sharpe"])
             for w in ("2025 (04-12)", "2026"))
    verdict.append(f"- {k}: {'PASS' if ok else 'FAIL'}")
fmt = {"/day": "{:.2f}", "zero-days": "{:.0%}", "R/trade": "{:+.3f}", "totR": "{:+.0f}", "Sharpe": "{:.2f}", "maxDD": "{:.0f}",
       "ret/DD": "{:.2f}"}


def md(df):
    d = df.copy()
    for c, f in fmt.items():
        d[c] = d[c].map(f.format)
    return d.to_markdown(index=False)


out = ["# SWARM threshold update frequency (monthly vs weekly vs daily)", "",
       "Stored walk-forward arm F pool scores, F15 net R, one side per minute, no cap. Threshold = 7/day quantile of a trailing "
       "window of already-seen scores. Registered: replace MONTHLY only if ret/DD AND Sharpe beat it in BOTH 2025 (04-12) and 2026. "
       "2026 has been seen before (one-shot test used 2026-11-29). 'no Sunday-eve' = info only.", "",
       f"Parity 2026: MONTHLY {len(mine26)} trades vs stored ARM F book {len(ref)} (common {same}).", "", md(T), "",
       "## Verdict", "", *verdict, ""]
(config.ROOT / "reports" / "intraf_thr_freq.md").write_text("\n".join(out), encoding="utf-8")
print(md(T)); print("\n".join(verdict))
