"""Statistics for the comparison experiment (controls prototype).

Unit of resampling = the trading DAY (server date of the decision bar). Trades of the
same day share the regime and often overlap in time, so they are not independent.
Days can also be serially dependent (vol clustering), so the default resampler is the
stationary bootstrap over days (Politis & Romano 1994) with mean block length 5 days
(one week); block = 1 gives the plain day-cluster bootstrap (Cameron, Gelbach & Miller 2008).

Main entry points
- day_table(df, days)                      per-day sums and counts of a trade table
- boot_diff(A, B_list, ...)                Delta = metric(A) - mean_r metric(B_r), CI and p
- signflip_test(A, B_list, ...)            paired randomization test, days as pairs
- boot_auc(y, p, day, ...)                 AUC with day-block CI
- fixed_coverage(df, per_day, ...)         select top-p candidates at a fixed trades/day
- spa_test(D, ...)                         Hansen (2005) SPA + White (2000) Reality Check
- deflated_sharpe(...)                     Bailey & Lopez de Prado (2014)
- bh(p), holm(p)                           FDR / FWER corrections
- n_days_needed, mde, max_configs          power and trial-budget helpers
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats as st

EULER_GAMMA = 0.5772156649015329


# ---------------------------------------------------------------- resampling
def stationary_indices(n: int, mean_block: float, rng: np.random.Generator) -> np.ndarray:
    """One stationary-bootstrap resample of 0..n-1 (circular wrap)."""
    if mean_block <= 1:
        return rng.integers(0, n, n)
    p = 1.0 / mean_block
    idx = np.empty(n, int)
    idx[0] = rng.integers(n)
    new = rng.random(n) < p
    starts = rng.integers(0, n, n)
    for i in range(1, n):
        idx[i] = starts[i] if new[i] else (idx[i - 1] + 1) % n
    return idx


def boot_index_matrix(n: int, n_boot: int, mean_block: float, seed: int) -> np.ndarray:
    """(n_boot, n) stationary-bootstrap resamples, vectorized (same law as stationary_indices)."""
    rng = np.random.default_rng(seed)
    if mean_block <= 1:
        return rng.integers(0, n, (n_boot, n))
    new = rng.random((n_boot, n)) < 1.0 / mean_block
    new[:, 0] = True
    starts = rng.integers(0, n, (n_boot, n))
    ar = np.broadcast_to(np.arange(n), (n_boot, n))
    last = np.maximum.accumulate(np.where(new, ar, 0), axis=1)       # position of the current block start
    return (np.take_along_axis(starts, last, 1) + ar - last) % n


# ---------------------------------------------------------------- per-day tables
def day_table(df: pd.DataFrame, days: pd.DatetimeIndex, value: str = "r", day_col: str = "day") -> np.ndarray:
    """(n_days, 2) array: [sum of value, count] per day on a COMMON day grid
    (days with no selected trade have 0, 0 and still count as a day)."""
    g = df.groupby(day_col)[value].agg(["sum", "count"]).reindex(days, fill_value=0)
    return g.to_numpy(float)


def _ratio(t: np.ndarray) -> float:
    return t[..., 0].sum(-1) / np.maximum(t[..., 1].sum(-1), 1e-12)


def boot_diff(A: np.ndarray, B_list: list[np.ndarray], n_boot: int = 2000, mean_block: float = 5.0,
              seed: int = 12345, alpha: float = 0.05) -> dict:
    """A, B_r: day tables (same day grid). Metric = trade-weighted mean (sum/count).
    Delta = mean(A) - average over replicates of mean(B_r). Same day resample for all arms
    (paired). p_one_sided tests H0: Delta <= 0 (shifted-bootstrap p-value)."""
    B = np.stack(B_list)                       # (R, n_days, 2)
    est = _ratio(A) - _ratio(B).mean()
    ix = boot_index_matrix(len(A), n_boot, mean_block, seed)
    a = _ratio(A[ix])                          # (n_boot,)
    b = np.stack([_ratio(Br[ix]) for Br in B]).mean(0)
    d = a - b
    lo, hi = np.quantile(d, [alpha / 2, 1 - alpha / 2])
    return {"delta": est, "se": d.std(ddof=1), "ci_lo": lo, "ci_hi": hi,
            "p_one_sided": float(np.mean(d - est >= est)), "mean_a": _ratio(A), "mean_b": float(_ratio(B).mean())}


def signflip_test(A: np.ndarray, B_list: list[np.ndarray], n_perm: int = 5000, seed: int = 999) -> dict:
    """Paired randomization test with days as pairs: under H0 (arm label irrelevant within
    a day) the day's A table and pooled-B table are exchangeable. One-sided p for Delta > 0."""
    Bm = np.stack(B_list).mean(0)
    obs = _ratio(A) - _ratio(Bm)
    rng = np.random.default_rng(seed)
    flips = rng.random((n_perm, len(A))) < 0.5
    sa = np.where(flips, Bm[:, 0], A[:, 0]).sum(1)
    na = np.where(flips, Bm[:, 1], A[:, 1]).sum(1)
    sb = np.where(flips, A[:, 0], Bm[:, 0]).sum(1)
    nb = np.where(flips, A[:, 1], Bm[:, 1]).sum(1)
    null = sa / np.maximum(na, 1e-12) - sb / np.maximum(nb, 1e-12)
    return {"delta": obs, "p_one_sided": float((1 + np.sum(null >= obs)) / (n_perm + 1))}


