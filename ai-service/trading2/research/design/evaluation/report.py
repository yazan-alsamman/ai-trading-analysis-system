"""Standard strategy report: tables, bootstrap, calibration, gates.

Skeleton for the evaluation design (research/design/evaluation/DESIGN.md).
Input is a trade list (from the engine, the portfolio simulator, or the
independent candidate labeler) with at least: entry_time, exit_time, r.
Optional columns used when present: p_win, selected, setup, side, grade,
news_day, vol_regime, reason, pnl_usd.

Wins/losses follow research/engine/metrics.py: win r > +0.05, break-even
|r| <= 0.05, loss r < -0.05; net>0% is shown next to it.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

BE_BAND = 0.05
SESSIONS = [(1, 8, "asia"), (8, 15, "london"), (15, 18, "ny_overlap"), (18, 23, "ny_late")]


# ---------------------------------------------------------------- per trade
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson (1927) score interval for a proportion."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def _dd_and_tuw(times: np.ndarray, r: np.ndarray) -> tuple[float, float]:
    """Max drawdown of cumulative R and the longest time under water (days)."""
    cum = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    dd = cum - peak
    longest, start = 0.0, None
    t = pd.to_datetime(times)
    for i in range(len(r)):
        if dd[i] < 0 and start is None:
            start = t[i - 1] if i > 0 else t[i]
        elif dd[i] >= 0 and start is not None:
            longest = max(longest, (t[i] - start) / pd.Timedelta(days=1))
            start = None
    if start is not None:
        longest = max(longest, (t[-1] - start) / pd.Timedelta(days=1))
    return float(dd.min()) if len(dd) else 0.0, longest


def longest_loss_streak(r: np.ndarray) -> int:
    """Consecutive losses; break-even trades neither extend nor break a streak."""
    streak = best = 0
    for x in r:
        if x < -BE_BAND:
            streak += 1
            best = max(best, streak)
        elif x > BE_BAND:
            streak = 0
    return best


def trade_stats(tr: pd.DataFrame) -> dict:
    if tr.empty:
        return {"n": 0}
    tr = tr.sort_values("exit_time", kind="stable")
    r = tr["r"].to_numpy(float)
    n = len(r)
    wins, losses = r[r > BE_BAND], r[r < -BE_BAND]
    lo, hi = wilson(len(wins), n)
    aw = wins.mean() if len(wins) else 0.0
    al = losses.mean() if len(losses) else 0.0
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    dd, tuw = _dd_and_tuw(tr["exit_time"].to_numpy(), r)
    return {
        "n": n, "win%": 100 * len(wins) / n, "win%_lo": 100 * lo, "win%_hi": 100 * hi,
        "be%": 100 * np.mean(np.abs(r) <= BE_BAND), "loss%": 100 * len(losses) / n, "net>0%": 100 * np.mean(r > 0),
        "avg_win_r": aw, "avg_loss_r": al, "payoff": aw / -al if al < 0 else np.inf,
        "be_win%": 100 * -al / (aw - al) if (aw - al) > 0 else np.nan,   # win% needed for exp = 0 at this payoff
        "exp_r": r.mean(), "exp_r_se": r.std(ddof=1) / math.sqrt(n) if n > 1 else np.nan,
        "pf": pos / neg if neg > 0 else np.inf, "total_r": r.sum(), "max_dd_r": dd,
        "max_loss_streak": longest_loss_streak(r), "max_tuw_days": tuw,
    }


# ---------------------------------------------------------------- per day
def daily_frame(tr: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per trading day (zero-trade days included): trades entered that day, R closed that day."""
    days = pd.DatetimeIndex(days).normalize().unique()
    n = tr.groupby(tr["entry_time"].dt.normalize()).size() if len(tr) else pd.Series(dtype=float)
    r = tr.groupby(tr["exit_time"].dt.normalize())["r"].sum() if len(tr) else pd.Series(dtype=float)
    return pd.DataFrame({"trades": n.reindex(days).fillna(0).astype(int), "r": r.reindex(days).fillna(0.0)})


