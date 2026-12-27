"""Engine features for decision points (docs/ENGINE_DESIGN.md §2.3).

context   v1.2's market-context features without the level-specific ones (group, break_strength, breaks_before
          move to the event block): side, time, volatility regime and ATR ratios, day range / move, trend H1/H4,
          candle body, tick volume, spread, momentum 15/60/240, position in the prior day.
level map side-signed distance (H1 ATR, capped at 5) to the nearest 2 known levels ahead and the nearest 2 behind.
short vol range of the last 15 / 60 minutes ÷ H1 ATR (bar data only, no ticks).
The daily range forecast (walk-forward ridge) is added in E2.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..features import LEVEL_COLS


def context_features(a: dict[str, np.ndarray], i: np.ndarray, side: np.ndarray) -> pd.DataFrame:
    s = side.astype("float64")
    c, o, h, l = a["close"][i], a["open"][i], a["high"][i], a["low"][i]
    ah1, am1, ad1 = a["atr_h1"][i], a["atr_m1"][i], a["atr_d1"][i]
    f = pd.DataFrame({
        "side": side, "hour": a["hour"][i], "dow": a["dow"][i], "mins": a["mins"][i],
        "vol_regime": a["vol_regime"][i],
        "m1_vs_h1_atr": am1 / ah1,
        "h1_vs_d1_atr": ah1 / ad1,
        "day_range_rel": (a["day_high"][i] - a["day_low"][i]) / ad1,
        "day_move": s * (c - a["day_open"][i]) / ad1,
        "prev_day_ret": s * a["prev_day_ret"][i] / ad1,
        "trend_h1": s * (c - a["ema50_h1"][i]) / ah1,
        "trend_h4": s * (c - a["ema20_h4"][i]) / ad1,
        "slope_h4": s * (a["ema20_h4"][i] - a["ema20_h4_prev"][i]) / ah1,
        "candle_body": s * (c - o) / np.maximum(h - l, 1e-9),
        "tickvol_rel": a["tickvol_rel"][i],
        "spread_rel": a["spread_rel"][i],
    })
    for n in (15, 60, 240):
        f[f"mom_{n}"] = s * (c - a[f"close_lag{n}"][i]) / ah1
    pdh, pdl = a["pdh"][i], a["pdl"][i]
    pos = (c - pdl) / np.maximum(pdh - pdl, 1e-9)
    f["pos_in_prev_day"] = np.where(s > 0, pos, 1 - pos)
    # level map
    lv_mat = np.column_stack([a[col][i] for col in LEVEL_COLS])
    d = (lv_mat - c[:, None]) * s[:, None] / ah1[:, None]          # > 0 ahead of the trade, < 0 behind
    ahead = np.where(d > 0, d, np.inf)
    behind = np.where(d < 0, -d, np.inf)
    ahead.sort(axis=1)
    behind.sort(axis=1)
    for k in (0, 1):
        f[f"ahead_{k + 1}"] = np.minimum(ahead[:, k], 5.0)
        f[f"behind_{k + 1}"] = np.minimum(behind[:, k], 5.0)
    # short-horizon realised range
    f["rng_15"] = a["rng_15"][i] / ah1
    f["rng_60"] = a["rng_60"][i] / ah1
    return f


def add_range_arrays(a: dict[str, np.ndarray], bars: pd.DataFrame) -> dict[str, np.ndarray]:
    """Rolling 15 / 60-minute high-low range (causal, includes the current bar)."""
    for n in (15, 60):
        a[f"rng_{n}"] = (bars.high.rolling(n).max() - bars.low.rolling(n).min()).to_numpy()
    return a


def row_features(a: dict[str, np.ndarray], pts: pd.DataFrame) -> pd.DataFrame:
    """Full feature matrix for decision points from points.decision_points (event block columns kept)."""
    ctx = context_features(a, pts.i.to_numpy(), pts.side.to_numpy())
    block = pts.drop(columns=["i", "side"]).reset_index(drop=True)
    return pd.concat([ctx.reset_index(drop=True), block], axis=1)
