"""M1 bars in UTC, higher timeframes built from M1, and leak-free as-of alignment.

Time conventions (docs/AI_ENGINE_BLUEPRINT.md §2.1, §8):
- Every index is UTC-aware. The broker server clock (Europe/Athens, EU DST) is kept as the
  naive column `srv` only for calendar features and for bucketing higher timeframes the way MT5 does.
- An M1 bar labelled t (its open) is complete at t + 1 min. That is the decision time of the bar:
  `decision_utc = open_utc + 1 min`. Execution happens at the open of the next bar.
- A higher-timeframe bar is usable only from `avail_utc` = the end of its server-clock period
  (open + duration), never earlier, even if its last minutes are missing.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..periods import guard
from ..settings import M1_PATH, SERVER_TZ

TF_FREQ = {"M1": "1min", "M5": "5min", "M15": "15min", "M30": "30min", "H1": "1h", "H4": "4h", "D1": "1D"}
ONE_MIN = pd.Timedelta(minutes=1)


def server_to_utc(naive: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Broker server time -> UTC. Raises on DST-ambiguous or non-existent times: the market is
    closed at the EU switch (Sunday 03:00-04:00), so any such bar is a data error."""
    return naive.tz_localize(SERVER_TZ, ambiguous="raise", nonexistent="raise").tz_convert("UTC")


def load_m1(through: str = "VAL", key: str | None = None, purpose: str = "") -> pd.DataFrame:
    """Raw-account bid M1 bars, UTC index, guarded by the frozen time split.
    Columns: open high low close tick_volume spread (as recorded, points) spread_f (zero spreads
    forward-filled: a 0 is a recording gap, not a free trade) srv (server time, naive)."""
    m = pd.read_parquet(M1_PATH)
    srv = m.index
    m.index = server_to_utc(srv)
    m.index.name = "open_utc"
    m["srv"] = srv
    m = m.drop(columns=["real_volume"], errors="ignore")
    m["spread_f"] = m["spread"].where(m["spread"] > 0).ffill().bfill()
    return guard(m, through=through, key=key, purpose=purpose or "load_m1")


def build_tf(m1: pd.DataFrame, tf: str) -> pd.DataFrame:
    """Aggregate M1 into `tf` on the server clock (MT5 bucketing; D1 = server day).
    Index: open_utc. Extra columns: n_min (minutes present), avail_utc (when the bar is complete)."""
    if tf == "M1":
        out = m1[["open", "high", "low", "close", "tick_volume", "spread_f"]].copy()
        out["n_min"] = 1
        out["avail_utc"] = out.index + ONE_MIN
        return out
    freq = TF_FREQ[tf]
    g = m1.set_index("srv").resample(freq, label="left", closed="left")
    out = pd.DataFrame({
        "open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(),
        "close": g["close"].last(), "tick_volume": g["tick_volume"].sum(),
        "spread_f": g["spread_f"].mean(), "spread_max": g["spread_f"].max(), "n_min": g["open"].count(),
    })
    out = out[out["n_min"] > 0]
    open_srv = out.index
    out.index = server_to_utc(open_srv)
    out.index.name = "open_utc"
    out["avail_utc"] = server_to_utc(open_srv + pd.Timedelta(freq))
    return out


def asof(decision_utc: pd.DatetimeIndex, bars: pd.DataFrame, cols: list[str] | None = None,
         prefix: str = "") -> pd.DataFrame:
    """For each decision time t, the last bar with avail_utc <= t. Rows before the first
    available bar are NaN. Never forward-fills from the future."""
    cols = cols or ["open", "high", "low", "close"]
    avail = bars["avail_utc"].to_numpy()
    if not np.all(avail[1:] >= avail[:-1]):
        raise ValueError("avail_utc must be sorted")
    pos = np.searchsorted(avail, decision_utc.to_numpy(), side="right") - 1
    vals = bars[cols].to_numpy(dtype=float)
    res = np.full((len(decision_utc), len(cols)), np.nan)
    ok = pos >= 0
    res[ok] = vals[pos[ok]]
    out = pd.DataFrame(res, index=decision_utc, columns=[prefix + c for c in cols])
    opened = pd.Series(pd.NaT, index=decision_utc, dtype=bars.index.dtype)
    opened[ok] = bars.index[pos[ok]]
    out[prefix + "bar_open_utc"] = opened
    return out
