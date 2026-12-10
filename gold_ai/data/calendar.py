"""Trading-day clock anchored to New York (gold_ai/plans/E0_LABELING_PLAN.md §1, §2).

The broker day opens at 17:00 New York all year (docs/DATA_AUDIT_REPORT.md §3), so sessions,
forced exits and the entry ban are defined on New York time, not on the server clock.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..settings import NEWS_PATH, load_yaml

NY = "America/New_York"
ROLL_MIN = 17 * 60                 # trading day starts at 17:00 NY
FLAT_MIN = 16 * 60 + 45            # forced exit 16:45 NY
FLAT_MIN_FRI = 16 * 60 + 30        # Friday 16:30 NY
BAN_START, BAN_END = 16 * 60, 18 * 60 + 15   # no new entries in [16:00, 18:15) NY


def add_calendar(m: pd.DataFrame) -> pd.DataFrame:
    """Adds: ny_mod (NY minute of day), tday (NY trading day, named by the date it ends),
    tdow (weekday of tday, Mon=0), flat_utc (forced-exit time of that day, UTC),
    entry_ban (entry forbidden in the [16:00, 18:15) NY window)."""
    ny = m.index.tz_convert(NY)
    mod = (ny.hour * 60 + ny.minute).to_numpy()
    date = ny.tz_localize(None).normalize()
    tday = date + pd.to_timedelta((mod >= ROLL_MIN).astype(int), unit="D")
    out = m.copy()
    out["ny_mod"] = mod
    out["tday"] = tday
    out["tdow"] = tday.dayofweek
    flat = np.where(out["tdow"].to_numpy() == 4, FLAT_MIN_FRI, FLAT_MIN)
    flat_local = tday + pd.to_timedelta(flat, unit="m")
    out["flat_utc"] = flat_local.tz_localize(NY, ambiguous="raise", nonexistent="raise").tz_convert("UTC")
    out["entry_ban"] = (mod >= BAN_START) & (mod < BAN_END)
    return out


def news_events() -> pd.DataFrame:
    """USD category A/B events with their (before, after) windows. Times UTC."""
    cfg = load_yaml("news.yaml")
    a = cfg["category_a"]
    b = set(cfg["category_b"])
    n = pd.read_parquet(NEWS_PATH)
    n = n[(n["currency"] == "USD") & n["event"].isin(set(a) | b)][["time", "event"]].drop_duplicates()
    pre = np.array([a[e][0] if e in a else cfg["category_b_window"][0] for e in n["event"]])
    post = np.array([a[e][1] if e in a else cfg["category_b_window"][1] for e in n["event"]])
    n = n.assign(cat=np.where(n["event"].isin(set(a)), "A", "B"), pre=pre, post=post)
    return n.sort_values("time").reset_index(drop=True)


def news_block(index: pd.DatetimeIndex, events: pd.DataFrame | None = None) -> np.ndarray:
    """True for every bar (by open time) inside [release - pre, release + post)."""
    ev = news_events() if events is None else events
    t = index.to_numpy()
    diff = np.zeros(len(t) + 1, dtype=np.int64)
    starts = (ev["time"] - pd.to_timedelta(ev["pre"], unit="m")).to_numpy()
    ends = (ev["time"] + pd.to_timedelta(ev["post"], unit="m")).to_numpy()
    a = np.searchsorted(t, starts, side="left")
    b = np.searchsorted(t, ends, side="left")
    np.add.at(diff, a, 1)
    np.add.at(diff, b, -1)
    return np.cumsum(diff[:-1]) > 0
