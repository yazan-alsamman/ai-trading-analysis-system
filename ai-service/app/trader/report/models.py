"""Typed output of the parser.

All times are naive report (broker server) times, exactly as written: no time zone is assumed.
Money is in the account currency. An empty S/L or T/P is ``None``. A field is also ``None`` when
the row was too short to have its cell; ``missing_fields`` names those.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.trader.report.symbols import is_gold_symbol

CloseReason = Literal["sl", "tp", "stop_out", "manual_or_unknown", "close_by"]
# "initial_unknown": the source has no stop at entry, only the one at closing
SlStatus = Literal[
    "none", "added_after_entry", "widened", "tightened", "unchanged", "removed", "initial_unknown"
]
Severity = Literal["info", "warning", "error"]


@dataclass
class Issue:
    code: str
    severity: Severity
    section: str | None
    row: int | None  # 1-based data row within the section
    message: str


@dataclass
class ReportHeader:
    """The owner's name and the full account number are never kept."""

    account_masked: str  # "****" and the last 4 digits
    currency: str
    server: str
    account_type: str  # "demo" or "real"
    margin_mode: str  # "Hedge" or "Netting"
    company: str
    # The trader's local PC clock, not server time: informational only, do not trust it.
    report_date_local: datetime | None


@dataclass(kw_only=True)
class _Row:
    raw_cells: tuple[str, ...] = ()  # the row's cell texts, identity removed
    missing_fields: tuple[str, ...] = ()


class _Symbol:
    symbol: str | None

    @property
    def is_gold(self) -> bool:
        return self.symbol is not None and is_gold_symbol(self.symbol)


@dataclass
class Position(_Row, _Symbol):
    ticket: int | None
    symbol: str | None
    side: str | None  # "buy" or "sell"
    volume: float | None
    open_time: datetime | None
    open_price: float | None
    close_time: datetime | None
    close_price: float | None
    final_sl: float | None
    final_tp: float | None
    commission: float | None
    swap: float | None
    profit: float | None
    comment: str | None = None  # HTML reports only
    # Filled from the Orders and Deals sections.
    fee: float = 0.0
    initial_sl: float | None = None
    initial_tp: float | None = None
    sl_status: SlStatus | None = None  # None: cannot be told from this report
    sl_locks_profit: bool | None = None  # final stop at or beyond entry in the trade's favour
    entry_deals: tuple[int, ...] = ()
    exit_deals: tuple[int, ...] = ()
    close_reason: CloseReason = "manual_or_unknown"
    exit_comment: str = ""  # raw comment of the last exit deal
    # How it was opened: "market", or the pending order's type ("buy limit", "sell stop", ...).
    # Entry time and price are the fill's (the Positions and Deals rows), never the order row's.
    opened_by: str | None = None
    order_placed_time: datetime | None = None  # a pending order's placement time; else None
    # Close By (hedge accounts): the closing order, and the opposite position it closed with
    close_by_order: int | None = None
    close_by_partner: int | None = None
    # Inside a Close By pair MT5 puts the whole pair result on one position and 0 on the other:
    # a position's own P&L is an arbitrary allocation, only the pair's total means anything.
    pair_net_pnl: float | None = None
    pnl_allocation: str | None = None  # "arbitrary_close_by" for such a position

    @property
    def net_pnl(self) -> float | None:
        if self.profit is None or self.commission is None or self.swap is None:
            return None
        return round(self.profit + self.commission + self.swap + self.fee, 2)


@dataclass
class Order(_Row, _Symbol):
    ticket: int | None
    symbol: str | None
    type: str | None  # "buy", "sell limit", ...
    volume_requested: float | None
    volume_filled: float | None
    price: float | None  # None: "market"
    sl: float | None
    tp: float | None
    open_time: datetime | None
    done_time: datetime | None
    state: str | None  # "filled", "canceled"
    comment: str | None


@dataclass
class Deal(_Row, _Symbol):
    ticket: int | None
    time: datetime | None
    symbol: str | None  # empty for balance operations
    type: str | None  # "buy", "sell", "balance", ...
    direction: str | None  # "in", "out", "out_by", "in_out"; empty for balance operations
    volume: float | None
    price: float | None
    order: int | None
    commission: float | None
    fee: float | None
    swap: float | None
    profit: float | None
    balance: float | None
    comment: str | None


@dataclass
class BalanceOperation(_Row):
    """A deal with no symbol: deposit, withdrawal, credit, correction."""

    ticket: int | None
    time: datetime | None
    type: str | None
    amount: float | None
    comment: str | None


@dataclass
class OpenPosition(_Row, _Symbol):
    ticket: int | None
    symbol: str | None
    side: str | None
    volume: float | None
    open_time: datetime | None
    open_price: float | None
    sl: float | None
    tp: float | None
    current_price: float | None
    swap: float | None
    profit: float | None  # floating
    comment: str | None
    # Filled from the Orders and Deals sections.
    initial_sl: float | None = None
    initial_tp: float | None = None
    sl_status: SlStatus | None = None
    sl_locks_profit: bool | None = None
    entry_deals: tuple[int, ...] = ()
    opened_by: str | None = None
    order_placed_time: datetime | None = None

    @property
    def final_sl(self) -> float | None:
        """The stop now in force, under the name a closed position uses."""
        return self.sl


@dataclass
class WorkingOrder(_Row, _Symbol):
    ticket: int | None
    symbol: str | None
    type: str | None
    volume_requested: float | None
    volume_filled: float | None
    price: float | None
    sl: float | None
    tp: float | None
    open_time: datetime | None
    current_price: float | None
    state: str | None
    comment: str | None


@dataclass
class ReportSummary:
    balance: float
    equity: float
    credit: float | None = None
    floating_pl: float | None = None
    margin: float | None = None
    free_margin: float | None = None
    margin_level_pct: float | None = None


@dataclass
class ParsedReport:
    profile: str
    header: ReportHeader
    positions: list[Position]
    orders: list[Order]
    deals: list[Deal]
    balance_operations: list[BalanceOperation]
    open_positions: list[OpenPosition]
    working_orders: list[WorkingOrder]
    summary: ReportSummary | None  # None: the source reports no account figures
    issues: list[Issue] = field(default_factory=list)
    source: str = "mt5_report"
    time_basis: str = "report_server_time"  # what the naive times are
    balance_reported: bool = True  # False: the deals' balances were computed, not read
