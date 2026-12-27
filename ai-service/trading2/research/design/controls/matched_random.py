"""Control arms built from a structured candidate table (controls prototype).

All functions take the shared candidate interface (one row per candidate):
    event_id, t, pos, setup, side, entry_kind, entry_price, sl, tp, max_bars, atr_ref, ev_*
and return rows in the same interface, plus control columns:
    arm, rep, src_event_id, is_control
`ev_*` columns are set to NaN in every control arm that moves an event in time
(they describe a setup that did not happen there). Labels are NOT produced here:
every arm goes through the same shared labeler and the same feature builder.

Geometry is carried in ATR units relative to the decision-bar close:
    entry_off = side * (entry_price - close[pos]) / atr_ref     (0 for market)
    sl_off    = side * (entry_price - sl) / atr_ref            (> 0)
    tp_off    = side * (tp - entry_price) / atr_ref            (> 0, NaN if no target)
and rebuilt at the new bar with the SAME atr_ref definition evaluated there
(the caller passes `atr_at`, an array aligned with the M1 bars).

Arms
- matched_random(...)   arm B: random decision bars, same stratum, same side/kind/geometry
- time_shift(...)       arm E: the same events moved by k M1 bars
- side_flip(...)        arm F: the same events with the opposite side, mirrored geometry
- balance_report(...)   standardized mean differences between arms (matching check)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from engine.config import PERIODS as _P  # noqa: E402
HOLDOUT_START = _P["HOLDOUT"][0]

DEFAULT_STRATA = ("ym", "dow", "hour", "grid")          # primary random arm
DAY_STRATA = ("date", "hour", "grid")                    # day-matched sensitivity arm
FALLBACKS = (("yq", "dow", "hour", "grid"), ("ym", "hour", "grid"), ("ym", "grid"))


def eligible_mask(bars: pd.DataFrame, max_spread_px: float = 0.60, atr_at: np.ndarray | None = None) -> np.ndarray:
    """Default eligibility of a DECISION bar p (entry from p+1). Structured generators must
    use the same rule (or pass their own mask here) or the arms are not comparable.
    p+1 must exist, be the next minute, not news-blocked, not in 23:00-01:00, spread ok."""
    n = len(bars)
    t = bars.index.to_numpy().astype("datetime64[m]").astype(np.int64)
    nxt_ok = np.zeros(n, bool)
    nxt_ok[:-1] = (t[1:] - t[:-1]) == 1
    mod = bars["mod"].to_numpy()
    forb = (mod >= 23 * 60) | (mod < 60)
    blocked = bars["entry_blocked"].to_numpy(bool) if "entry_blocked" in bars else np.zeros(n, bool)
    sp = bars["spread_px"].to_numpy(float)
    e = np.zeros(n, bool)
    e[:-1] = nxt_ok[:-1] & ~blocked[1:] & ~forb[1:] & (sp[1:] <= max_spread_px)
    if atr_at is not None:
        e &= np.isfinite(atr_at) & (atr_at > 0)
    return e


def _keys(times: pd.DatetimeIndex, grid: int) -> pd.DataFrame:
    return pd.DataFrame({
        "ym": times.year * 100 + times.month,
        "yq": times.year * 10 + times.quarter,
        "date": times.normalize().asi8 // 86_400_000_000_000,
        "dow": times.dayofweek,
        "hour": times.hour,
        "grid": times.minute % grid,
    })


def geometry(events: pd.DataFrame, close: np.ndarray) -> pd.DataFrame:
    """Event geometry in ATR units (see module doc)."""
    s = events["side"].to_numpy(float)
    a = events["atr_ref"].to_numpy(float)
    ep = events["entry_price"].to_numpy(float)
    c = close[events["pos"].to_numpy(int)]
    g = pd.DataFrame(index=events.index)
    g["entry_off"] = np.where(events["entry_kind"].to_numpy() == "market", 0.0, s * (ep - c) / a)
    g["sl_off"] = s * (ep - events["sl"].to_numpy(float)) / a
    g["tp_off"] = s * (events["tp"].to_numpy(float) - ep) / a
    if (g["sl_off"] <= 0).any():
        raise ValueError("stop on the wrong side of entry for some events")
    return g


def _rebuild(src: pd.DataFrame, g: pd.DataFrame, new_pos: np.ndarray, side: np.ndarray,
             bars: pd.DataFrame, atr_at: np.ndarray) -> pd.DataFrame:
    close = bars["close"].to_numpy(float)
    a = atr_at[new_pos]
    c = close[new_pos]
    ep = c + side * g["entry_off"].to_numpy() * a
    out = src.copy()
    out["src_event_id"] = src["event_id"].to_numpy()
    out["pos"] = new_pos
    out["t"] = bars.index[new_pos]
    out["side"] = side.astype(int)
    out["atr_ref"] = a
    out["entry_price"] = ep
    out["sl"] = ep - side * g["sl_off"].to_numpy() * a
    out["tp"] = ep + side * g["tp_off"].to_numpy() * a
    for col in [c_ for c_ in out.columns if c_.startswith("ev_")]:
        out[col] = np.nan
    out["is_control"] = True
    return out


def matched_random(events: pd.DataFrame, bars: pd.DataFrame, atr_at: np.ndarray, seed: int, rep: int = 0,
                   strata: tuple = DEFAULT_STRATA, grid: int = 5, eligible: np.ndarray | None = None,
                   exclude_near: int = 0, min_pool: int = 3) -> pd.DataFrame:
    """Arm B. For every structured event pick one random eligible decision bar from the same
    stratum (default: same year-month, weekday, server hour and minute % grid), without
    replacement inside the replicate. Side, entry_kind, setup, max_bars and ATR-unit
    geometry are copied from the event. Count per stratum is identical by construction.
    exclude_near > 0 removes bars within +-exclude_near bars of ANY structured event
    (sensitivity only; the primary arm uses 0 so the null is 'any time')."""
    if (events["t"] >= HOLDOUT_START).any() or bars.index.max() >= HOLDOUT_START:
        raise ValueError("HOLDOUT data passed to the controls generator")
    rng = np.random.default_rng(seed)
    elig = eligible_mask(bars, atr_at=atr_at) if eligible is None else eligible.copy()
    if exclude_near > 0:
        p = events["pos"].to_numpy(int)
        ban = np.zeros(len(bars) + 1, int)
        np.add.at(ban, np.clip(p - exclude_near, 0, len(bars)), 1)
        np.add.at(ban, np.clip(p + exclude_near + 1, 0, len(bars)), -1)
        elig &= np.cumsum(ban)[:-1] == 0
    pool_idx = np.flatnonzero(elig)
    pk = _keys(bars.index[pool_idx], grid)
    ek = _keys(pd.DatetimeIndex(events["t"]), grid)

    new_pos = np.full(len(events), -1)
    level = np.full(len(events), -1)
    todo = np.arange(len(events))
    used = np.zeros(len(bars), bool)
    for li, keys in enumerate((strata,) + FALLBACKS):
        if len(todo) == 0:
            break
        keys = list(keys)
        pool_groups = pd.DataFrame({k: pk[k].to_numpy() for k in keys}).groupby(keys, sort=False).indices
        ev_df = pd.DataFrame({k: ek[k].to_numpy()[todo] for k in keys})
        left = []
        for key, loc in ev_df.groupby(keys, sort=False).indices.items():
            ev_rows = todo[loc].copy()
            cand = pool_groups.get(key)
            if cand is not None:
                cand = pool_idx[cand]
                cand = cand[~used[cand]]
            if cand is None or len(cand) < max(min_pool, len(ev_rows)):
                left.extend(ev_rows.tolist())
                continue
            pick = rng.choice(cand, size=len(ev_rows), replace=False)
            rng.shuffle(ev_rows)
            new_pos[ev_rows] = pick
            used[pick] = True
            level[ev_rows] = li
        todo = np.array(left, int)
    if len(todo):
        raise RuntimeError(f"{len(todo)} events found no eligible random bar")

    g = geometry(events, bars["close"].to_numpy(float))
    out = _rebuild(events, g, new_pos, events["side"].to_numpy(float), bars, atr_at)
    out["arm"] = "B_random"
    out["rep"] = rep
    out["match_level"] = level
    out["event_id"] = [f"B{rep}_{e}" for e in events["event_id"]]
    return out.reset_index(drop=True)


def time_shift(events: pd.DataFrame, bars: pd.DataFrame, atr_at: np.ndarray, k: int,
               eligible: np.ndarray | None = None) -> pd.DataFrame:
    """Arm E. Same events moved by k M1 bars (k < 0 = earlier, diagnostic only; it is not
    tradable). Geometry rebuilt at the new bar. Events whose shifted bar is not eligible
    are dropped (the drop rate is reported)."""
    elig = eligible_mask(bars, atr_at=atr_at) if eligible is None else eligible
    p = events["pos"].to_numpy(int) + k
    ok = (p >= 0) & (p < len(bars))
    ok[ok] &= elig[p[ok]]
    ok[ok] &= (bars.index[p[ok]].normalize() == pd.DatetimeIndex(events["t"][ok]).normalize())  # same day
    ev = events[ok]
    g = geometry(ev, bars["close"].to_numpy(float))
    out = _rebuild(ev, g, p[ok], ev["side"].to_numpy(float), bars, atr_at)
    out["arm"] = f"E_shift{k:+d}"
    out["rep"] = 0
    out["event_id"] = [f"E{k:+d}_{e}" for e in ev["event_id"]]
    out.attrs["drop_rate"] = 1 - ok.mean()
    return out.reset_index(drop=True)


def side_flip(events: pd.DataFrame, bars: pd.DataFrame, atr_at: np.ndarray) -> pd.DataFrame:
    """Arm F. Same bar, opposite side, mirrored ATR-unit geometry around the decision close.
    ev_* features are KEPT (the moment is the same; only the direction changes)."""
    g = geometry(events, bars["close"].to_numpy(float))
    ev_cols = [c for c in events.columns if c.startswith("ev_")]
    out = _rebuild(events, g, events["pos"].to_numpy(int), -events["side"].to_numpy(float), bars, atr_at)
    out[ev_cols] = events[ev_cols].to_numpy()
    out["arm"] = "F_flip"
    out["rep"] = 0
    out["event_id"] = [f"F_{e}" for e in events["event_id"]]
    return out.reset_index(drop=True)


def balance_report(a: pd.DataFrame, b: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Standardized mean difference (|SMD| < 0.1 is the usual balance rule, Austin 2009)
    for numeric columns present in both arms."""
    rows = []
    for c in cols:
        x, y = a[c].astype(float).dropna(), b[c].astype(float).dropna()
        sd = np.sqrt((x.var() + y.var()) / 2)
        rows.append({"col": c, "mean_a": x.mean(), "mean_b": y.mean(),
                     "smd": (x.mean() - y.mean()) / sd if sd > 0 else 0.0})
    return pd.DataFrame(rows)
