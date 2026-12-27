"""Independent audit of the LEVELS book up to 2025-06-30 (spec: gold_ai/plans/LEVELS_AUDIT_SPEC.md).

A: re-simulates every book trade from the written rules with our own bars, news and code (nothing imported from TRIAD).
B: daily statistics (zero days included), periods, years, gold correlation, buy/sell.
C: deflated Sharpe ratio for N in {15, 50, 100, 300, 1000} with V[SR] = 1/(T-1) under the null.
Run: python -m gold_ai.experiments.levels_audit -> gold_ai/reports/levels_audit.txt, .json
"""
from __future__ import annotations

import contextlib
import io
import json
import time

import numpy as np
import pandas as pd
from scipy import stats

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import NEWS_PATH, PKG, REPORTS
from .common import decisions
from .e2_metrics import block_boot_ci

SPEC = PKG / "plans" / "LEVELS_AUDIT_SPEC.md"
BOOK = PKG.parent / "research" / "trials" / "out" / "t12_engine_trades.parquet"
START, CUT = pd.Timestamp("2019-01-01"), pd.Timestamp("2025-06-30")
K_ATR, N_ATR = 1.5, 24
SPREAD_ADD, MIN_SPREAD, SLIP_MKT, SLIP_STOP, COMM = 0.05, 0.08, 0.02, 0.05, 0.07
NS = (15, 50, 100, 300, 1000)
PERIODS = {"2019-2023": ("2019-01-01", "2023-12-31"), "2024-2025H1": ("2024-01-01", "2025-06-30"),
           "ALL": ("2019-01-01", "2025-06-30")}


