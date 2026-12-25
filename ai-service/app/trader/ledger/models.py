"""What ``build_ledger`` returns."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.trader.ledger.evidence import Level, Value
from app.trader.market import OffsetPeriod, Quote
from app.trader.report.models import Issue

RiskStatus = Literal[
    "ok",
    "awaiting_floating_pnl",
    "estimated_non_gold_open",
    "not_assessable_non_usd",
    "not_gold",
    "stop_in_profit",
    "unknown",
]


@dataclass
class CashFlow:
    deal: int | None
    time: datetime | None
    category: str  # a config category name, or "unknown"
    category_level: Level
    amount: Value  # signed as the report has it
    comment: str
    config_version: str
    cancelled: bool = False  # a withdrawal and its reversal: net zero
    paired_with: int | None = None  # the other deal of that pair

    @property
    def counts_as_redeposit(self) -> bool:
        """A re-deposit for M12."""
        return self.category in ("wallet_transfer_in", "external_deposit") and not self.cancelled

    @property
    def counts_as_withdrawal(self) -> bool:
        return (
            self.category in ("wallet_transfer_out", "external_withdrawal") and not self.cancelled
        )

    @property
    def in_balance(self) -> bool:
        return self.category != "credit_or_bonus"


@dataclass
class ContractSize:
    symbol: str
    size: Value
    positions_used: int
    config_version: str


@dataclass
class BalanceRow:
    deal: int | None
    time: datetime | None
    reported: float | None
    balance: Value  # rebuilt; C while every row so far matched, then P


@dataclass
class BalanceChain:
    # "not_applicable": the source reports no balance, so nothing can be confirmed
    status: Literal["matched", "mismatch", "not_applicable"]
    anchor: Value  # the balance before the first deal
    rows: list[BalanceRow]  # one per deal, in report order
    final: Value
    ok: bool  # every row and the summary Balance matched
    config_version: str


@dataclass
class PositionRisk:
    ticket: int | None
    symbol: str | None
    is_open: bool
    status: RiskStatus
    entry_price: Value
    risk_stop: Value
    risk_amount_usd: Value
    equity: Value  # at entry
    risk_pct: Value
    planned_rr: Value
    open_at_entry: tuple[int, ...]  # tickets of the other positions open at entry
    config_version: str
    quote: Quote | None = None  # the price known at entry (level R)
    floating_usd: Value | None = None  # of the other gold positions open at entry


@dataclass
class Ledger:
    config_version: str
    cash_flows: list[CashFlow]
    contract_sizes: dict[str, ContractSize]
    balance: BalanceChain
    risks: list[PositionRisk]  # closed positions, then open ones
    issues: list[Issue] = field(default_factory=list)
    time_offsets: list[OffsetPeriod] = field(default_factory=list)  # data quality
