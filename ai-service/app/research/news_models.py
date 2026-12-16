"""Stage A models of PREREG_NEWS_REVISED §6 and the E1 power statement (§13, Option 1).

    python -m app research news-impact power --clusters PATH   # development years only

Models (§6): B1 lead event's past y (expanding), B2 OLS on B1 and pre-event RV, B3 OLS on the
volatility terms only, QL linear quantile regression (L1 penalty by inner time-series CV on the
train set), QG LightGBM quantile with the registered settings. Every model outputs the 0.2 / 0.5 /
0.8 quantiles; QL and QG are calibrated by split-conformal quantile regression (CQR) on the last 25%
of the train set to 60% nominal 20-80 coverage. Crossing is fixed by sorting.

Two points the registration leaves to the implementation, fixed here before any 2024 data is read:

- B1 is "the lead event's median past y". For a pinball loss over three quantiles it outputs the
  lead's past 0.2 / 0.5 / 0.8 empirical quantiles (at least 8 past outcomes, else the pooled past).
  B2 and B3 are OLS means plus the 0.2 / 0.8 quantiles of their train residuals.
- M3 (Fadi's daily volatility forecast) is not yet joined (§5.2), so stage A and B3 run without it
  here; the power statement says so. The registered run adds it.

``power`` reads a clusters table from ``news-impact build`` that ends before 2024-01-01 and refuses
anything later: under Option 1, 2012-2023 are development for E1 and 2024 onward is unread."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from app.research import news_impact as ni

QUANTILES = (0.2, 0.5, 0.8)
COVERAGE = 0.60
SEED = 20261118
TARGET = "y60"
VOL = ["log_rv_hour", "log_rv_prev_day", "log_atr_p"]  # + M3 when joined
NUMERIC = [
    "n_releases",
    "n_high",
    "fomc",
    "fomc_sep",
    *VOL,
    "spread_p",
    "hour_ny",
    "weekday",
    "past_median_y60",
    "no_history",
    "non_usd",
]
L1_GRID = (0.001, 0.01, 0.1)
QG_PARAMS = dict(
    num_leaves=7,
    n_estimators=300,
    learning_rate=0.03,
    min_child_samples=50,
    subsample=0.8,
    subsample_freq=1,
    colsample_bytree=0.8,
    random_state=SEED,
    verbose=-1,
)
DEV_END = pd.Timestamp("2024-01-01", tz="UTC")


def pinball(y: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Mean pinball loss over the three quantiles, per row (``q`` has one column per quantile)."""
    err = y[:, None] - q
    tau = np.array(QUANTILES)
    return np.where(err >= 0, tau * err, (tau - 1) * err).mean(axis=1)


Z_COLS = ["z_lead", "z_max_abs", "z_net_usd", "z_net_usd_abs", "z_missing"]  # §5.3
C_COLS = ["c_log_range5", "c_log_move5", "c_available"]  # §5.4
E7_COLS = [  # Addendum 1 (E7); values filled with 0 where their flag is 1
    "gvz_log", "gvz_chg5", "gvz_missing", "ust2y_vol20", "ust2y_missing",
    "lead_absz_3", "lead_absz_missing",
]  # fmt: skip


def vol_cols(frame: pd.DataFrame) -> list[str]:
    """The stage A volatility terms; M3 (column ``m3``) when it has been joined (§5.2)."""
    return VOL + (["m3"] if "m3" in frame.columns else [])


def columns(frame: pd.DataFrame, stage: str = "A") -> list[str]:
    cols = [c for c in NUMERIC if c not in VOL]
    cols[cols.index("spread_p") : cols.index("spread_p")] = vol_cols(frame)
    if stage == "E7":  # Addendum 1: stage A + the four E7 features and their flags
        cols += E7_COLS
    if stage in ("B", "C"):
        cols += Z_COLS
    if stage == "C":
        cols += C_COLS
    return cols


def design(frame: pd.DataFrame, leads: list[str], stage: str = "A") -> np.ndarray:
    x = frame[columns(frame, stage)].astype(float).copy()
    x["past_median_y60"] = x["past_median_y60"].fillna(0.0)  # the no_history flag carries it
    for c in ("z_lead", "z_max_abs", "z_net_usd", "z_net_usd_abs", *E7_COLS):
        if c in x:
            x[c] = x[c].fillna(0.0)  # the z_missing flag carries it
    dummies = [frame.lead.eq(lead).astype(float).rename(f"lead={lead}") for lead in leads]
    return pd.concat([x, *dummies], axis=1).to_numpy()


def _sorted(q: np.ndarray) -> np.ndarray:
    return np.sort(q, axis=1)


# ------------------------------------------------------------------------------- baselines


