"""DAY_REGIME_PLAN.md (frozen): can something known at the start of the trading day predict the big days of the book?
Predictors from completed trading days (tday, starts 17:00 NY) before day t, the 18:00 reopen gap, and book R up to t-2.
One sizing rule chosen on 2019-01..2025-06 (trailing 250-day terciles -> 0.5 / 1 / 1.5). TEST and FORWARD = information."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import REPORTS
from .cand_lab import load
from .fwd_run import book5_daily, ref_daily, ref_no_ttrend_daily
from .unified_scorecard import END, trades

PRED = ["rv_ratio", "range1", "trend20", "ret1", "vol_pct", "gap", "book5d", "book1"]
CHOOSE = ("2019-01-01", "2025-06-30"); HALVES = [("2019-01-01", "2021-12-31"), ("2022-01-01", "2025-06-30")]
TEST = ("2025-07-01", "2026-11-05")


def daily_bars(b: pd.DataFrame) -> pd.DataFrame:
    g = b.groupby("tday")
    d = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()})
    d.index = pd.to_datetime(d.index)
    return d[d.index.dayofweek < 5]


def predictors(b: pd.DataFrame, book: pd.Series, days: pd.DatetimeIndex) -> pd.DataFrame:
    d = daily_bars(b); rng = d["high"] - d["low"]; ar20 = rng.rolling(20).mean()
    P = pd.DataFrame(index=d.index)
    # values of completed day t-1, used for day t (shift 1)
    P["rv_ratio"] = (rng.rolling(5).mean() / ar20).shift(1)
    P["range1"] = (rng / ar20).shift(1)
    P["trend20"] = ((d["close"] - d["close"].shift(20)).abs() / ar20).shift(1)
    P["ret1"] = ((d["close"] - d["close"].shift(1)).abs() / ar20).shift(1)
    P["vol_pct"] = ar20.rolling(250).rank(pct=True).shift(1)
    P["gap"] = (d["open"] - d["close"].shift(1)).abs() / ar20.shift(1)      # 18:00 reopen, known before any entry
    P = P.reindex(days)
    bk = book.reindex(days, fill_value=0.0)
    P["book5d"] = bk.shift(2).rolling(5).sum()
    P["book1"] = bk.shift(2)
    P["dow"] = days.dayofweek
    return P


def spear(x: pd.Series, y: pd.Series) -> float:
    m = x.notna() & y.notna()
    return x[m].rank().corr(y[m].rank())


def sized(x: pd.Series, p: pd.Series, sign: float) -> tuple[pd.Series, pd.Series]:
    r = p.rolling(250, min_periods=250).rank(pct=True)
    r = r if sign > 0 else 1 - r
    s = pd.Series(1.0, index=p.index).where(r.isna(), np.where(r > 2 / 3, 1.5, np.where(r <= 1 / 3, 0.5, 1.0)))
    return x * s, s


def card(x: pd.Series) -> dict:
    vol = x.std() * np.sqrt(252); eq = x.cumsum(); dd = (eq - eq.cummax()).min(); mo = x.groupby(x.index.to_period("M")).sum()
    return {"Sharpe": x.mean() / x.std() * np.sqrt(252), "total": x.sum(), "maxDD": dd, "maxDD/vol": dd / vol,
            "worst month": mo.min(), "losing months": f"{int((mo < 0).sum())}/{len(mo)}",
            "best10%": 100 * x.nlargest(10).sum() / x.sum() if x.sum() > 0 else np.nan}


def win(s, a, z):
    return s[(s.index >= a) & (s.index <= z)]


def main() -> None:
    b = load(); T = trades(b); days = pd.bdate_range("2018-01-01", END)
    books = {"REF": ref_daily(T, days), "BOOK5": book5_daily(T, days), "REF-TT": ref_no_ttrend_daily(T, days)}
    ref = books["REF"]; P = predictors(b, ref, days)
    L = ["DAY_REGIME (plan DAY_REGIME_PLAN.md): predictors known at the start of the day vs the book's day R", ""]
    # 1. correlations
    rows = []
    for w, (a, z) in {"CHOOSE": CHOOSE, "H1 2019-21": HALVES[0], "H2 2022-25H1": HALVES[1], "TEST": TEST}.items():
        y = win(ref, a, z); big = (y >= y.quantile(0.9)).astype(float)
        for p in PRED + ["dow"]:
            x = win(P[p], a, z)
            rows.append({"window": w, "pred": p, "rho R": spear(x, y), "rho |R|": spear(x, y.abs()), "rho big": spear(x, big)})
    C = pd.DataFrame(rows); C.to_csv(REPORTS / "day_regime_corr.csv", index=False)
    L += ["Spearman with REF day R (rho R), |R| and big day (top 10%):", C.pivot(index="pred", columns="window", values="rho R").round(3).to_string(),
          "", "rho |R|:", C.pivot(index="pred", columns="window", values="rho |R|").round(3).to_string(),
          "", "rho big:", C.pivot(index="pred", columns="window", values="rho big").round(3).to_string()]
    # 2. quintiles
    Q = []
    for p in PRED:
        for w, (a, z) in {"CHOOSE": CHOOSE, "TEST": TEST}.items():
            x = win(P[p], a, z); y = win(ref, a, z); m = x.notna()
            q = pd.qcut(x[m].rank(method="first"), 5, labels=[1, 2, 3, 4, 5])
            Q.append({"pred": p, "window": w, **{f"Q{k}": v for k, v in y[m].groupby(q, observed=True).mean().items()}})
    Q = pd.DataFrame(Q); Q.to_csv(REPORTS / "day_regime_quintiles.csv", index=False)
    L += ["", "mean REF day R by predictor quintile (Q1 low .. Q5 high):", Q.round(2).to_string(index=False)]
    # 3. the rule
    ch = C[C["window"] == "CHOOSE"].set_index("pred")["rho R"]
    h1 = C[C["window"] == "H1 2019-21"].set_index("pred")["rho R"]; h2 = C[C["window"] == "H2 2022-25H1"].set_index("pred")["rho R"]
    ok = [p for p in PRED if np.sign(h1[p]) == np.sign(h2[p]) and abs(h1[p]) >= 0.03 and abs(h2[p]) >= 0.03]
    L += ["", f"eligible (same sign both halves, |rho| >= 0.03 each): {ok}"]
    if not ok:
        L += ["no predictor qualifies -> no rule; the idea is closed (plan)."]
    else:
        p = max(ok, key=lambda k: abs(ch[k])); sg = np.sign(ch[p])
        L += [f"chosen: {p} (rho {ch[p]:+.3f} on CHOOSE)"]
        R = []
        for n, x in books.items():
            xs, s = sized(x, P[p], sg)
            for w, (a, z) in {"CHOOSE": CHOOSE, "TEST": TEST}.items():
                R.append({"book": n, "window": w, "arm": "base", **card(win(x, a, z))})
                R.append({"book": n, "window": w, "arm": f"sized by {p}", **card(win(xs, a, z))})
        R = pd.DataFrame(R)
        base = R[(R.book == "REF") & (R.arm == "base")].set_index("window"); sz = R[(R.book == "REF") & (R.arm != "base")].set_index("window")
        c1 = sz.loc["CHOOSE", "Sharpe"] >= base.loc["CHOOSE", "Sharpe"] + 0.10
        c2 = sz.loc["TEST", "Sharpe"] >= base.loc["TEST", "Sharpe"] - 0.10
        c3 = sz.loc["TEST", "maxDD/vol"] >= base.loc["TEST", "maxDD/vol"] - 0.05
        # FORWARD (information): history + the runners' new trades, bars incl. the opened FORWARD file
        from .fwd_data import load_bars
        bf = load_bars(forward_key="OPEN-FORWARD", purpose="DAY_REGIME information (FORWARD already opened 2026-12-16)")
        N = pd.read_parquet("D:/forward_sandbox/runs/forward/ref_new_trades.parquet"); hist = pd.Timestamp("2026-11-05"); end = pd.Timestamp("2026-12-11")
        TF = {k: pd.concat([d[d["t"] <= hist][["t", "r"]], N[(N["engine"] == k) & (N["t"] > hist) & (N["t"] <= end)][["t", "r"]]]) for k, d in T.items()}
        dF = pd.bdate_range("2018-01-01", end); W = pd.bdate_range("2026-11-06", end)
        bF = {"REF": ref_daily(TF, dF), "BOOK5": book5_daily(TF, dF), "REF-TT": ref_no_ttrend_daily(TF, dF)}
        PF = predictors(bf, bF["REF"], dF)
        for n, x in bF.items():
            xs, s = sized(x, PF[p], sg)
            R = pd.concat([R, pd.DataFrame([{"book": n, "window": "FORWARD", "arm": "base", **card(x.reindex(W))},
                                            {"book": n, "window": "FORWARD", "arm": f"sized by {p}", **card(xs.reindex(W))}])])
            if n == "REF":
                fsz = s.reindex(W)
        R.to_csv(REPORTS / "day_regime_rule.csv", index=False)
        L += ["", R.round(3).to_string(index=False), "",
              f"FORWARD sizes (REF): mean {fsz.mean():.2f}, 1.5 on {int((fsz == 1.5).sum())} days, 0.5 on {int((fsz == 0.5).sum())} days",
              "", f"decision: CHOOSE +0.10 {'OK' if c1 else 'FAIL'}; TEST not below -0.10 {'OK' if c2 else 'FAIL'}; "
                  f"TEST maxDD/vol not worse by > 0.05 {'OK' if c3 else 'FAIL'} -> {'USEFUL (register as follow-up)' if c1 and c2 and c3 else 'NOT USEFUL (closed)'}"]
    txt = "\n".join(L); print(txt); (REPORTS / "day_regime.txt").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