def daily_stats(tr: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    d = daily_frame(tr, days)
    k = d["trades"]
    active = d[k > 0]["r"]
    cum = d["r"].cumsum()
    dd = (cum - np.maximum.accumulate(np.r_[0.0, cum.to_numpy()])[1:]).min()
    return {
        "days": len(d), "zero_trade_days%": 100 * np.mean(k == 0), "trades/day": k.mean(),
        "tpd_p10": k.quantile(0.10), "tpd_p50": k.median(), "tpd_p90": k.quantile(0.90), "tpd_max": k.max(),
        "pos_days%": 100 * np.mean(active > 0) if len(active) else np.nan,
        "day_r_mean": d["r"].mean(), "day_r_std": d["r"].std(ddof=1),
        "day_sharpe_ann": d["r"].mean() / d["r"].std(ddof=1) * math.sqrt(252) if d["r"].std(ddof=1) > 0 else np.nan,
        "worst_day_r": d["r"].min(), "max_dd_r_daily": dd,
    }


def intraday_icc(win: np.ndarray, day: np.ndarray) -> dict:
    """One-way ANOVA intraclass correlation of a 0/1 outcome within days, and the
    design effect 1 + (m - 1) * ICC (m = mean trades per day): how much the
    trade-level standard error understates the true one."""
    df = pd.DataFrame({"y": win.astype(float), "g": day})
    g = df.groupby("g")["y"]
    k, n = g.ngroups, len(df)
    m0 = (n - (g.size() ** 2).sum() / n) / (k - 1)
    msb = (g.size() * (g.mean() - df["y"].mean()) ** 2).sum() / (k - 1)
    msw = ((df["y"] - g.transform("mean")) ** 2).sum() / (n - k)
    icc = (msb - msw) / (msb + (m0 - 1) * msw)
    return {"icc": icc, "m": n / k, "design_effect": 1 + (n / k - 1) * icc}


# ---------------------------------------------------------------- threshold & calibration
def threshold_curve(c: pd.DataFrame, thresholds, days: pd.DatetimeIndex) -> pd.DataFrame:
    """c: every candidate with p_win, r (independent label), entry_time. One row per threshold."""
    rows = []
    nd = len(pd.DatetimeIndex(days).normalize().unique())
    for th in thresholds:
        s = c[c["p_win"] >= th]
        st = trade_stats(s) if len(s) else {"n": 0}
        per_day = s.groupby(s["entry_time"].dt.normalize()).size() if len(s) else pd.Series(dtype=int)
        rows.append({"threshold": th, "coverage%": 100 * len(s) / max(len(c), 1), "trades/day": len(s) / nd,
                     "zero_days%": 100 * (1 - len(per_day) / nd), "win%": st.get("win%"),
                     "exp_r": st.get("exp_r"), "pf": st.get("pf"), "n": len(s)})
    return pd.DataFrame(rows)


def calibration(p: np.ndarray, y: np.ndarray, n_bins: int = 10) -> tuple[pd.DataFrame, dict]:
    """Reliability table (quantile bins), Brier, Brier skill vs base rate, ECE
    (Guo et al. 2017, equal-mass bins here) and the Cox (1958) calibration
    slope/intercept (logit(y) ~ a + b logit(p); perfect = 0, 1)."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    bins = pd.qcut(p, n_bins, labels=False, duplicates="drop")
    t = pd.DataFrame({"p": p, "y": y, "b": bins}).groupby("b").agg(p_mean=("p", "mean"), y_rate=("y", "mean"),
                                                                   n=("y", "size"))
    brier = np.mean((p - y) ** 2)
    base = y.mean()
    ref = np.mean((base - y) ** 2)
    ece = float((t["n"] * (t["p_mean"] - t["y_rate"]).abs()).sum() / len(p))
    lp = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    a, b = _logit_fit(lp, y)
    return t, {"n": len(p), "base_rate": base, "brier": brier, "brier_skill": 1 - brier / ref if ref > 0 else np.nan,
               "ece": ece, "cal_intercept": a, "cal_slope": b}


def _logit_fit(x: np.ndarray, y: np.ndarray, iters: int = 50) -> tuple[float, float]:
    """Unpenalized 1-feature logistic regression by Newton steps."""
    X = np.column_stack([np.ones_like(x), x])
    w = np.zeros(2)
    for _ in range(iters):
        q = 1 / (1 + np.exp(-X @ w))
        g = X.T @ (y - q)
        H = X.T @ (X * (q * (1 - q))[:, None]) + 1e-9 * np.eye(2)
        step = np.linalg.solve(H, g)
        w += step
        if np.abs(step).max() < 1e-10:
            break
    return float(w[0]), float(w[1])


# ---------------------------------------------------------------- bootstrap
def day_block_bootstrap(tr: pd.DataFrame, days: pd.DatetimeIndex, n_boot: int = 1000, mean_block: float = 5.0,
                        seed: int = 0, risk_pct: float = 1.0) -> pd.DataFrame:
    """Stationary bootstrap (Politis & Romano 1994) over trading days, zero-trade
    days included, trades kept in their day and their order. Returns percentiles
    of exp_r, win%, pf, max_dd_r, the longest loss streak and the compounded max
    drawdown in % at risk_pct per 1R (no lot rounding; the exact figure comes
    from the portfolio simulator)."""
    days = pd.DatetimeIndex(days).normalize().unique().sort_values()
    tr = tr.sort_values("exit_time", kind="stable")
    by_day = {d: g["r"].to_numpy(float) for d, g in tr.groupby(tr["exit_time"].dt.normalize())}
    seq = [by_day.get(d, np.empty(0)) for d in days]
    nd = len(seq)
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n_boot):
        idx, i = [], int(rng.integers(nd))
        while len(idx) < nd:
            idx.append(i)
            i = int(rng.integers(nd)) if rng.random() < 1 / mean_block else (i + 1) % nd
        r = np.concatenate([seq[j] for j in idx]) if nd else np.empty(0)
        if len(r) == 0:
            continue
        cum = np.cumsum(r)
        dd = (cum - np.maximum.accumulate(np.r_[0.0, cum])[1:]).min()
        eq = np.cumprod(1 + r * risk_pct / 100)
        dd_pct = 100 * (eq / np.maximum.accumulate(np.r_[1.0, eq])[1:] - 1).min()
        pos, neg = r[r > 0].sum(), -r[r < 0].sum()
        out.append({"exp_r": r.mean(), "win%": 100 * np.mean(r > BE_BAND), "pf": pos / neg if neg > 0 else np.inf,
                    "max_dd_r": dd, "max_dd_%": dd_pct, "max_loss_streak": longest_loss_streak(r)})
    b = pd.DataFrame(out)
    return b.quantile([0.01, 0.05, 0.5, 0.95, 0.99]).T


# ---------------------------------------------------------------- live monitoring
def cusum(r: np.ndarray, mu_good: float, mu_bad: float = 0.0) -> np.ndarray:
    """Page (1954) one-sided CUSUM for a fall of the mean R from mu_good to mu_bad."""
    k = (mu_good + mu_bad) / 2
    s, out = 0.0, np.empty(len(r))
    for i, x in enumerate(r):
        s = max(0.0, s + (k - x))
        out[i] = s
    return out


def cusum_threshold(r_ref: np.ndarray, mu_good: float, mu_bad: float = 0.0, horizon: int = 500,
                    false_alarm: float = 0.05, n_sim: int = 2000, seed: int = 0) -> float:
    """Alarm level h so that a strategy that still behaves like r_ref (resampled)
    raises a false alarm within `horizon` trades with probability `false_alarm`."""
    rng = np.random.default_rng(seed)
    peaks = [cusum(rng.choice(r_ref, horizon), mu_good, mu_bad).max() for _ in range(n_sim)]
    return float(np.quantile(peaks, 1 - false_alarm))


# ---------------------------------------------------------------- gates
RESEARCH_GATES = [
    # (name, period/set, metric, op, value)
    ("SPEC12 expectancy", "VAL", "exp_r", ">=", 0.10),
    ("SPEC12 profit factor", "VAL", "pf", ">=", 1.30),
    ("SPEC12 sample size", "VAL", "n", ">=", 200),
    ("DEV acceptable: expectancy", "DEV", "exp_r", ">=", 0.05),
    ("DEV acceptable: profit factor", "DEV", "pf", ">=", 1.15),
    ("Win rate above break-even win rate", "VAL", "win_margin_pp", ">=", 3.0),
    ("Bootstrap 5th pct of expectancy > 0", "DEV+VAL", "boot_exp_p05", ">", 0.0),
    ("Bootstrap 95th pct max DD (%) within 2/3 of MaxDrawdown", "DEV+VAL", "boot_dd_pct_p95", ">=", -10.0),
    ("Cost stress x1.5 spread + 3 pts slippage", "VAL", "stress_exp_r", ">=", 0.05),
    ("Positive years share", "DEV+VAL", "pos_years_share", ">=", 0.70),
    ("Calibration ECE (selected region)", "VAL", "ece", "<=", 0.03),
]


def check_gates(values: dict, gates=RESEARCH_GATES) -> pd.DataFrame:
    """values: {(set, metric): number}. Missing values fail (unknown is not a pass)."""
    ops = {">=": np.greater_equal, ">": np.greater, "<=": np.less_equal}
    rows = []
    for name, st, m, op, th in gates:
        v = values.get((st, m), np.nan)
        ok = bool(ops[op](v, th)) if v is not None and not pd.isna(v) else False
        rows.append({"gate": name, "set": st, "metric": m, "rule": f"{op} {th}", "value": v, "pass": ok})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- tables
def session_of(t: pd.Series) -> pd.Series:
    h = t.dt.hour
    out = pd.Series("other", index=t.index)
    for a, b, name in SESSIONS:
        out[(h >= a) & (h < b)] = name
    return out


def group_table(tr: pd.DataFrame, key) -> pd.DataFrame:
    cols = ["n", "win%", "be%", "net>0%", "payoff", "exp_r", "pf", "total_r", "max_dd_r", "max_loss_streak"]
    t = pd.DataFrame({k: trade_stats(g) for k, g in tr.groupby(key)}).T
    return t[[c for c in cols if c in t]].astype(float)


def stability_flags(tr: pd.DataFrame, key, min_share: float = 0.10) -> pd.DataFrame:
    """Acceptance band per group holding >= min_share of trades: exp_r >= 0 and
    win% within max(5 pp, 2 SE) of the overall win%."""
    allw = trade_stats(tr)["win%"]
    t = group_table(tr, key)
    share = t["n"] / t["n"].sum()
    se = 100 * np.sqrt((allw / 100) * (1 - allw / 100) / t["n"])
    band = np.maximum(5.0, 2 * se)
    t["share"] = share
    t["ok"] = (share < min_share) | ((t["exp_r"] >= 0) & ((t["win%"] - allw).abs() <= band))
    return t


def standard_report(tr: pd.DataFrame, days: pd.DatetimeIndex, title: str, cands: pd.DataFrame | None = None,
                    n_boot: int = 500, risk_pct: float = 1.0) -> str:
    """Markdown report with the standard tables (see DESIGN.md section 1.8)."""
    tr = tr.copy()
    out = [f"# {title}", ""]
    head = pd.Series(trade_stats(tr)).to_frame("value")
    out += ["## 1. Per trade", head.round(3).to_markdown(), ""]
    out += ["## 2. Per day (zero-trade days included)", pd.Series(daily_stats(tr, days)).to_frame("value")
            .round(3).to_markdown(), ""]
    tr["year"] = tr["entry_time"].dt.year
    tr["session"] = session_of(tr["entry_time"])
    out += ["## 3. Stability", "### by year", stability_flags(tr, "year").round(3).to_markdown(), ""]
    for key in ("session", "setup", "side", "grade", "vol_regime", "news_day"):
        if key in tr and tr[key].nunique() > 1:
            out += [f"### by {key}", stability_flags(tr, key).round(3).to_markdown(), ""]
    if "reason" in tr:
        out += ["### exit reasons (% of trades)", (tr["reason"].value_counts(normalize=True) * 100).round(1)
                .to_frame("%").to_markdown(), ""]
    out += [f"## 4. Day-block bootstrap ({n_boot} paths, mean block 5 days)",
            day_block_bootstrap(tr, days, n_boot=n_boot, risk_pct=risk_pct).round(3).to_markdown(), ""]
    if cands is not None and {"p_win", "r"} <= set(cands.columns):
        ths = np.round(np.quantile(cands["p_win"], [0, .5, .7, .8, .85, .9, .95]), 3)
        out += ["## 5. Threshold curve (independent labels, all candidates)",
                threshold_curve(cands, ths, days).round(3).to_markdown(index=False), ""]
        tab, cal = calibration(cands["p_win"].to_numpy(), (cands["r"] > BE_BAND).to_numpy())
        out += ["## 6. Calibration", pd.Series(cal).to_frame("value").round(4).to_markdown(), "",
                tab.round(3).to_markdown(), ""]
    return "\n".join(out)
