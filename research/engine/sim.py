"""Trade simulator on M1 bars.

Price model
- Bars are BID prices. ASK = bid + bar spread (Raw spread + safety).
- Long: enters at ask, exits at bid. Short: enters at bid, exits at ask.
- Commission per ounce (round trip) is charged on every closed portion.

R
- R_px = money lost per ounce if the initial stop is hit (stop distance from
  the fill + commission). A full stop = -1R (minus slippage). Lot size later
  uses the same number: lots = risk$ / (R_px * 100).

Conservative rules inside one M1 bar (no tick data on the Raw account)
1. A gap past the stop at the bar open fills at the open.
2. If stop and target (or partial level) are both inside the bar, the stop wins.
3. Break-even / trailing moves computed from a bar apply from the NEXT bar.
4. Time exits (session flat, Friday, news, time stop, max bars) fill at the bar close.

One position at a time per run. A signal decided at bar i can fill from bar
i+1; signals that arrive while a trade is open are skipped.
"""
from dataclasses import dataclass, field, asdict
import math

import numpy as np
import pandas as pd

from .config import FORBIDDEN_ENTRY, Costs
from .data import Arrays


@dataclass
class Manage:
    be_at_r: float | None = None        # move stop to break-even after +X R (net)
    be_lock_r: float = 0.0              # ... and lock this much R
    trail_start_r: float | None = None  # start trailing after +X R (net)
    trail_atr: float = 1.0              # trail distance = trail_atr * signal atr
    partial_at_r: float | None = None   # close part at +X R (net)
    partial_frac: float = 0.5
    time_stop_bars: int | None = None   # after N bars, exit if best < time_stop_min_r
    time_stop_min_r: float = 0.0
    max_bars: int | None = None         # hard exit after N bars
    flat_minute: int | None = 23 * 60 + 45   # close everything at this server minute
    friday_flat_minute: int | None = 23 * 60 + 30
    exit_on_gap_min: int = 30           # close at bar close if the next bar is > N min away
    news_policy: str = "none"           # before a category-A event: none | close | be
    news_lead_min: int = 15


SIGNAL_COLUMNS = ["bar", "side", "kind", "price", "sl", "tp", "expiry", "atr", "tag", "grade"]


def _forbidden(mod: int) -> bool:
    a, b = FORBIDDEN_ENTRY
    return (mod >= a or mod < b) if a > b else (a <= mod < b)


