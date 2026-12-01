"""Trade template A (= v1.2 exits) → orders → simulated net R (docs/ENGINE_DESIGN.md §2.4).

Market entry at the next bar's open, stop 1.5 × H1 ATR, no TP, close 5 min before the next USD high-impact
release or at 16:55 NY, whichever comes first. Label = net R > 0 under the given cost model.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..backtest import simulate
from ..costs import CostModel
from ..features import next_news_utc
from ..levels import day_end_utc

STOP_ATR = 1.5
SEL_END = pd.Timestamp("2023-01-01", tz="UTC")
OOS_START = pd.Timestamp("2019-01-01", tz="UTC")


def template_a(bars: pd.DataFrame, cal: pd.DataFrame, cost: CostModel, i: np.ndarray, side: np.ndarray,
               atr_h1: np.ndarray, day: np.ndarray) -> pd.DataFrame:
    """One simulated trade per (i, side). Rows keep the input order; `filled` marks real trades."""
    sig_ts = bars.index[i]
    fe = day_end_utc(day[i])
    nxt = next_news_utc(cal, sig_ts + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    o = pd.DataFrame({"ts": sig_ts, "side": side, "entry_type": "market", "sl_dist": STOP_ATR * atr_h1[i],
                      "tp_r": np.nan, "time_stop_bars": 0, "force_exit_ts": fe, "sig_i": i})
    t = simulate(bars, o, cost)
    t["period"] = np.where(t.entry_time < SEL_END, "OOS 2019-22", "VALID 2023-26")
    t.loc[t.entry_time < OOS_START, "period"] = "train-only"
    return t