def boot_mean(A: np.ndarray, n_boot: int = 2000, mean_block: float = 5.0, seed: int = 7, alpha: float = 0.05) -> dict:
    ix = boot_index_matrix(len(A), n_boot, mean_block, seed)
    m = _ratio(A[ix])
    est = _ratio(A)
    return {"mean": est, "se": m.std(ddof=1), "ci_lo": np.quantile(m, alpha / 2), "ci_hi": np.quantile(m, 1 - alpha / 2),
            "p_gt0": float(np.mean(m - est >= est))}


def profit_factor(r: np.ndarray) -> float:
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    return pos / neg if neg > 0 else np.inf


def boot_auc(y: np.ndarray, p: np.ndarray, day: np.ndarray, n_boot: int = 500, mean_block: float = 5.0,
             seed: int = 3) -> dict:
    from sklearn.metrics import roc_auc_score
    days, inv = np.unique(day, return_inverse=True)
    order = np.argsort(inv, kind="stable")
    bounds = np.searchsorted(inv[order], np.arange(len(days) + 1))
    ix = boot_index_matrix(len(days), n_boot, mean_block, seed)
    out = []
    for row in ix:
        sel = np.concatenate([order[bounds[d]:bounds[d + 1]] for d in row])
        if len(np.unique(y[sel])) == 2:
            out.append(roc_auc_score(y[sel], p[sel]))
    out = np.array(out)
    return {"auc": roc_auc_score(y, p), "ci_lo": np.quantile(out, 0.025), "ci_hi": np.quantile(out, 0.975)}


# ---------------------------------------------------------------- selection
def fixed_coverage(df: pd.DataFrame, per_day: float = 5.5, score: str = "p_win", fold: str = "fold",
                   day_col: str = "day") -> pd.Series:
    """Boolean selection: inside each test fold, the top-`score` candidates so that the
    count equals per_day x (days in the fold). Uses only the score distribution of the
    fold (no labels): the ARM COMPARISON metric. The tradable metric instead uses a
    threshold fixed on training data (see PREREGISTRATION.md)."""
    sel = pd.Series(False, index=df.index)
    for _, g in df.groupby(fold):
        k = int(round(per_day * g[day_col].nunique()))
        k = min(k, len(g))
        top = g[score].rank(method="first", ascending=False) <= k
        sel.loc[g.index] = top
    return sel


# ---------------------------------------------------------------- data snooping
def spa_test(D: np.ndarray, n_boot: int = 2000, mean_block: float = 5.0, seed: int = 11) -> dict:
    """Hansen (2005) Superior Predictive Ability test and White (2000) Reality Check.
    D: (T, K) daily performance differentials d_kt = perf(model k) - perf(benchmark)
    (here: daily R of config k's system arm minus daily R of its matched-random arm).
    H0: max_k E[d_k] <= 0. Returns p-values: spa_c (consistent), spa_l, spa_u, rc (White)."""
    D = np.asarray(D, float)
    T, K = D.shape
    dbar = D.mean(0)
    ix = boot_index_matrix(T, n_boot, mean_block, seed)
    bm = np.stack([D[r].mean(0) for r in ix])            # (n_boot, K)
    omega = np.sqrt(T) * bm.std(0, ddof=1)
    omega = np.where(omega > 0, omega, 1e-12)
    t_spa = max(np.max(np.sqrt(T) * dbar / omega), 0.0)
    t_rc = np.max(np.sqrt(T) * dbar)
    thr = -np.sqrt(omega ** 2 / T * 2 * np.log(np.log(T)))
    # Hansen's recentering: Z* = d* - dbar + mu, mu_l = min(dbar, 0) (liberal),
    # mu_c = dbar * 1{dbar <= thr} (consistent), mu_u = 0 (conservative, = studentized RC)
    mu = {"l": np.minimum(dbar, 0), "c": dbar * (dbar <= thr), "u": np.zeros(K)}
    out = {"t_spa": t_spa, "best_k": int(np.argmax(dbar / omega)), "dbar": dbar}
    for k, m in mu.items():
        z = np.sqrt(T) * (bm - dbar + m) / omega
        out[f"spa_{k}"] = float(np.mean(np.maximum(z.max(1), 0) > t_spa))
    z_rc = np.sqrt(T) * (bm - dbar)
    out["rc"] = float(np.mean(z_rc.max(1) > t_rc))
    return out


