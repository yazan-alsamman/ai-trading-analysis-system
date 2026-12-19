"""Level events turned into orders.

FADE:  a resting limit order at the level, against the approach direction. The order is stamped on
       the bar before the touch, using only information known then; it fills only if price trades there.
BREAK: a bar closes through the level; enter with the break at the next bar's open.
Only the first event per (trading day, level, value, kind) is kept.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .levels import day_end_utc

LEVEL_GROUPS = {
    "PD": ["pdh", "pdl"],
    "PW": ["pwh", "pwl"],
    "ASIA": ["ash", "asl"],
    "H4": ["h4h", "h4l"],
    "ROUND": ["rnd_up", "rnd_dn"],
}


def level_events(bars: pd.DataFrame, lv: pd.DataFrame, min_mins: int = 30,
                 max_mins: int = 22 * 60) -> pd.DataFrame:
    """One row per first touch / first close-through of every level column."""
    c_prev = bars["close"].shift().to_numpy()
    c, h, l = bars["close"].to_numpy(), bars["high"].to_numpy(), bars["low"].to_numpy()
    mins = lv["mins"].to_numpy()
    ok = (mins >= min_mins) & (mins < max_mins)
    rows = []
    for group, cols in LEVEL_GROUPS.items():
        for col in cols:
            L = lv[col].to_numpy()
            kinds = {
                "touch_from_below": (c_prev < L) & (h >= L),
                "touch_from_above": (c_prev > L) & (l <= L),
                "break_up": (c_prev < L) & (c > L),
                "break_down": (c_prev > L) & (c < L),
            }
            for kind, mask in kinds.items():
                i = np.flatnonzero(mask & ok)
                i = i[i > 0]
                if len(i):
                    rows.append(pd.DataFrame({"i": i, "group": group, "level_col": col,
                                              "level": L[i], "kind": kind}))
    ev = pd.concat(rows, ignore_index=True)
    ev["day"] = lv["day"].to_numpy()[ev["i"]]
    ev = ev.sort_values("i").drop_duplicates(["day", "level_col", "kind", "level"], keep="first")
    return ev.reset_index(drop=True)


def make_orders(bars: pd.DataFrame, ev: pd.DataFrame, archetype: str, sl_dist: np.ndarray | pd.Series,
                tp_r: float, time_stop_bars: int = 0, **mgmt) -> pd.DataFrame:
    """sl_dist: per-bar stop distance array (aligned to bars), read at the signal bar."""
    idx = bars.index
    sl_arr = np.asarray(sl_dist, dtype="float64")
    if archetype == "fade":
        e = ev[ev.kind.str.startswith("touch")]
        side = np.where(e.kind == "touch_from_below", -1, 1)
        sig_i = e.i.to_numpy() - 1  # order rests from the bar before the touch
        o = pd.DataFrame({"ts": idx[sig_i], "side": side, "entry_type": "limit",
                          "entry_price": e.level.to_numpy(), "expiry_bars": 1})
    elif archetype == "break":
        e = ev[ev.kind.str.startswith("break")]
        side = np.where(e.kind == "break_up", 1, -1)
        sig_i = e.i.to_numpy()
        o = pd.DataFrame({"ts": idx[sig_i], "side": side, "entry_type": "market"})
    else:
        raise ValueError(archetype)
    o["sl_dist"] = sl_arr[sig_i]
    o["tp_r"] = tp_r
    o["time_stop_bars"] = time_stop_bars
    o["force_exit_ts"] = day_end_utc(e.day.to_numpy())
    for k, v in mgmt.items():
        o[k] = v
    o["group"], o["level_col"], o["kind"] = e.group.to_numpy(), e.level_col.to_numpy(), e.kind.to_numpy()
    o["level"], o["sig_i"] = e.level.to_numpy(), sig_i
    o["day"] = e.day.to_numpy()
    o["eid"] = e.index.to_numpy()  # row label of the event table, for joining extra event columns
    return o[np.isfinite(o.sl_dist)].reset_index(drop=True)
