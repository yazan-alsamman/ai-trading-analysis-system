"""Typed output of the parser.

``*_time`` fields are naive server time (Europe/Athens), ``*_time_utc`` the same instant as an
aware UTC datetime. Money is in the account currency. An empty S/L or T/P is ``None``.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.report.symbols import is_gold_symbol

Side = Literal["buy", "sell"]
CloseReason = Literal["sl", "tp", "stop_out", "manual_or_unknown"]
SlStatus = Literal["none", "added_after_entry", "widened", "tightened", "unchanged"]


@dataclass
class ReportHeader:
    account_number: str
    currency: str
    server: str
    account_type: str  # "demo" or "real"
    margin_mode: str  # "Hedge" or "Netting"
    company: str
    # The trader's local PC clock, not server time: informational only, do not trust it.
    report_date_local: datetime | None


@dataclass
class Position:
    ticket: int
    symbol: str
    side: Side
    volume: float
    open_time: datetime
    open_time_utc: datetime
    open_price: float
    close_time: datetime
    close_time_utc: datetime
    close_price: float
    final_sl: float | None
    final_tp: float | None
    commission: float
    swap: float
    profit: float
    comment: str | None = None  # HTML reports only
    # Filled from the Orders and Deals sections.
    fee: float = 0.0
    initial_sl: float | None = None
    initial_tp: float | None = None
    sl_status: SlStatus | None = None  # None: the opening order is not in the report
    entry_deals: tuple[int, ...] = ()
    exit_deals: tuple[int, ...] = ()
    close_reason: CloseReason = "manual_or_unknown"
    exit_comment: str = ""  # raw comment of the last exit deal

    @property
    def is_gold(self) -> bool:
        return is_gold_symbol(self.symbol)

    @property
    def net_pnl(self) -> float:
        return round(self.profit + self.commission + self.swap + self.fee, 2)


@dataclass
class Order:
    ticket: int
    symbol: str
    type: str  # "buy", "sell limit", ...
    volume_requested: float
    volume_filled: float
    price: float | None  # None: "market"
    sl: float | None
    tp: float | None
    open_time: datetime
    open_time_utc: datetime
    done_time: datetime
    done_time_utc: datetime
    state: str  # "filled", "canceled"
    comment: str

    @property
    def is_gold(self) -> bool:
        return is_gold_symbol(self.symbol)


@dataclass
class Deal:
    ticket: int
    time: datetime
    time_utc: datetime
    symbol: str  # empty for balance operations
    type: str  # "buy", "sell", "balance", ...
    direction: str  # "in", "out", ...; empty for balance operations
    volume: float | None
    price: float | None
    order: int | None
    commission: float
    fee: float
    swap: float
    profit: float
    balance: float
    comment: str

    @property
    def is_gold(self) -> bool:
        return is_gold_symbol(self.symbol)


@dataclass
class BalanceOperation:
    """A deal with no symbol: deposit, withdrawal, credit, correction."""

    ticket: int
    time: datetime
    time_utc: datetime
    type: str
    amount: float
    comment: str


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
    header: ReportHeader
    positions: list[Position]
    orders: list[Order]
    deals: list[Deal]
    balance_operations: list[BalanceOperation]
    summary: ReportSummary
    warnings: list[str] = field(default_factory=list)
