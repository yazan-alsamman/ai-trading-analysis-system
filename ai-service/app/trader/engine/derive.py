"""Facts every feature and detector shares, computed once from a History (guide Section 4,
"Notation"). Pure: the same history and price facts give the same result.

    E_i     the account balance just before trade i opens: the starting balance, the cash flows
            and the closed trades' net results up to that moment. Floating results of other open
            trades are NOT included (they need prices); milestone-1 M03 includes them, so the
            engine's risk shares are its own measure.
    risk_i  |entry - initial stop| x contract size x volume, in money, for a trade whose stop at
            entry is known and set.
    proxy   for a trade without a known risk (no stop, or the stop at entry unknown): the median
            risk_i of the trader's stopped trades; if there are none, proxy_atr_multiple x
            ATR(14, H1) at entry x contract size x volume (needs prices).
    R_i     net_i / (risk_i or the proxy).
"""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate
from statistics import median

from app.trader.engine.history import History, Trade


@dataclass(frozen=True)
class Derived:
    history: History
    balance_before: tuple[float | None, ...]  # E_i, by trade index
    balance_before_close: tuple[float | None, ...]  # just before trade i's close
    stop_risk: tuple[float | None, ...]  # risk_i, money
    risk: tuple[float | None, ...]  # risk_i or the proxy
    proxy_used: tuple[bool, ...]
    r: tuple[float | None, ...]
    proxy_basis: str | None  # "median_stop_risk", "atr", or None when no proxy was possible

    @property
    def trades(self) -> tuple[Trade, ...]:
        return self.history.trades


class Balances:
    """The balance after every cash flow and trade close at or before a moment."""

    def __init__(self, history: History) -> None:
        self.start = history.starting_balance
        events = [(f.time, f.amount) for f in history.cash_flows]
        events += [(t.close_time, t.net_pnl) for t in history.trades]
        events.sort(key=lambda e: e[0])
        self.times = [e[0] for e in events]
        self.sums = list(accumulate((e[1] for e in events), initial=0.0))

    def at(self, moment) -> float | None:
        if self.start is None:
            return None
        return self.start + self.sums[bisect_right(self.times, moment)]


def stop_risk(t: Trade, history: History) -> float | None:
    if not history.money_from_prices or t.stop_at_entry is not True:
        return None
    return abs(t.entry_price - t.sl_initial) * history.contract_size * t.volume


def derive(
    history: History, atr_at_entry: dict[str, float] | None = None, settings=None
) -> Derived:
    """``atr_at_entry``: ATR(14, H1) at each priced trade's entry, by trade id (from the price
    facts); ``settings``: the config's [features] table (for proxy_atr_multiple)."""
    trades = history.trades
    balances = Balances(history)
    before = tuple(balances.at(t.open_time) for t in trades)
    # the balance a trade's result lands on: everything up to its close, minus itself
    before_close = tuple(
        None if (b := balances.at(t.close_time)) is None else b - t.net_pnl for t in trades
    )
    risks = [stop_risk(t, history) for t in trades]
    known = [x for x in risks if x is not None and x > 0]
    atr_at_entry = atr_at_entry or {}
    multiple = (settings or {}).get("proxy_atr_multiple", 1.0)
    final, used, basis = [], [], None
    known_median = median(known) if known else None  # once, not per trade (same value)
    for t, own in zip(trades, risks, strict=True):
        if own is not None and own > 0:
            final.append(own)
            used.append(False)
        elif known:
            final.append(known_median)
            used.append(True)
            basis = "median_stop_risk"
        elif history.money_from_prices and t.trade_id in atr_at_entry:
            final.append(multiple * atr_at_entry[t.trade_id] * history.contract_size * t.volume)
            used.append(True)
            basis = basis or "atr"
        else:
            final.append(None)
            used.append(False)
    r = tuple(t.net_pnl / risk if risk else None for t, risk in zip(trades, final, strict=True))
    return Derived(history, before, before_close, tuple(risks), tuple(final), tuple(used), r, basis)
