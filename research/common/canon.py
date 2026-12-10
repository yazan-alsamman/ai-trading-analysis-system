"""Canonical LEVELS candidates (2026-12-09). Rules fixed before looking at any result.

tsr sorts events with an unstable sort, so breaks in the same minute (~24% of candidates) come out in an order that
depends on how much data was loaded. Two things then move:
  1. the feature `breaks_before` (cumcount within the day): simultaneous breaks get 0,1,2... in an arbitrary order;
  2. the row order, and LightGBM's row subsampling picks different rows -> a different yearly model.
(~200 of ~1460 book trades moved between trial 11 and trial 12.) Fix:
  1. `breaks_before` = breaks of the day in EARLIER minutes (all breaks of the same minute share the group's minimum,
     i.e. "how many breaks happened before this minute" - the only definition a live service can know);
  2. rows ordered by entry_idx, side, level_col, level (stable).
tsr itself is not changed (read-only).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

KEY = ["entry_idx", "side", "level_col", "level"]


def canonical(t: pd.DataFrame, X: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    assert len(t) == len(X)
    assert not t.duplicated(KEY).any(), "canonical key not unique"
    o = np.lexsort([t[c].to_numpy() for c in reversed(KEY)])     # last key = primary in lexsort
    t, X = t.iloc[o].reset_index(drop=True), X.iloc[o].reset_index(drop=True).copy()
    bb = X["breaks_before"].groupby(t["entry_idx"].to_numpy()).transform("min")
    X["breaks_before"] = bb.to_numpy().astype(X["breaks_before"].dtype)
    if "breaks_before" in t:
        t = t.assign(breaks_before=X["breaks_before"].to_numpy())
    return t, X