def b1(train: pd.DataFrame, test: pd.DataFrame, target: str = TARGET) -> np.ndarray:
    pooled = np.quantile(train[target], QUANTILES)
    out = []
    for lead in test.lead:
        past = train.loc[train.lead.eq(lead), target]
        out.append(np.quantile(past, QUANTILES) if len(past) >= ni.MIN_HISTORY else pooled)
    return np.array(out)


def _ols(xtr: np.ndarray, ytr: np.ndarray, xte: np.ndarray) -> np.ndarray:
    a = np.column_stack([np.ones(len(xtr)), xtr])
    beta, *_ = np.linalg.lstsq(a, ytr, rcond=None)
    resid = ytr - a @ beta
    lo, hi = np.quantile(resid, [QUANTILES[0], QUANTILES[2]])
    mean = np.column_stack([np.ones(len(xte)), xte]) @ beta
    return np.column_stack([mean + lo, mean, mean + hi])


def b2(train: pd.DataFrame, test: pd.DataFrame, target: str = TARGET) -> np.ndarray:
    # B1's value for a train row is its expanding past median (stage A's past_median_y60)
    def x(f: pd.DataFrame, med: np.ndarray) -> np.ndarray:
        return np.column_stack([med, f.log_rv_hour.fillna(train.log_rv_hour.median())])

    med_tr = train.past_median_y60.fillna(train[target].median()).to_numpy()
    med_te = b1(train, test, target)[:, 1]
    return _ols(x(train, med_tr), train[target].to_numpy(), x(test, med_te))


def b3(train: pd.DataFrame, test: pd.DataFrame, target: str = TARGET) -> np.ndarray:
    cols = vol_cols(train)
    fill = train[cols].median()
    return _ols(
        train[cols].fillna(fill).to_numpy(),
        train[target].to_numpy(),
        test[cols].fillna(fill).to_numpy(),
    )


# ------------------------------------------------------------------------------- candidates


