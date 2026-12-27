"""Events → decision points (docs/ENGINE_DESIGN.md §2.2).

- De-duplication: LEVEL keeps v1.2's rule (already applied by its generator: first break/touch per day, level,
  value, kind; no time cool-down). Every other family: after a kept event, the same (family, type, side) is ignored
  for COOLDOWN_MIN minutes.
- A decision point = (bar i, side) for every side proposed by at least one kept event at bar i.
- Event block (compact): per family an agreement flag (+1 an event proposes this side, −1 only the other side,
  0 none) and the strongest agreeing strength; LEVEL details (group, break/touch, breaks earlier today);
  n_agree, n_oppose, n_events_60m (kept non-control events in the previous 60 minutes, this minute excluded).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .events import FAMILIES

COOLDOWN_MIN = 15
LEVEL_GROUPS = {"PD": 0, "PW": 1, "ASIA": 2, "H4": 3, "ROUND": 4}


def cooldown(ev: pd.DataFrame, index: pd.DatetimeIndex, minutes: int = COOLDOWN_MIN) -> pd.DataFrame:
    lvl = ev[ev.family == "LEVEL"]
    rest = ev[ev.family != "LEVEL"].copy()
    t = index[rest.i.to_numpy()].as_unit("s").asi8 // 60          # minutes since epoch
    rest["_t"] = t
    keep = np.zeros(len(rest), bool)
    for _, g in rest.groupby(["family", "type", "side"], sort=False):
        last = -10 ** 12
        pos = g.index
        for k, tt in zip(pos, g._t.to_numpy()):
            if tt - last >= minutes:
                keep[rest.index.get_loc(k)] = True
                last = tt
    rest = rest[keep].drop(columns="_t")
    return pd.concat([lvl, rest]).sort_values(["i", "family", "type", "side", "strength"], kind="stable") \
        .reset_index(drop=True)


FAMILY_CODE = {f: n for n, f in enumerate(FAMILIES)}


def event_rows(ev: pd.DataFrame, day: np.ndarray, families: list[str] | None = None) -> pd.DataFrame:
    """Design v2.1 (after E1): ONE ROW PER KEPT EVENT, carrying the block of its (minute, side) but its OWN
    strength / level details. A (minute, side) is traded if its best-scoring row passes the threshold (the book
    keeps one trade per entry bar and side, highest score first) — exactly how v1.2 works. Merging same-minute
    events into one row cut v1.2's OOS R per risk from 0.18 to 0.12 (reports/engine_e1_ablation.md)."""
    fams = families or list(FAMILIES)
    ev = ev[ev.family.isin(fams)].reset_index(drop=True)
    pts = decision_points(ev, day, fams).set_index(["i", "side"])
    out = pts.loc[list(zip(ev.i, ev.side))].reset_index()
    for f in fams:
        own = (ev.family == f).to_numpy()
        out.loc[own, f"s_{f}"] = ev.strength.to_numpy()[own]
    is_lvl = (ev.family == "LEVEL").to_numpy()
    out["lvl_group"] = np.where(is_lvl, ev.type.str.split("_").str[0].map(LEVEL_GROUPS).fillna(-1), out.lvl_group)
    out["lvl_is_break"] = np.where(is_lvl, ev.type.str.endswith("break").astype(int), out.lvl_is_break)
    out["row_family"] = ev.family.map(FAMILY_CODE).to_numpy()
    out["row_type"] = (ev.family + ":" + ev.type).map(TYPE_CODE).fillna(-1).to_numpy()
    return out


# fixed vocabulary so codes are identical in backtest and live (unknown type → −1)
TYPE_CODE = {t: n for n, t in enumerate([
    "COMPRESS:NR4W", "COMPRESS:NR7", "COMPRESS:VOLC", "CONTROL:RANDOM", "FLOW:VOTES",
    "IMPULSE:M1_BODY", "IMPULSE:M5_BODY", "IMPULSE:MOVE15", "IMPULSE:MOVE60",
    "LEVEL:ASIA_break", "LEVEL:ASIA_touch", "LEVEL:H4_break", "LEVEL:H4_touch", "LEVEL:PD_break", "LEVEL:PD_touch",
    "LEVEL:PW_break", "LEVEL:PW_touch", "LEVEL:ROUND_break", "LEVEL:ROUND_touch",
    "SESSION:LDN_OPEN15", "SESSION:NEWS_1M", "SESSION:NY_OPEN15", "STRUCTURE:BOS", "STRUCTURE:CHoCH",
    "SWEEP:EQUAL", "SWEEP:SESSION_ASH", "SWEEP:SESSION_ASL", "SWEEP:SESSION_PDH", "SWEEP:SESSION_PDL", "SWEEP:SWING"])}


def decision_points(ev: pd.DataFrame, day: np.ndarray, families: list[str] | None = None) -> pd.DataFrame:
    """ev: kept events (after cooldown). Returns one row per (i, proposed side) with the event block."""
    fams = families or list(FAMILIES)
    ev = ev[ev.family.isin(fams)]
    rows = ev[["i", "side"]].drop_duplicates().sort_values(["i", "side"]).reset_index(drop=True)
    out = rows.copy()
    key = ["i", "side"]
    # per family: agreement flag and strongest agreeing strength
    for f in fams:
        e = ev[ev.family == f]
        agree = e.groupby(key).strength.max().rename(f"s_{f}")
        out = out.join(agree, on=key)
        sides_at_i = e.groupby("i").side.agg(lambda s: set(s))
        has_any = out.i.map(sides_at_i)
        flag = np.zeros(len(out))
        flag[out[f"s_{f}"].notna().to_numpy()] = 1
        other = has_any.notna().to_numpy() & (flag == 0)
        flag[other] = -1
        out[f"f_{f}"] = flag
    # LEVEL details: the strongest agreeing LEVEL event
    lv = ev[ev.family == "LEVEL"].sort_values("strength", ascending=False).drop_duplicates(key)
    lv = lv.assign(lvl_group=lv.type.str.split("_").str[0].map(LEVEL_GROUPS),
                   lvl_is_break=lv.type.str.endswith("break").astype(int))
    out = out.join(lv.set_index(key)[["lvl_group", "lvl_is_break"]], on=key)
    out["lvl_group"] = out.lvl_group.fillna(-1)
    out["lvl_is_break"] = out.lvl_is_break.fillna(-1)
    br = ev[(ev.family == "LEVEL") & ev.type.str.endswith("break")]
    br_i = np.sort(br.i.to_numpy())
    br_day = day[br_i]
    # breaks earlier today (any side), this minute excluded
    before_me = np.searchsorted(br_i, out.i.to_numpy(), side="left")
    day_start = np.searchsorted(br_day, day[out.i.to_numpy()], side="left")
    out["lvl_breaks_before"] = before_me - day_start
    # agreement counts
    n_side = ev.groupby(key).size().rename("n_agree")
    out = out.join(n_side, on=key)
    tot = ev.groupby("i").size()
    out["n_oppose"] = out.i.map(tot).to_numpy() - out.n_agree.to_numpy()
    # activity: kept non-control events in the previous 60 minutes (bars), this minute excluded
    nc = np.sort(ev[ev.family != "CONTROL"].i.to_numpy())
    ii = out.i.to_numpy()
    out["n_events_60m"] = np.searchsorted(nc, ii, side="left") - np.searchsorted(nc, ii - 60, side="left")
    return out
