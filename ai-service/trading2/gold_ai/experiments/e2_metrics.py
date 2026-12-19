"""E2 metric helpers: policies, daily metrics, block bootstrap, DSR, PBO (plan: E2_PLAN.md sections 6-9)."""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats


def best_side(p: pd.DataFrame, score: str = "edge") -> pd.DataFrame:
    """One row per decision g: the side with the higher score (ties -> random side, seed 0)."""
    rng = np.random.default_rng(0)
    p = p.assign(_tie=rng.random(len(p)))
    p = p.sort_values(["g", score, "_tie"], ascending=[True, False, False])
    return p.drop_duplicates("g").drop(columns="_tie")


def policy_p1(p: pd.DataFrame, margin: float = 0.0) -> pd.DataFrame:
    b = best_side(p)
    return b[b["edge"] > margin]


def policy_p2(p: pd.DataFrame, q: float = 0.95) -> pd.DataFrame:
    """Trade if edge >= the q-quantile of OOS edges in the previous 12 months (needs a full year)."""
    b = best_side(p).sort_values("t_dec")
    days = b.groupby("tday")["edge"].apply(lambda s: s.to_numpy())
    keep = []
    dl = list(days.index)
    first = dl[0]
    for k, d in enumerate(dl):
        lo = d - pd.Timedelta(days=365)
        if lo < first:
            continue
        prev = [days[x] for x in dl[max(0, k - 400):k] if x >= lo]
        thr = np.quantile(np.concatenate(prev), q)
        keep.append(b[(b["tday"] == d) & (b["edge"] >= thr)])
    return pd.concat(keep) if keep else b.iloc[:0]


def daily_series(tr: pd.DataFrame, days: pd.DatetimeIndex, col: str = "r_net") -> pd.Series:
    return tr.groupby("tday")[col].sum().reindex(days, fill_value=0.0)


def _underwater(d: pd.Series) -> int:
    cum = d.cumsum().to_numpy()
    under = cum < np.maximum.accumulate(np.r_[0.0, cum])[1:]
    longest = run = 0
    for u in under:
        run = run + 1 if u else 0
        longest = max(longest, run)
    return longest


def metrics(tr: pd.DataFrame, days: pd.DatetimeIndex, gold_day: pd.Series) -> dict:
    d = daily_series(tr, days)
    n_day = tr.groupby("tday").size().reindex(days, fill_value=0)
    win, loss = tr.loc[tr.r_net > 0, "r_net"], tr.loc[tr.r_net <= 0, "r_net"]
    years = days.year
    top10 = {}
    for y in np.unique(years):
        x = d[years == y]
        top10[int(y)] = x.nlargest(10).sum() / x.sum() if x.sum() > 0 else np.nan
    sd, dn = d.std(), d[d < 0].std()
    return {
        "trades": len(tr), "trades/day": n_day.mean(), "trades/day_med": n_day.median(),
        "trades/day_p90": n_day.quantile(0.9), "no_trade_days%": (n_day == 0).mean() * 100,
        "meanR_net": tr.r_net.mean() if len(tr) else np.nan, "meanR_gross": tr.r_gross.mean() if len(tr) else np.nan,
        "meanR_net_x2": tr.r_net_x2.mean() if len(tr) else np.nan,
        "win%": (tr.r_net > 0).mean() * 100 if len(tr) else np.nan,
        "PF": win.sum() / -loss.sum() if loss.sum() < 0 else np.nan,
        "avg_win": win.mean(), "avg_loss": loss.mean(),
        "sharpe": d.mean() / sd * np.sqrt(252) if sd > 0 else np.nan,
        "sortino": d.mean() / dn * np.sqrt(252) if dn > 0 else np.nan,
        "pos_days%": (d > 0).mean() * 100,
        "pos_weeks%": (d.groupby(days.to_period("W")).sum() > 0).mean() * 100,
        "pos_months%": (d.groupby(days.to_period("M")).sum() > 0).mean() * 100,
        "median_day": d.median(), "total_R": d.sum(), "R_wo_top10%days": d[d < d.quantile(0.9)].sum(),
        "max_underwater_d": _underwater(d), "corr_gold": d.corr(gold_day.reindex(days)),
        "top10_share_by_year": top10,
    }


