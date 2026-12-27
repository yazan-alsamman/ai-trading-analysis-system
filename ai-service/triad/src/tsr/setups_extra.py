"""Extra gold setups: opening-range breakouts (ORB) and post-news drift.

Both return event tables in the same shape as setups.level_events, so the v1.2 order/feature/simulation
path can be reused. `i` is the signal bar: the decision is made at its close and entry is at the
next bar's open.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SESSIONS = {
    "LDN": ("Europe/London", 8 * 60),        # London open 08:00 local
    "NY": ("America/New_York", 9 * 60 + 30),  # US cash open 09:30 local
}


def orb_events(bars: pd.DataFrame, session: str, window: int, max_after: int = 180) -> pd.DataFrame:
    """First M1 close above the opening-range high (BUY) / below its low (SELL) within `max_after`
    minutes after the range window ends. The range uses bars [open, open+window) only."""
    tz, open_min = SESSIONS[session]
    loc = bars.index.tz_convert(tz)
    mod = loc.hour * 60 + loc.minute
    date = loc.tz_localize(None).normalize()
    in_win = (mod >= open_min) & (mod < open_min + window)
    after = (mod >= open_min + window) & (mod < open_min + window + max_after)
    rng = bars[in_win].groupby(date[in_win]).agg(hi=("high", "max"), lo=("low", "min"), n=("high", "size"))
    rng = rng[rng.n >= window * 0.8]  # skip holidays / thin opens
    hi = rng.hi.reindex(date).to_numpy()
    lo = rng.lo.reindex(date).to_numpy()
    c = bars["close"].to_numpy()
    rows = []
    for kind, cond, lvl in (("break_up", (c > hi) & after, hi), ("break_down", (c < lo) & after, lo)):
        idx = np.flatnonzero(cond)
        if len(idx):
            first = pd.Series(idx).groupby(date[idx]).min().to_numpy()
            rows.append(pd.DataFrame({"i": first, "kind": kind, "level": lvl[first]}))
    ev = pd.concat(rows, ignore_index=True)
    ev["group"] = f"ORB_{session}{window}"
    ev["level_col"] = ev["group"]
    ev["range_atr_ref"] = (hi - lo)[ev.i.to_numpy()]
    return ev.sort_values("i").reset_index(drop=True)


def news_events(bars: pd.DataFrame, cal: pd.DataFrame, wait: int, min_importance: int = 3,
                currencies=("USD",)) -> pd.DataFrame:
    """At each high-importance USD release time T, look at the move from the close before T to the close
    of the bar ending at T+wait. Trade in the direction of that move. The signal bar is the bar starting at
    T+wait−1 (it closes at T+wait). The released numbers are known by then."""
    ev = cal[cal.currency.isin(currencies) & (cal.importance >= min_importance)].copy()
    usd_imp = np.select([ev.impact == 1, ev.impact == 2], [1, -1], 0)
    ev = ev.assign(usd_imp=usd_imp)
    g = ev.groupby("ts").agg(n_events=("event", "size"), usd_impact=("usd_imp", "sum"),
                             lead_event=("event", "first"), lead_id=("event_id", "first")).reset_index()
    idx = bars.index
    t0 = pd.DatetimeIndex(g.ts)
    j0 = idx.searchsorted(t0)                       # bar that starts at release time
    i = idx.searchsorted(t0 + pd.Timedelta(minutes=wait - 1))
    ok = (j0 > 0) & (i < len(idx))
    ok[ok] = (idx[j0[ok]] == t0[ok]) & (idx[i[ok]] == t0[ok] + pd.Timedelta(minutes=wait - 1))
    g, j0, i = g[ok].reset_index(drop=True), j0[ok], i[ok]
    c = bars["close"].to_numpy()
    pre = c[j0 - 1]
    move = c[i] - pre
    out = pd.DataFrame({"i": i, "kind": np.where(move >= 0, "break_up", "break_down"), "level": pre,
                        "move": move, "n_events": g.n_events, "usd_impact": np.sign(g.usd_impact),
                        "lead_event": g.lead_event, "lead_id": g.lead_id, "release_ts": g.ts})
    out["group"] = f"NEWS{wait}"
    out["level_col"] = out["group"]
    return out[out.move != 0].reset_index(drop=True)
