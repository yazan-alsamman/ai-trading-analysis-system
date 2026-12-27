"""COMPRESS rebuilt through 2026-11 (plan MODEL_POOLS_PLAN v1.1).
Rule re-implemented from the trial-10 family description (not copied): the previous 60 M1 bars span at most 0.6 x ATR_H1(24);
the first close above their high (buy) / below their low (sell); per side a 60-minute cool-down; allowed minutes =
30 min after 18:00 NY up to 10 min before 16:00 NY (the old 'okm' window). Decision at the close of minute m."""
from __future__ import annotations

import numpy as np
import pandas as pd


def compress(b: pd.DataFrame, look: int = 60, width: float = 0.6, cool: int = 60) -> pd.DataFrame:
    h, l, c, a = (b[k].to_numpy(np.float64) for k in ("high", "low", "close", "atr"))
    hi = pd.Series(h).shift(1).rolling(look).max().to_numpy()
    lo = pd.Series(l).shift(1).rolling(look).min().to_numpy()
    mins = (b["ny_mod"].to_numpy() - 18 * 60) % 1440
    ok = (mins >= 30) & (mins < 22 * 60 - 10) & np.isfinite(a)
    with np.errstate(invalid="ignore"):
        tight = (hi - lo) <= width * a
        up, dn = ok & tight & (c > hi), ok & tight & (c < lo)
    out = []
    for mask, s in ((up, 1), (dn, -1)):
        last = -10 ** 9
        for i in np.flatnonzero(mask):
            if i - last >= cool:
                out.append((i, s))
                last = i
    d = pd.DataFrame(out, columns=["m", "side"]).sort_values(["m", "side"])
    return d.drop_duplicates("m", keep="first").reset_index(drop=True)     # one side per minute, as in trial 10
