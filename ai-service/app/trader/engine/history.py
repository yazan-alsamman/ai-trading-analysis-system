"""The engine's one input model (decision 69, design rule 1): a normalised trade history and an
optional price source clipped at the history's last close.

Everything the features and detectors read is here. The milestone-1 parser output is converted
into it (``engine.convert``) and the synthetic generator (a later step) produces exactly the same
structure, so no feature depends on a field only real reports or only synthetic traders have
(decision 83).

Times. ``open_time`` and ``close_time`` are on the history's own clock (the account's server
clock, naive), which every report has; gaps, hold times, days and hours use it. ``open_utc`` and
``close_utc`` are naive UTC when the clock's offset is known, else None; only what needs real time
(prices, the economic calendar, sessions) uses them, and says so when they are missing.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Literal, Protocol

Side = Literal["buy", "sell"]
FlowKind = Literal["deposit", "withdrawal", "adjustment"]
MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class StopChange:
    """One recorded stop modification. No version-1 feature reads it (decision 83: MT5 History
    Reports carry the stop at entry and at closing, not the changes in between)."""

    time: datetime
    stop: float | None


@dataclass(frozen=True)
class Trade:
    """One closed position. Money is in the account currency; prices are the fills."""

    trade_id: str
    side: Side
    volume: float  # lots
    open_time: datetime
    close_time: datetime
    entry_price: float
    exit_price: float
    # The stop and target placed with the opening order. ``initial_known`` is False when the
    # source cannot tell them (then both are None and mean "unknown", not "none").
    initial_known: bool
    sl_initial: float | None
    tp_initial: float | None
    sl_final: float | None  # in force at closing
    tp_final: float | None
    commission: float  # commission and fees, signed as charged (a cost is negative)
    swap: float
    net_pnl: float  # profit + commission + swap
    open_utc: datetime | None = None
    close_utc: datetime | None = None
    stop_changes: tuple[StopChange, ...] | None = None  # None: not recorded
    source: Literal["manual", "ea"] | None = None  # None: the source does not say

    @property
    def direction(self) -> int:
        return 1 if self.side == "buy" else -1

    @property
    def hold_minutes(self) -> float:
        return (self.close_time - self.open_time).total_seconds() / 60

    @property
    def stop_at_entry(self) -> bool | None:
        """True / False when known; None when the opening order is unknown."""
        return (self.sl_initial is not None) if self.initial_known else None

    @property
    def had_stop(self) -> bool | None:
        """Whether a stop existed at any recorded moment (at entry or at closing). A final stop
        proves there was one; no stop at entry and none at closing proves there was none."""
        if self.sl_final is not None or self.sl_initial is not None:
            return True
        return False if self.initial_known else None


@dataclass(frozen=True)
class CashFlow:
    """A balance change that is not one of the history's trades: a deposit, a withdrawal, or an
    adjustment (another symbol's closed trade, a correction)."""

    time: datetime  # history clock
    amount: float  # signed
    kind: FlowKind


@dataclass(frozen=True)
class History:
    trades: tuple[Trade, ...]  # closed positions, by open time then id
    currency: str
    contract_size: float | None  # units per lot (gold: 100 oz); None if unknown
    starting_balance: float | None  # before the first trade and cash flow
    cash_flows: tuple[CashFlow, ...] = ()
    symbol: str = "XAUUSD"
    issues: tuple[str, ...] = field(default=())  # data problems found by ``normalise``

    @property
    def money_from_prices(self) -> bool:
        """Whether a price distance can be turned into account money (gold is quoted in USD)."""
        return self.currency == "USD" and bool(self.contract_size)


def _stop_on_loss_side(t: Trade) -> bool:
    return t.sl_initial is None or t.direction * (t.entry_price - t.sl_initial) > 0


def normalise(
    trades: Sequence[Trade],
    *,
    currency: str,
    contract_size: float | None,
    starting_balance: float | None,
    cash_flows: Sequence[CashFlow] = (),
    symbol: str = "XAUUSD",
) -> History:
    """The one way to build a History, for parsed reports and synthetic traders alike.

    Trades are sorted by open time, then id. A stop at entry on the wrong side of the entry is a
    data error for that trade (guide 2.4): its opening stop and target become unknown, and the
    problem is counted in ``issues``."""
    issues: list[str] = []
    cleaned = []
    for t in trades:
        if t.close_time < t.open_time:
            raise ValueError("A trade closes before it opens.")
        if t.initial_known and not _stop_on_loss_side(t):
            t = replace(t, initial_known=False, sl_initial=None, tp_initial=None)
            issues.append(f"stop_wrong_side:{t.trade_id}")
        cleaned.append(t)
    cleaned.sort(key=lambda t: (t.open_time, t.trade_id))
    flows = tuple(sorted(cash_flows, key=lambda f: f.time))
    return History(
        tuple(cleaned), currency, contract_size, starting_balance, flows, symbol, tuple(issues)
    )


# --- prices ---------------------------------------------------------------------------------


class Bar(Protocol):
    time: datetime  # UTC, of its open
    open: float
    high: float
    low: float
    close: float
    spread: float  # price units, the lowest in the bar


class CandleReader(Protocol):
    max_window: timedelta

    def get_m1(self, start_utc: datetime, end_utc: datetime) -> list: ...

    def covers(self, start_utc: datetime, end_utc: datetime) -> bool: ...


class FutureAccessError(RuntimeError):
    """A request for a price after the history's last close (design rule 2)."""


def floor_minute(when: datetime) -> datetime:
    return when.replace(second=0, microsecond=0)


class ClippedPrices:
    """M1 bars that had CLOSED by the history's last close, and nothing later.

    ``limit`` is the start of the minute of the last close: every bar that opens before it has
    closed by then. A request reaching past it raises FutureAccessError (so the hidden future
    window of decision 73 can never be read by a feature). Long requests are split into the inner
    source's maximum window."""

    def __init__(self, source: CandleReader, last_close_utc: datetime) -> None:
        self._source = source
        self.limit = floor_minute(last_close_utc)

    def m1(self, start_utc: datetime, end_utc: datetime) -> list:
        """Bars that open in [start, end)."""
        if end_utc > self.limit:
            raise FutureAccessError("A price after the history's last close was requested.")
        if end_utc <= start_utc:
            return []
        bars, step, cursor = [], self._source.max_window, start_utc
        while cursor < end_utc:
            stop = min(cursor + step, end_utc)
            bars.extend(self._source.get_m1(cursor, stop))
            cursor = stop
        return bars

    def covers(self, start_utc: datetime, end_utc: datetime) -> bool:
        return end_utc <= self.limit and self._source.covers(start_utc, end_utc)


def clip(source: CandleReader | None, history: History) -> ClippedPrices | None:
    """The price source a history may read: None without a source or without real (UTC) times."""
    closes = [t.close_utc for t in history.trades if t.close_utc is not None]
    if source is None or not closes:
        return None
    # With a partly resolved clock the latest KNOWN close is used: it is never later than the
    # history's real last close, so the clip can only be stricter.
    return ClippedPrices(source, max(closes))
