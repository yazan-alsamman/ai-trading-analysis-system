"""Decision grid and volatility unit (gold_ai/plans/E0_LABELING_PLAN.md §3, §4)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.bars import asof, build_tf
from ..data.calendar import add_calendar, news_block
from ..settings import costs

HORIZONS = (5, 15, 30, 60, 120)
MULTS = (1.0, 1.5, 2.0)
ONE_MIN = np.int64(60 * 10**9)   # ns


def prepare_bars(m1: pd.DataFrame) -> pd.DataFrame:
    """M1 bars + calendar + news block + spread in price units (bar spread + safety)."""
    c = costs()
    b = add_calendar(m1)
    b["news_block"] = news_block(b.index)
    b["spread_px"] = (b["spread_f"] + c["safety_pts"]) * c["point"]
    return b


def atr_m15(m1: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    """ATR(n) of M15 bars, attached to each M15 bar with its avail_utc."""
    b = build_tf(m1, "M15")
    prev = b["close"].shift(1)
    tr = pd.concat([b["high"] - b["low"], (b["high"] - prev).abs(), (b["low"] - prev).abs()], axis=1).max(axis=1)
    b["atr"] = tr.rolling(n).mean()
    return b


def decision_grid(b: pd.DataFrame) -> pd.DataFrame:
    """One row per decision: i (decision bar position), j = i + 1 (entry bar), t_dec, sigma15,
    d_H per horizon, eligibility per horizon, cost_r per horizon (for m-independent risk unit d)."""
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    t = b.index.as_unit("ns").asi8
    n = len(b)
    i = np.flatnonzero(b.index.minute.to_numpy() % 5 == 4)
    i = i[i + 1 < n]
    j = i + 1
    contiguous = (t[j] - t[i]) == ONE_MIN
    ok = (contiguous & ~b["entry_ban"].to_numpy()[j] & ~b["news_block"].to_numpy()[j]
          & (b["spread_px"].to_numpy()[j] <= c["max_spread_pts"] * c["point"]))
    i, j = i[ok], j[ok]
    t_dec = b.index[i] + pd.Timedelta(minutes=1)
    sig = asof(t_dec, atr_m15(b), ["atr"])["atr"].to_numpy()
    g = pd.DataFrame({"i": i.astype(np.int32), "j": j.astype(np.int32), "t_dec": t_dec,
                      "tday": b["tday"].to_numpy()[j], "sigma15": sig.astype(np.float32)})
    flat = b["flat_utc"].dt.as_unit("ns").astype("int64").to_numpy()[j]
    spread_j = b["spread_px"].to_numpy()[j]
    for H in HORIZONS:
        d = sig * np.sqrt(H / 15.0)
        g[f"d_{H}"] = d.astype(np.float32)
        g[f"elig_{H}"] = (np.isfinite(d) & (d > 0) & (t[j] + H * ONE_MIN <= flat))
        g[f"cost_r_{H}"] = ((spread_j + comm) / (d + comm)).astype(np.float32)
    return g.reset_index(drop=True)
