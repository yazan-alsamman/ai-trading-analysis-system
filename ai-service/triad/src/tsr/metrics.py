"""Performance summaries in R (net of costs)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def summary(trades: pd.DataFrame) -> pd.Series:
    t = trades[trades.filled] if "filled" in trades else trades
    r = t["r"].to_numpy()
    n = len(r)
    if n == 0:
        return pd.Series({"trades": 0})
    eq = np.cumsum(r)
    dd = eq - np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    sd = r.std(ddof=1) if n > 1 else np.nan
    return pd.Series({
        "trades": n,
        "win_rate": (r > 0).mean(),
        "avg_r": r.mean(),
        "avg_r_gross": t["r_gross"].mean(),
        "t_stat": r.mean() / sd * np.sqrt(n) if sd and sd > 0 else np.nan,
        "profit_factor": wins / losses if losses > 0 else np.inf,
        "total_r": r.sum(),
        "max_dd_r": dd.min(),
        "avg_bars": t["bars_held"].mean(),
        "avg_mfe_r": t["mfe_r"].mean(),
    })


def by_period(trades: pd.DataFrame, freq: str = "YE") -> pd.DataFrame:
    t = trades[trades.filled]
    groups = t.groupby(pd.Grouper(key="entry_time", freq=freq))
    return pd.DataFrame({k: summary(g) for k, g in groups if len(g)}).T


def reasons(trades: pd.DataFrame) -> pd.Series:
    return trades.loc[trades.filled, "reason"].value_counts(normalize=True)
