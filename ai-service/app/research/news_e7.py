"""E7 (PREREG_NEWS_REVISED.md, Addendum 1): four pre-release market-uncertainty features.

All values are as of the previous completed New York day (the observation dated the day before
t0's New York date, or the last earlier one), from free data:

- ``gvz_log``: log of the CBOE Gold ETF Volatility Index close (FRED ``GVZCLS``);
- ``gvz_chg5``: log(GVZ) minus log(GVZ) five observations earlier;
- ``ust2y_vol20``: SD of daily changes of the 2-year Treasury yield over 20 observations
  (FRED ``DGS2``);
- ``lead_absz_3``: mean |z| (z as §5.3) of the lead event's previous 3 releases with a valid z.

A FRED value missing on that day takes the last earlier value up to 5 business days back;
otherwise the feature is missing and its 0/1 flag is set. ``lead_absz_3`` with fewer than 3
earlier valid z is missing with its flag. The test (``e7``) refits E1's family on stage A + these
features on E1's exact folds and compares it with stage A, in the same run as E1.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from app.research import news_impact as ni
from app.research import news_models as nm

STALE_DAYS = 5
BOOT_SEED_E7 = 20261202


def read_fred(path: Path) -> pd.Series:
    """A FRED CSV (``fredgraph.csv``) as a float Series on a naive date index; '.' is missing."""
    f = pd.read_csv(path)
    date_col = "observation_date" if "observation_date" in f.columns else f.columns[0]
    s = pd.to_numeric(f[f.columns[1]], errors="coerce")
    s.index = pd.to_datetime(f[date_col]).dt.normalize()
    return s.dropna().sort_index()


def daily_table(gvz: pd.Series, dgs2: pd.Series) -> pd.DataFrame:
    """Features per business day, each computed on the observations up to and including it."""
    g = np.log(gvz[gvz > 0])
    obs = pd.DataFrame({"gvz_log": g, "gvz_chg5": g - g.shift(5)})
    vol = dgs2.diff().rolling(20, min_periods=20).std(ddof=1).rename("ust2y_vol20")
    obs = obs.join(vol, how="outer")
    start, end = obs.index.min(), obs.index.max()
    days = pd.bdate_range(start, end)
    return obs.reindex(obs.index.union(days)).ffill(limit=STALE_DAYS).reindex(days)


def market_features(t0: pd.Series, table: pd.DataFrame) -> pd.DataFrame:
    """The E7 market features for each t0, from the last business day before t0's NY date."""
    day = t0.dt.tz_convert(ni.NY).dt.tz_localize(None).dt.normalize() - pd.Timedelta(days=1)
    pos = table.index.searchsorted(day.to_numpy(), side="right") - 1
    ok = pos >= 0
    vals = table.iloc[np.where(ok, pos, 0)].reset_index(drop=True)
    vals.loc[~ok.astype(bool)] = np.nan
    # a lookup more than STALE_DAYS business days after the table's last day is stale
    gap = np.where(ok, np.busday_count(table.index[np.where(ok, pos, 0)].values.astype("M8[D]"),
                                       day.values.astype("M8[D]")), 0)  # fmt: skip
    vals.loc[gap > STALE_DAYS] = np.nan
    out = pd.DataFrame(index=t0.index)
    for c in ("gvz_log", "gvz_chg5", "ust2y_vol20"):
        out[c] = vals[c].to_numpy()
    out["gvz_missing"] = (out.gvz_log.isna() | out.gvz_chg5.isna()).astype(float)
    out["ust2y_missing"] = out.ust2y_vol20.isna().astype(float)
    return out


def lead_absz(rows: pd.DataFrame, z: pd.DataFrame, k: int = 3) -> pd.DataFrame:
    """Mean |z| of the lead event's previous ``k`` releases with a valid z (released before t0)."""
    zz = z[z.z.notna()].sort_values("ts_utc", kind="stable")
    naive = zz.ts_utc.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()
    zz = zz.assign(ts=naive)
    by_event = {e: (g.ts.to_numpy(), g.z.abs().to_numpy()) for e, g in zz.groupby("event")}
    vals = []
    for lead, t0 in zip(rows.lead, rows.t0, strict=True):
        ts, a = by_event.get(lead, (np.array([], dtype="datetime64[ns]"), np.array([])))
        t = t0.tz_convert("UTC").tz_localize(None).to_datetime64()
        n = np.searchsorted(ts, t, side="left") if len(ts) else 0
        vals.append(float(a[n - k : n].mean()) if n >= k else np.nan)
    out = pd.DataFrame({"lead_absz_3": vals}, index=rows.index)
    out["lead_absz_missing"] = out.lead_absz_3.isna().astype(float)
    return out


def add_features(rows: pd.DataFrame, table: pd.DataFrame, z: pd.DataFrame) -> pd.DataFrame:
    """``rows`` (clusters or placebo rows with ``t0`` and ``lead``) plus the E7 columns."""
    return pd.concat([rows, market_features(rows.t0, table), lead_absz(rows, z)], axis=1)


def e7(data: pd.DataFrame, u, fam: str, leads: list[str]) -> dict:
    """Stage A + E7 against stage A of E1's family on E1's folds; one-sided 4-week block
    bootstrap of the y_60 pinball difference (seed 20261202). Decides nothing served."""
    from app.research import decide as dc
    from app.research import news_run as nr

    folds = [
        ni.Fold(nr.E1_FROM, nr.HOLD_FROM, nr.E1_FROM - pd.Timedelta(days=1)),
        ni.Fold(nr.HOLD_FROM, nr.LOCKBOX, nr.HOLD_FROM - pd.Timedelta(days=1)),
    ]
    rows = []
    for fold in folds:
        train, test = nr.fold_frames(data, fold, u)
        y = test.y60.to_numpy()
        qa = nm.predict(fam, train, test, leads, stage="A")
        q7 = nm.predict(fam, train, test, leads, stage="E7")
        rows.append(pd.DataFrame({"t0": test.t0.to_numpy(), "A": nm.pinball(y, qa),
                                  "E7": nm.pinball(y, q7),
                                  "covered": (y >= q7[:, 0]) & (y <= q7[:, 2])}))  # fmt: skip
    r = pd.concat(rows, ignore_index=True)
    d = (r.E7 - r.A).to_numpy()
    (star,), _ = dc.bootstrap([d], dc.block_ids(r.t0), nr.BOOT, np.random.default_rng(BOOT_SEED_E7))
    p = (1 + np.count_nonzero(star >= 0)) / (nr.BOOT + 1)
    y2024 = r.t0 < pd.Timestamp("2025-01-01", tz="UTC")
    periods = {"2024": float(d[y2024].mean()),
               "2025-01-01 to 2026-01-09": float(d[~y2024].mean())}  # fmt: skip
    return {
        "family": fam,
        "clusters": len(r),
        "mean_loss": {"stage_A": float(r.A.mean()), "stage_A_E7": float(r.E7.mean())},
        "difference": float(d.mean()),
        "p_one_sided": float(p),
        "ci95_difference": [float(np.percentile(star, 2.5)), float(np.percentile(star, 97.5))],
        "difference_by_period": periods,
        "coverage_E7": float(r.covered.mean()),
        "supported": bool(p < 0.05 and all(v < 0 for v in periods.values())),
        "feature_missing_share": {c: float(data[c].mean()) for c in
                                  ("gvz_missing", "ust2y_missing", "lead_absz_missing")},
    }  # fmt: skip
