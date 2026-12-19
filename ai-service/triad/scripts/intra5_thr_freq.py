"""TREND (INTRA-5 C+D TP2): monthly vs weekly vs daily threshold updates. Research only; the live stack is not touched.

Scores = the stored walk-forward C+D scores (monthly models, OOS). Outcome = TP2 net R (intra5_dev_tp2_r.npy).
Every variant uses the live rule: threshold = score quantile giving PER_DAY (5) rows per trading day over a TRAILING window of
already-seen scores; only the update frequency and the window length change. Book = rows >= thr, one side per entry minute.
Registered rule (before running): a variant replaces MONTHLY only if it beats it on ret/DD AND Sharpe in BOTH 2017-23 and 2024->end.
Writes reports/intra5_thr_freq.md.
"""
import numpy as np
import pandas as pd

from tsr import config, intra5

P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet", columns=["entry_idx", "entry_time"])
R["p"] = np.load(P / "intra5_scores_regens.npy")
R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
R = R[np.isfinite(R.p)].reset_index(drop=True)
DAYS = pd.Index(sorted(R.d.unique()))
R["dj"] = DAYS.get_indexer(R.d)
by_day = [g.to_numpy() for _, g in R.groupby("dj").p]          # scores per trading day, in DAYS order


def thr_from(j0: int, j1: int) -> float:
    s = np.concatenate(by_day[j0:j1])
    return intra5.threshold(s, j1 - j0)


def monthly() -> np.ndarray:
    """Exactly the research/live rule: per calendar month, previous 3 months' scores."""
    months = pd.period_range(R.m.min(), R.m.max(), freq="M"); tdays = R.groupby("m").d.nunique()
    thr = np.full(len(R), np.inf)
    for k, M in enumerate(months):
        if k < 3:
            continue
        prev = R.m.isin(months[k - 3:k]).to_numpy()
        if prev.sum() == 0:
            continue
        t = intra5.threshold(R.p.to_numpy()[prev], int(tdays.reindex(months[k - 3:k]).fillna(0).sum()))
        thr[(R.m == M).to_numpy()] = t
    return thr


def rolling(win: int, freq: str) -> np.ndarray:
    """Threshold per trading day from the `win` trading days before the update day; freq 'D' = every day, 'W' = Mondays."""
    week = pd.DatetimeIndex(DAYS).to_period("W-SUN")
    tday = np.full(len(DAYS), np.inf); cur = np.inf
    for j in range(len(DAYS)):
        new_period = freq == "D" or j == 0 or week[j] != week[j - 1]
        if new_period and j >= win:
            cur = thr_from(j - win, j)
        tday[j] = cur if j >= win else np.inf
    return tday[R.dj.to_numpy()]


VARIANTS = {"MONTHLY (live)": monthly(), "WEEKLY 63d": rolling(63, "W"), "DAILY 63d": rolling(63, "D"),
            "WEEKLY 20d": rolling(20, "W"), "DAILY 20d": rolling(20, "D"), "DAILY 5d": rolling(5, "D")}
START = pd.Timestamp("2017-04-01").date()          # same first month as the research book


def book(thr: np.ndarray) -> pd.DataFrame:
    B = R[(R.p.to_numpy() >= thr) & (R.d >= START)]
    return B.sort_values(["entry_idx", "p"], ascending=[True, False]).drop_duplicates("entry_idx")


def metrics(B: pd.DataFrame, lo: str, hi: str) -> dict:
    lo_, hi_ = pd.Timestamp(lo).date(), pd.Timestamp(hi).date()
    days = DAYS[(DAYS >= lo_) & (DAYS <= hi_)]
    g = B[(B.d >= lo_) & (B.d <= hi_)]
    day = g.r2.groupby(g.d).sum().reindex(days, fill_value=0.0)
    eq = day.cumsum(); dd = (eq - eq.cummax()).min()
    return {"trades": len(g), "/day": len(g) / len(days), "zero-days": float((g.groupby("d").size().reindex(days, fill_value=0) == 0).mean()),
            "R/trade": g.r2.mean(), "totR": day.sum(), "Sharpe": day.mean() / day.std() * np.sqrt(252), "maxDD": dd,
            "ret/DD": day.sum() / abs(dd)}


WIN = {"2017-23": ("2017-04-01", "2023-12-31"), "2024->end": ("2024-01-01", "2026-12-31"),
       "2025->end": ("2025-01-01", "2026-12-31")}
books = {k: book(v) for k, v in VARIANTS.items()}
ref = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
print("parity: MONTHLY trades", len(books["MONTHLY (live)"]), "vs stored book", len(ref))

T = pd.DataFrame([{"variant": k, "window": w, **metrics(B, *WIN[w])} for k, B in books.items() for w in WIN])
Y = pd.DataFrame([{"variant": k, "year": y, **metrics(B, f"{y}-01-01", f"{y}-12-31")}
                  for k, B in books.items() for y in range(2018, 2027)])
base = T[T.variant == "MONTHLY (live)"].set_index("window")
verdict = []
for k in VARIANTS:
    if k.startswith("MONTHLY"):
        continue
    s = T[T.variant == k].set_index("window")
    ok = all((s.loc[w, "ret/DD"] > base.loc[w, "ret/DD"]) and (s.loc[w, "Sharpe"] > base.loc[w, "Sharpe"])
             for w in ("2017-23", "2024->end"))
    verdict.append(f"- {k}: {'PASS' if ok else 'FAIL'}")

fmt = {"/day": "{:.2f}", "zero-days": "{:.0%}", "R/trade": "{:+.3f}", "totR": "{:+.0f}", "Sharpe": "{:.2f}", "maxDD": "{:.0f}",
       "ret/DD": "{:.2f}"}


def md(df: pd.DataFrame) -> str:
    d = df.copy()
    for c, f in fmt.items():
        d[c] = d[c].map(f.format)
    return d.to_markdown(index=False)


out = ["# TREND threshold update frequency (monthly vs weekly vs daily)", "",
       "Stored walk-forward C+D scores, TP2 net R, one side per minute, no position cap. Threshold = 5/day quantile of a trailing "
       "window of already-seen scores. Registered: replace MONTHLY only if ret/DD AND Sharpe beat it in BOTH 2017-23 and 2024->end.",
       "", f"Parity: MONTHLY {len(books['MONTHLY (live)'])} trades vs stored book {len(ref)}.", "", "## Windows", "", md(T), "",
       "## Verdict", "", *verdict, "", "## Per year (R/trade, Sharpe)", "",
       Y.pivot(index="year", columns="variant", values="R/trade").round(3).to_markdown(), "",
       Y.pivot(index="year", columns="variant", values="Sharpe").round(2).to_markdown(), ""]
(config.ROOT / "reports" / "intra5_thr_freq.md").write_text("\n".join(out), encoding="utf-8")
print(md(T)); print("\n".join(verdict))
print(Y.pivot(index="year", columns="variant", values="R/trade").round(3))