def _scale(xtr: np.ndarray, xte: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mu, sd = np.nanmean(xtr, axis=0), np.nanstd(xtr, axis=0)
    sd[sd == 0] = 1.0
    f = lambda m: np.nan_to_num((m - mu) / sd)  # noqa: E731
    return f(xtr), f(xte)


def _ql_fit_predict(xtr: np.ndarray, ytr: np.ndarray, xte: np.ndarray, alpha: float) -> np.ndarray:
    from sklearn.linear_model import QuantileRegressor

    xs, xt = _scale(xtr, xte)
    cols = [
        QuantileRegressor(quantile=q, alpha=alpha, solver="highs").fit(xs, ytr).predict(xt)
        for q in QUANTILES
    ]
    return np.column_stack(cols)


def ql_alpha(xtr: np.ndarray, ytr: np.ndarray, folds: int = 3) -> float:
    """L1 penalty by inner time-series CV on the train rows only (rows are in time order)."""
    edges = np.linspace(len(ytr) // 2, len(ytr), folds + 1).astype(int)
    best, best_loss = L1_GRID[0], np.inf
    for alpha in L1_GRID:
        losses = [
            pinball(ytr[a:b], _ql_fit_predict(xtr[:a], ytr[:a], xtr[a:b], alpha)).mean()
            for a, b in zip(edges[:-1], edges[1:], strict=True)
            if b > a
        ]
        if np.mean(losses) < best_loss:
            best, best_loss = alpha, float(np.mean(losses))
    return best


def _qg_fit_predict(xtr: np.ndarray, ytr: np.ndarray, xte: np.ndarray) -> np.ndarray:
    from lightgbm import LGBMRegressor

    cols = [
        LGBMRegressor(objective="quantile", alpha=q, **QG_PARAMS).fit(xtr, ytr).predict(xte)
        for q in QUANTILES
    ]
    return np.column_stack(cols)


def cqr(
    train: pd.DataFrame,
    test: pd.DataFrame,
    kind: str,
    leads: list[str],
    stage: str = "A",
    target: str = TARGET,
    alpha: float | None = None,
    info: dict | None = None,
) -> np.ndarray:
    """Fit on the first 75% of train (by time), calibrate 20/80 on the last 25% after a 1-day
    purge, to 60% coverage (§6). ``alpha``: a QL penalty to use instead of the inner CV;
    ``info`` receives the penalty used and the conformal shift."""
    train = train.sort_values("t0")
    cut = train.t0.iloc[int(len(train) * 0.75)]
    fit = train[(train.t0 + 60 * ni.MIN) <= cut - pd.Timedelta(days=1)]
    cal = train[train.t0 >= cut]
    xfit, yfit = design(fit, leads, stage), fit[target].to_numpy()
    xcal, xte = design(cal, leads, stage), design(test, leads, stage)
    if kind == "QL":
        alpha = ql_alpha(xfit, yfit) if alpha is None else alpha
        both = _ql_fit_predict(xfit, yfit, np.vstack([xcal, xte]), alpha)
    else:
        both = _qg_fit_predict(xfit, yfit, np.vstack([xcal, xte]))
    both = _sorted(both)
    qcal, qte = both[: len(cal)], both[len(cal) :]
    ycal = cal[target].to_numpy()
    scores = np.maximum(qcal[:, 0] - ycal, ycal - qcal[:, 2])
    level = min(1.0, np.ceil((len(ycal) + 1) * COVERAGE) / len(ycal))
    c = float(np.quantile(scores, level, method="higher"))
    if info is not None:
        info.update(alpha=alpha, conformal_shift=c)
    return _sorted(qte + np.array([-c, 0.0, c]))


MODELS = ("B1", "B2", "B3", "QL", "QG")


def predict(
    name: str,
    train: pd.DataFrame,
    test: pd.DataFrame,
    leads: list[str],
    stage: str = "A",
    target: str = TARGET,
    **kw,
) -> np.ndarray:
    if name == "B1":
        return _sorted(b1(train, test, target))
    if name == "B2":
        return _sorted(b2(train, test, target))
    if name == "B3":
        return _sorted(b3(train, test, target))
    return cqr(train, test, name, leads, stage, target, **kw)


# ------------------------------------------------------------------------------- power


@dataclass(frozen=True)
class Power:
    n: int
    n_blocks: int


def usable(frame: pd.DataFrame) -> pd.DataFrame:
    """Clusters usable for E1 on y_60: G3 pass, a target, no 60-minute overlap."""
    ok = frame.ok.astype(bool) & frame[TARGET].notna() & ~frame.overlap_60.astype(bool)
    return frame.loc[ok].sort_values("t0").reset_index(drop=True)


def development_losses(frame: pd.DataFrame, start: str = "2015-01-01") -> pd.DataFrame:
    """Per-cluster pinball loss of every model on six-month windows from ``start`` to 2024-01-01,
    each fitted on all earlier clusters (purge + 1-day embargo, §7)."""
    if frame.t0.max() >= DEV_END:
        raise ValueError("power reads development years only (clusters before 2024-01-01)")
    data = usable(frame)
    leads = sorted(data.lead.unique())
    rows = []
    for fold in ni.walk_forward(start, "2024-01-01"):
        train = data[ni.in_train(data.t0, fold)]
        test = data[(data.t0 >= fold.test_start) & (data.t0 < fold.test_end)]
        if len(test) == 0:
            continue
        y = test[TARGET].to_numpy()
        losses = {m: pinball(y, predict(m, train, test, leads)) for m in MODELS}
        rows.append(pd.DataFrame({"t0": test.t0.to_numpy(), **losses}))
    return pd.concat(rows, ignore_index=True)


def power(losses: pd.DataFrame, target: Power) -> dict:
    """Candidate = QL or QG with the lower development loss (§7.1); difference against the best
    baseline; MDE from the SD of four-week block means of that difference."""
    mean = losses[list(MODELS)].mean()
    cand = "QL" if mean["QL"] <= mean["QG"] else "QG"
    base = mean[["B1", "B2", "B3"]].idxmin()
    d = losses[cand] - losses[base]
    block = (losses.t0 - losses.t0.min()).dt.days // 28
    block_means = d.groupby(block).mean()
    sd_block = float(block_means.std(ddof=1))
    mde = (1.645 + 0.8416) * sd_block / np.sqrt(target.n_blocks)
    return {
        "development_mean_loss": {k: round(float(v), 5) for k, v in mean.items()},
        "candidate": cand,
        "best_baseline": str(base),
        "development_mean_difference": round(float(d.mean()), 5),
        "sd_of_four_week_block_means": round(sd_block, 5),
        "development_blocks": int(block_means.size),
        "e1_n": target.n,
        "e1_blocks": target.n_blocks,
        "mde_absolute": round(float(mde), 5),
        "mde_relative_to_best_baseline": round(float(mde / mean[base]), 4),
        "note": "stage A without M3; one-sided 5%, 80% power, four-week blocks",
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m app research news-impact power")
    ap.add_argument("--clusters", type=Path, required=True, help="build output ending 2023-12-31")
    ap.add_argument("--n", type=int, default=551, help="usable E1 clusters 2024-01..2026-01-09")
    ap.add_argument("--blocks", type=int, default=27, help="their four-week blocks")
    ap.add_argument("--start", default="2015-01-01", help="first development test window")
    args = ap.parse_args(argv)
    frame = pd.read_parquet(args.clusters)
    losses = development_losses(frame, args.start)
    print(json.dumps(power(losses, Power(args.n, args.blocks)), indent=2))
    return 0