def expected_max_sr(n_trials: int, var_sr: float) -> float:
    """E[max SR] of n_trials unskilled strategies (Bailey & Lopez de Prado 2014, eq. for SR0)."""
    if n_trials <= 1:
        return 0.0
    n = n_trials
    return math.sqrt(var_sr) * ((1 - EULER_GAMMA) * st.norm.ppf(1 - 1 / n) + EULER_GAMMA * st.norm.ppf(1 - 1 / (n * math.e)))


def deflated_sharpe(returns: np.ndarray, n_trials: int, var_sr_trials: float) -> dict:
    """Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014) on a per-period (daily) series.
    var_sr_trials: variance of the per-period SR across ALL trials logged in the registry."""
    r = np.asarray(returns, float)
    T = len(r)
    sr = r.mean() / r.std(ddof=1)
    g3 = st.skew(r)
    g4 = st.kurtosis(r, fisher=False)
    sr0 = expected_max_sr(n_trials, var_sr_trials)
    z = (sr - sr0) * math.sqrt(T - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    return {"sr": sr, "sr0": sr0, "dsr": float(st.norm.cdf(z)), "psr0": float(st.norm.cdf(
        sr * math.sqrt(T - 1) / math.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)))}


def bh(p: np.ndarray, q: float = 0.10) -> np.ndarray:
    """Benjamini & Hochberg (1995) step-up; returns boolean rejections."""
    p = np.asarray(p, float)
    m = len(p)
    o = np.argsort(p)
    ok = p[o] <= q * np.arange(1, m + 1) / m
    k = np.flatnonzero(ok).max() + 1 if ok.any() else 0
    rej = np.zeros(m, bool)
    rej[o[:k]] = True
    return rej


def holm(p: np.ndarray, alpha: float = 0.05) -> np.ndarray:
    p = np.asarray(p, float)
    m = len(p)
    o = np.argsort(p)
    rej = np.zeros(m, bool)
    for i, j in enumerate(o):
        if p[j] <= alpha / (m - i):
            rej[j] = True
        else:
            break
    return rej


# ---------------------------------------------------------------- power / budget
def n_days_needed(var_day: float, delta: float, alpha: float = 0.05, power: float = 0.8, one_sided: bool = True) -> float:
    """Days needed so that a mean difference `delta` is detected. var_day = D x SE(D)^2,
    i.e. the per-day variance of the estimator (already includes day clustering)."""
    za = st.norm.ppf(1 - alpha) if one_sided else st.norm.ppf(1 - alpha / 2)
    zb = st.norm.ppf(power)
    return (za + zb) ** 2 * var_day / delta ** 2


def mde(var_day: float, n_days: float, alpha: float = 0.05, power: float = 0.8, one_sided: bool = True) -> float:
    za = st.norm.ppf(1 - alpha) if one_sided else st.norm.ppf(1 - alpha / 2)
    return (za + st.norm.ppf(power)) * math.sqrt(var_day / n_days)


def max_configs(se_delta: float, sesoi: float, alpha: float = 0.05) -> float:
    """Largest number K of independent null configurations such that P(best null config
    shows Delta >= sesoi) <= alpha (Bonferroni/Sidak bound; correlated configs allow more)."""
    tail = 1 - st.norm.cdf(sesoi / se_delta)
    return math.log(1 - alpha) / math.log(1 - tail) if tail > 0 else math.inf


def expected_max_null(se: float, k: int) -> float:
    """E[max of k iid N(0, se^2)] (Blom approximation)."""
    if k <= 1:
        return 0.0
    return se * st.norm.ppf((k - 0.375) / (k + 0.25))