def atr_h1(b: pd.DataFrame) -> pd.Series:
    """Wilder ATR(24) of completed H1 bars, usable from the open of the next hour (stamped on M1 open times)."""
    h = b[["open", "high", "low", "close"]].resample("1h", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = h["close"].shift()
    tr = np.maximum(h["high"] - h["low"], np.maximum((h["high"] - pc).abs(), (h["low"] - pc).abs()))
    a = tr.ewm(alpha=1 / N_ATR, adjust=False, min_periods=N_ATR).mean()
    a.index = a.index + pd.Timedelta(hours=1)
    return a.reindex(b.index, method="ffill")


def simulate(book: pd.DataFrame, b: pd.DataFrame, news: pd.DataFrame, cost: bool = True) -> pd.DataFrame:
    t = b.index
    o, h, l, c = (b[x].to_numpy(np.float64) for x in ("open", "high", "low", "close"))
    spr = np.maximum(b["spread"].to_numpy(np.float64) * 0.01 + SPREAD_ADD, MIN_SPREAD) if cost else np.zeros(len(b))
    sm, ss, cm = (SLIP_MKT, SLIP_STOP, COMM) if cost else (0.0, 0.0, 0.0)
    atr = atr_h1(b).to_numpy()
    ev = np.sort(news.loc[(news.currency == "USD") & (news.importance >= 3), "time"].unique())
    ev = pd.DatetimeIndex(ev).tz_convert("UTC")
    out = []
    for r in book.itertuples():
        ei = t.searchsorted(r.entry_time)
        if ei >= len(t) or t[ei] != r.entry_time or t[ei - 1] != r.entry_time - pd.Timedelta(minutes=1):
            out.append({"ok": False})
            continue
        s = int(r.side)
        dist = K_ATR * atr[ei - 1]
        fill = o[ei] + spr[ei] + sm if s > 0 else o[ei] - sm
        sl = fill - s * dist
        day_end = (pd.Timestamp(r.day) + pd.Timedelta(hours=17) - pd.Timedelta(minutes=5)).tz_localize(
            "America/New_York").tz_convert("UTC")
        j = ev.searchsorted(r.entry_time, side="right")
        force = min(day_end, ev[j] - pd.Timedelta(minutes=5)) if j < len(ev) else day_end
        fi = t.searchsorted(force)
        xi, xpx, why = None, None, None
        i = ei
        while i < len(t):
            first = i == ei
            if not first and i >= fi:
                xi, why = i, "time"
                xpx = o[i] - sm if s > 0 else o[i] + spr[i] + sm
                break
            adverse = l[i] if s > 0 else h[i] + spr[i]
            open_px = o[i] if s > 0 else o[i] + spr[i]
            if not first and s * (open_px - sl) <= 0:
                xi, why, xpx = i, "stop_gap", open_px - s * ss
                break
            if s * (adverse - sl) <= 0:
                xi, why, xpx = i, "stop", sl - s * ss
                break
            i += 1
        if xi is None:
            out.append({"ok": False})
            continue
        out.append({"ok": True, "exit_time": t[xi], "why": why, "dist": dist,
                    "r": (s * (xpx - fill) - cm) / dist})
    return pd.DataFrame(out, index=book.index)


def daily(book: pd.DataFrame, col: str, days: pd.DatetimeIndex) -> pd.Series:
    d = (book[col] * book["w"]).groupby(pd.to_datetime(book["day"])).sum()
    return d.reindex(days, fill_value=0.0)


def dsr_null(d: np.ndarray, n: int) -> float:
    T = len(d)
    sr = d.mean() / d.std(ddof=1)
    v = 1.0 / (T - 1)
    gam = 0.5772156649
    sr0 = np.sqrt(v) * ((1 - gam) * stats.norm.ppf(1 - 1 / n) + gam * stats.norm.ppf(1 - 1 / (n * np.e)))
    sk, ku = stats.skew(d), stats.kurtosis(d, fisher=False)
    z = (sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return float(stats.norm.cdf(z))


def max_n(d: np.ndarray) -> int:
    lo, hi = 2, 10 ** 9
    if dsr_null(d, lo) < 0.95:
        return 1
    while hi - lo > 1:
        mid = int(np.sqrt(lo * hi)) if hi > 100 * lo else (lo + hi) // 2
        lo, hi = (mid, hi) if dsr_null(d, mid) >= 0.95 else (lo, mid)
    return lo


def period_stats(book: pd.DataFrame, col: str, days: pd.DatetimeIndex, gold: pd.Series) -> dict:
    d = daily(book, col, days)
    eq = d.cumsum()
    under = (eq < eq.cummax()).astype(int)
    runs = under.groupby((under == 0).cumsum()).sum()
    k = 10
    top = d.sort_values(ascending=False).iloc[:k].sum()
    m = d.groupby(d.index.to_period("M")).sum()
    return {"trades": int(len(book)), "R_per_risk": float((book[col] * book.w).sum() / book.w.sum()),
            "flat_mean_r": float(book[col].mean()), "total_R": float(d.sum()),
            "sharpe": float(d.mean() / d.std(ddof=1) * np.sqrt(252)), "ci95_day": block_boot_ci(d.to_numpy()),
            "top10_days_share": float(top / d.sum()) if d.sum() > 0 else np.nan,
            "max_underwater_days": int(runs.max()), "max_dd_R": float((eq - eq.cummax()).min()),
            "pos_months%": float((m > 0).mean() * 100), "corr_gold": float(d.corr(gold.reindex(days))),
            "buy_n": int((book.side > 0).sum()), "buy_R_per_risk": float(
                (book.loc[book.side > 0, col] * book.loc[book.side > 0, "w"]).sum() / book.loc[book.side > 0, "w"].sum()),
            "sell_n": int((book.side < 0).sum()), "sell_R_per_risk": float(
                (book.loc[book.side < 0, col] * book.loc[book.side < 0, "w"]).sum() / book.loc[book.side < 0, "w"].sum()),
            "dsr": {n: dsr_null(d.to_numpy(), n) for n in NS}, "max_N_dsr95": max_n(d.to_numpy())}


def main() -> None:
    t0 = time.time()
    spec_sha = verify(SPEC)
    log_run("LEVELS_AUDIT", "started", spec=spec_sha[:12], commit=git_commit())
    book = pd.read_parquet(BOOK)
    book = book[(book.src == "P1")].copy()
    book["day"] = pd.to_datetime(book["day"])
    n_all = len(book)
    book = book[(book.day >= START) & (book.day <= CUT)].reset_index(drop=True)
    b = prepare_bars(load_m1())
    news = pd.read_parquet(NEWS_PATH)
    g = decisions()
    alld = pd.DatetimeIndex(np.sort(pd.to_datetime(g["tday"]).unique()))
    gold = b.groupby("tday").apply(lambda x: x["close"].iloc[-1] - x["open"].iloc[0])
    gold.index = pd.to_datetime(gold.index)

    sim = simulate(book, b, news, cost=True)
    gro = simulate(book, b, news, cost=False)
    book["ok"] = sim["ok"].astype(bool)
    book["r_ours"], book["exit_ours"], book["why"] = sim["r"], sim["exit_time"], sim["why"]
    book["r_gross_ours"] = gro["r"]
    ok = book["ok"]
    same_exit = (book.loc[ok, "exit_ours"] == book.loc[ok, "exit_time"])
    dr = (book.loc[ok, "r_ours"] - book.loc[ok, "r"]).abs()
    wt_book = float((book.loc[ok, "r"] * book.loc[ok, "w"]).sum())
    wt_ours = float((book.loc[ok, "r_ours"] * book.loc[ok, "w"]).sum())
    yr = book[ok].assign(year=book.loc[ok, "day"].dt.year).groupby("year").apply(
        lambda x: pd.Series({"book": (x.r * x.w).sum(), "ours": (x.r_ours * x.w).sum()}))
    yr["diff"] = yr["ours"] - yr["book"]
    A = {"trades": int(len(book)), "simulated": int(ok.sum()), "same_exit_share": float(same_exit.mean()),
         "abs_dr_median": float(dr.median()), "abs_dr_p90": float(dr.quantile(0.9)), "share_abs_dr_lt_0.02": float((dr < 0.02).mean()),
         "weighted_R_book": wt_book, "weighted_R_ours": wt_ours, "rel_diff": float((wt_ours - wt_book) / abs(wt_book)),
         "max_year_abs_diff": float(yr["diff"].abs().max())}
    A["confirmed"] = bool(A["same_exit_share"] >= 0.95 and abs(A["rel_diff"]) <= 0.03 and A["max_year_abs_diff"] <= 5
                          and ok.mean() > 0.99)
    days_in = {k: alld[(alld >= a) & (alld <= z)] for k, (a, z) in PERIODS.items()}
    unmatched = int((~book.day.isin(alld)).sum())
    B = {}
    for col in ("r", "r_ours", "r_gross_ours"):
        bb = book if col == "r" else book[ok]
        B[col] = {k: period_stats(bb[(bb.day >= pd.Timestamp(a)) & (bb.day <= pd.Timestamp(z))], col, days_in[k], gold)
                  for k, (a, z) in PERIODS.items()}
    yb = {}
    for y in range(2019, 2026):
        dy = alld[alld.year == y]
        dy = dy[dy <= CUT]
        x = book[book.day.dt.year == y]
        d = daily(x, "r", dy)
        yb[y] = {"trades": len(x), "total_R": round(float(d.sum()), 2), "sharpe": round(float(d.mean() / d.std() * np.sqrt(252)), 3),
                 "R_per_risk": round(float((x.r * x.w).sum() / x.w.sum()), 4)}
    full = B["r"]["ALL"]
    reading = {"book_arithmetic_confirmed": A["confirmed"],
               "edge_strong_to_2025_06": bool(full["ci95_day"][0] > 0 and full["dsr"][100] >= 0.95),
               "edge_stable_both_periods": bool(all(B["r"][k]["ci95_day"][0] > 0 for k in ("2019-2023", "2024-2025H1")))}

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        pd.set_option("display.width", 220)
        print(f"LEVELS audit (descriptive). spec sha {spec_sha[:12]}, commit {git_commit()[:12]}. Book P1 rows {n_all}, "
              f"in 2019-01..2025-06-30: {len(book)}; book days not in our calendar: {unmatched}")
        print("\n=== A. independent re-simulation ===")
        for k, v in A.items():
            print(f"  {k}: {v}")
        print("  exit reasons (ours):", book.loc[ok, "why"].value_counts().to_dict())
        print("  by year (weighted R):")
        print(yr.round(2).to_string())
        mism = book[ok & (book.exit_ours != book.exit_time)]
        if len(mism):
            dtm = (mism.exit_ours - mism.exit_time).dt.total_seconds() / 60
            print(f"  exit mismatches: {len(mism)}; minutes (ours - book) quantiles: "
                  f"{dtm.quantile([0, .1, .5, .9, 1]).round(1).to_dict()}; by year {mism.day.dt.year.value_counts().sort_index().to_dict()}")
        print("\n=== B. statistics (daily weighted R, zero days included) ===")
        for col, lab in (("r", "book"), ("r_ours", "our re-simulation"), ("r_gross_ours", "our re-simulation, no costs")):
            print(f"\n--- {lab} ---")
            rows = {k: {kk: vv for kk, vv in v.items() if kk != "dsr"} for k, v in B[col].items()}
            print(pd.DataFrame(rows).T.to_string())
        print("\n  book by year:")
        print(pd.DataFrame(yb).T.to_string())
        print("\n=== C. deflated Sharpe (V[SR] = 1/(T-1) under the null) ===")
        print(pd.DataFrame({k: {**{f"N={n}": round(v["dsr"][n], 4) for n in NS}, "max N with DSR>=0.95": v["max_N_dsr95"]}
                            for k, v in B["r"].items()}).T.to_string())
        print(f"\nREADING (spec section 5): {reading}")
        print(f"seconds={time.time() - t0:.0f}")
    text = buf.getvalue()
    (REPORTS / "levels_audit.txt").write_text(text, encoding="utf-8")
    (REPORTS / "levels_audit.json").write_text(json.dumps({"spec_sha256": spec_sha, "commit": git_commit(), "A": A, "B": B,
                                                           "years": yb, "reading": reading}, indent=2, default=str),
                                               encoding="utf-8")
    log_run("LEVELS_AUDIT", "ok", spec=spec_sha[:12], **reading)
    print(text)


if __name__ == "__main__":
    main()