def block_boot_ci(x: np.ndarray, block: int = 5, reps: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% CI of the mean of a daily series, circular block bootstrap."""
    rng = np.random.default_rng(seed)
    n = len(x)
    nb = int(np.ceil(n / block))
    xx = np.r_[x, x[:block]]
    means = np.empty(reps)
    for r in range(reps):
        st = rng.integers(0, n, nb)
        idx = (st[:, None] + np.arange(block)[None, :]).ravel()[:n]
        means[r] = xx[idx].mean()
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def dsr(d: np.ndarray, sr_trials: np.ndarray) -> float:
    """Deflated Sharpe ratio (Bailey & Lopez de Prado), daily (non-annualised) units."""
    n = len(sr_trials)
    sr = d.mean() / d.std(ddof=1)
    v = np.var(sr_trials, ddof=1)
    gam = 0.5772156649
    sr0 = np.sqrt(v) * ((1 - gam) * stats.norm.ppf(1 - 1 / n) + gam * stats.norm.ppf(1 - 1 / (n * np.e)))
    sk, ku = stats.skew(d), stats.kurtosis(d, fisher=False)
    z = (sr - sr0) * np.sqrt(len(d) - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return float(stats.norm.cdf(z))


def pbo(R: pd.DataFrame, s: int = 8) -> float:
    """Probability of backtest overfitting via CSCV. R: days x configs (daily returns)."""
    blocks = np.array_split(np.arange(len(R)), s)
    X = R.to_numpy()
    lam = []
    for ins in combinations(range(s), s // 2):
        i_idx = np.concatenate([blocks[k] for k in ins])
        o_idx = np.concatenate([blocks[k] for k in range(s) if k not in ins])
        with np.errstate(invalid="ignore", divide="ignore"):
            sr_i = X[i_idx].mean(0) / X[i_idx].std(0)
            sr_o = X[o_idx].mean(0) / X[o_idx].std(0)
        ok = np.isfinite(sr_i) & np.isfinite(sr_o)          # configs with no trades in a half are left out
        if ok.sum() < 2:
            continue
        si, so = sr_i[ok], sr_o[ok]
        rank = stats.rankdata(so)[np.argmax(si)] / (ok.sum() + 1)
        lam.append(np.log(rank / (1 - rank)))
    return float(np.mean(np.array(lam) <= 0))


def matched_random_edge(sel: pd.DataFrame, pool: pd.DataFrame, k: int = 5, seed: int = 0) -> float:
    """Mean r_net of selected trades minus mean r_net of k random draws per trade from the same
    (month, side, c_hat decile) cell. pool must carry column 'cdec'."""
    rng = np.random.default_rng(seed)
    groups = {key: x["r_net"].to_numpy() for key, x in pool.groupby(["month", "side", "cdec"])}
    draws = []
    for key, n in sel.groupby(["month", "side", "cdec"]).size().items():
        arr = groups.get(key)
        if arr is not None and len(arr):
            draws.append(arr[rng.integers(0, len(arr), n * k)])
    rnd = np.concatenate(draws) if draws else np.array([np.nan])
    return float(sel["r_net"].mean() - rnd.mean())


def tails(best: pd.DataFrame) -> dict:
    """Top-q% of decisions ranked by edge within each fold (descriptive, non-causal threshold)."""
    out = {}
    for q in (0.01, 0.02, 0.05, 0.10):
        top = best.groupby("fold", group_keys=False, observed=True).apply(lambda x: x.nlargest(max(1, int(len(x) * q)), "edge"))
        out[f"top{int(q * 100)}%_gross"] = top.r_gross.mean()
        out[f"top{int(q * 100)}%_net"] = top.r_net.mean()
    dec = best.groupby("fold", group_keys=False, observed=True).apply(lambda x: pd.qcut(x["edge"].rank(method="first"), 10, labels=False))
    out["decile_gross"] = best.groupby(dec)["r_gross"].mean().round(4).tolist()
    top_dec = best[dec == 9]
    out["calib_top_decile_pred"] = top_dec["pred"].mean()
    out["calib_top_decile_actual"] = top_dec["r_gross"].mean()
    return out
