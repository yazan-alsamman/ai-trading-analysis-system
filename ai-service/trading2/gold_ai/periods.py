"""The frozen time split and the guard that keeps locked periods out of research code.

Usage:
    df = guard(df)                                   # rows up to the end of VAL
    df = guard(df, through="SEMI_HOLDOUT", key="OPEN-SEMI-HOLDOUT", purpose="E2 final look")
"""
from __future__ import annotations

import pandas as pd

from .registry import log_access, verify
from .settings import CONFIG, load_yaml

ORDER = ["DEV", "VAL", "SEMI_HOLDOUT", "FORWARD"]
FREE_THROUGH = "VAL"


def _cfg() -> dict:
    verify(CONFIG / "periods.yaml")
    return load_yaml("periods.yaml")


def bounds(name: str) -> tuple[pd.Timestamp, pd.Timestamp | None]:
    """[start, end) of a period in UTC. end is None for an open-ended period."""
    c = _cfg()
    p = c["periods"][name]
    tz = c["server_tz"]
    start = pd.Timestamp(p["start"]).tz_localize(tz).tz_convert("UTC")
    end = None if p["end"] is None else (pd.Timestamp(p["end"]) + pd.Timedelta(days=1)).tz_localize(tz).tz_convert("UTC")
    return start, end


def period_of(ts: pd.DatetimeIndex) -> pd.Series:
    """Name of the period each UTC timestamp belongs to ('' before DEV)."""
    out = pd.Series("", index=ts, dtype=object)
    for name in ORDER:
        s, e = bounds(name)
        m = (ts >= s) if e is None else ((ts >= s) & (ts < e))
        out[m] = name
    return out


def guard(df: pd.DataFrame, through: str = FREE_THROUGH, key: str | None = None,
          purpose: str = "", time_col: str | None = None) -> pd.DataFrame:
    """Drop every row after the end of `through`. Reading past VAL needs the period's key
    (config/periods.yaml) and is logged. `through='ALL'` is for data-quality checks only."""
    c = _cfg()
    t = df.index if time_col is None else pd.DatetimeIndex(df[time_col])
    if t.tz is None:
        raise ValueError("guard() needs UTC-aware timestamps")
    if through == "ALL":
        if key != c["keys"]["ALL"]:
            raise PermissionError("through='ALL' needs the QUALITY-AUDIT key")
        log_access("ALL", key, purpose)
        return df
    if through not in ORDER:
        raise ValueError(through)
    if ORDER.index(through) > ORDER.index(FREE_THROUGH):
        if key != c["keys"][through]:
            raise PermissionError(f"reading {through} needs its key (see config/periods.yaml)")
        log_access(through, key, purpose)
    end = bounds(through)[1]
    return df if end is None else df[t < end]
