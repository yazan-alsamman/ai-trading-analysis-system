"""Candidate 5: the daily-open drift (research/PHASE_A_FINDINGS.md section 2).
Buy shortly after the 01:00 server open, hold a fixed time, protective stop
at a fraction of the daily ATR. Also used as the engine's first end-to-end run;
`entry_minute` lets us run the same rule at other hours as a control."""
import numpy as np
import pandas as pd


def daily_open_drift(bars: pd.DataFrame, entry_minute: int = 60, delay: int = 5, side: int = 1,
                     sl_atr: float = 0.25, tp_atr: float | None = None, days=(0, 1, 2, 3, 4)) -> pd.DataFrame:
    target = entry_minute + delay
    mod = bars["mod"].to_numpy()
    day = bars.index.normalize()
    pos = np.arange(len(bars))
    first = pd.Series(pos, index=bars.index)[(mod >= target) & (mod < target + 5)]
    first = first.groupby(day[first.to_numpy()]).first()        # first fill bar per day
    p = first.to_numpy()
    p = p[p > 0]
    i = p - 1                                                      # decision bar
    ok = np.isin(bars["dow"].to_numpy()[p], days) & (bars.index[p] - bars.index[i] <= pd.Timedelta(minutes=2))
    i = i[ok]
    ref = bars["close"].to_numpy()[i]
    atr_d = bars["atr_d"].to_numpy()[i]
    sl = ref - side * sl_atr * atr_d
    tp = ref + side * tp_atr * atr_d if tp_atr else np.full(len(i), np.nan)
    return pd.DataFrame({"bar": i, "side": side, "kind": "market", "price": np.nan, "sl": sl, "tp": tp,
                         "expiry": 1, "atr": atr_d, "tag": f"open_drift_{entry_minute}", "grade": 1.0})