def simulate(arr: Arrays, signals: pd.DataFrame, manage: Manage, costs: Costs) -> pd.DataFrame:
    """signals: DataFrame with SIGNAL_COLUMNS (see strategies/base.py)."""
    n = len(arr.open)
    comm, slip = costs.comm_px, costs.slip_px
    max_sp = costs.max_spread_pts * 0.01
    trades = []
    busy_until = -1
    sig = signals.sort_values("bar")

    for s in sig.itertuples(index=False):
        i = int(s.bar)
        if i <= busy_until or i + 1 >= n:
            continue
        side = int(s.side)
        expiry = int(s.expiry) if not pd.isna(s.expiry) else 1

        # ---------------- entry
        fill = None
        j = i + 1
        last = min(i + expiry, n - 1)
        while j <= last:
            if arr.blocked[j] or _forbidden(arr.mod[j]) or arr.spread[j] > max_sp:
                break                                   # order cancelled
            sp, o, h, l = arr.spread[j], arr.open[j], arr.high[j], arr.low[j]
            if s.kind == "market":
                fill = (o + sp + slip) if side > 0 else (o - slip)
            elif s.kind == "stop":
                p = s.price
                if side > 0 and h + sp >= p:
                    fill = max(p, o + sp) + slip
                elif side < 0 and l <= p:
                    fill = min(p, o) - slip
            elif s.kind == "limit":
                p = s.price
                if side > 0 and l + sp <= p:
                    fill = min(p, o + sp)
                elif side < 0 and h >= p:
                    fill = max(p, o)
            if fill is not None:
                break
            j += 1
        if fill is None:
            continue

        sl0 = float(s.sl)
        dist = (fill - sl0) if side > 0 else (sl0 - fill)
        if not dist > 0:
            continue                                    # stop on the wrong side of the fill
        r_px = dist + comm
        tp = float(s.tp) if not pd.isna(s.tp) else math.nan
        atr_ref = float(s.atr) if not pd.isna(s.atr) else math.nan

        def net_r(price: float) -> float:                 # net R if closed at this exit-side price
            return (side * (price - fill) - comm) / r_px

        def level(r: float) -> float:                     # exit-side price where net R == r
            return fill + side * (comm + r * r_px)

        sl = sl0
        remaining = 1.0
        realized = 0.0                                  # sum of frac * net pnl per ounce
        partial_done = manage.partial_at_r is None
        best = -math.inf                                # best net R seen (exit side)
        worst = math.inf
        reason = None
        exit_px = None
        k = j
        moved = False
        while k < n:
            sp, o, h, l, c = arr.spread[k], arr.open[k], arr.high[k], arr.low[k], arr.close[k]
            # exit-side prices this bar
            if side > 0:
                ex_o, ex_hi, ex_lo, ex_c = o, h, l, c
            else:
                ex_o, ex_hi, ex_lo, ex_c = o + sp, h + sp, l + sp, c + sp
            fav = ex_hi if side > 0 else ex_lo           # most favorable exit price in bar
            adv = ex_lo if side > 0 else ex_hi           # most adverse exit price in bar
            mid_bar_fill = (k == j and s.kind != "market")

            # 1. gap through stop at open
            if k > j and ((side > 0 and ex_o <= sl) or (side < 0 and ex_o >= sl)):
                exit_px, reason = ex_o - side * slip, "stop_gap"
            # 2. stop inside bar (wins over target)
            elif (side > 0 and adv <= sl) or (side < 0 and adv >= sl):
                exit_px, reason = sl - side * slip, ("stop_moved" if moved else "sl")
            else:
                # 3. partial
                if not partial_done and not mid_bar_fill:
                    lv = level(manage.partial_at_r)
                    if (side > 0 and fav >= lv) or (side < 0 and fav <= lv):
                        px = (max(lv, ex_o) if side > 0 else min(lv, ex_o)) if k > j else lv
                        frac = manage.partial_frac
                        realized += frac * ((px - fill) * side - comm)
                        remaining -= frac
                        partial_done = True
                # 4. target
                if not math.isnan(tp) and not mid_bar_fill:
                    if (side > 0 and fav >= tp) or (side < 0 and fav <= tp):
                        px = (max(tp, ex_o) if side > 0 else min(tp, ex_o)) if k > j else tp
                        exit_px, reason = px, "tp"
            if exit_px is not None:
                break

            # 5. update stats and trailing / break-even (apply from next bar)
            best = max(best, net_r(fav))
            worst = min(worst, net_r(adv))
            if manage.be_at_r is not None and best >= manage.be_at_r:
                new = level(manage.be_lock_r)
                if (side > 0 and new > sl) or (side < 0 and new < sl):
                    sl, moved = new, True
            if manage.trail_start_r is not None and best >= manage.trail_start_r and not math.isnan(atr_ref):
                extreme = fill + side * (best * r_px + comm)   # best exit-side price so far
                new = extreme - side * manage.trail_atr * atr_ref
                if (side > 0 and new > sl) or (side < 0 and new < sl):
                    sl, moved = new, True

            # 6. time-based exits at bar close
            held = k - j + 1
            nxt_gap = (k + 1 >= n) or ((arr.time[k + 1] - arr.time[k]) > np.timedelta64(manage.exit_on_gap_min, "m"))
            if manage.flat_minute is not None and arr.mod[k] >= manage.flat_minute:
                reason = "session"
            elif manage.friday_flat_minute is not None and arr.dow[k] == 4 and arr.mod[k] >= manage.friday_flat_minute:
                reason = "friday"
            elif nxt_gap:
                reason = "gap"
            elif manage.news_policy != "none" and arr.mins_to_a[k] <= manage.news_lead_min:
                if manage.news_policy == "close" or net_r(ex_c) <= 0:
                    reason = "news"
                else:
                    new = level(0.0)
                    if (side > 0 and new > sl) or (side < 0 and new < sl):
                        sl, moved = new, True
            elif manage.max_bars is not None and held >= manage.max_bars:
                reason = "max_bars"
            elif manage.time_stop_bars is not None and held >= manage.time_stop_bars and best < manage.time_stop_min_r:
                reason = "time_stop"
            if reason is not None:
                exit_px = ex_c
                break
            k += 1

        if exit_px is None:                              # ran out of data
            k, exit_px, reason = n - 1, (arr.close[-1] if side > 0 else arr.close[-1] + arr.spread[-1]), "end"
        realized += remaining * ((exit_px - fill) * side - comm)
        best = max(best, net_r(exit_px)) if best > -math.inf else net_r(exit_px)
        worst = min(worst, net_r(exit_px))
        trades.append({
            "signal_time": arr.time[i], "entry_time": arr.time[j], "exit_time": arr.time[k],
            "side": side, "entry": fill, "exit": exit_px, "sl0": sl0, "tp": tp,
            "r_px": r_px, "pnl_px": realized, "r": realized / r_px,
            "mfe_r": best, "mae_r": worst, "bars": k - j + 1, "reason": reason,
            "tag": s.tag, "grade": s.grade,
        })
        busy_until = k

    return pd.DataFrame(trades)
