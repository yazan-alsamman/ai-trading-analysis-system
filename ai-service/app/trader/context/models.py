"""What ``evaluate_context`` returns."""

from dataclasses import dataclass, field
from typing import Literal

from app.trader.ledger import Level
from app.trader.rules.models import Kind, Severity

StatusCode = Literal[
    "unavailable_offset_unresolved",
    "insufficient_context_grade",
    "insufficient_evidence",
    "not_assessable_no_stop",
    "not_assessable_no_entry_price",
    "not_assessable_no_spread",
    "not_assessable_too_short",
    "not_assessable_no_candles",
    "not_assessable_close_by",
    "candles_missing_before_entry",
    "not_assessable_open_position",
]
PriceBadge = Literal["ok", "fill_outside_fxpro_range", "no_bar", "no_candles"]
AT_ENTRY = ("C01", "C02", "C03", "C04", "C05")
AFTER = ("A01", "A02")


@dataclass
class ContextResult:
    """A context finding at entry. Counted like the other rules' findings."""

    rule: str
    ticket: int
    kind: Kind
    band: Severity
    severity: Severity
    measured: float | None
    threshold: float | None
    levels: dict[str, Level]
    estimated: bool
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class HindsightNote:
    """What price did after the trade. Never a mistake, never counted in severity, labels or the
    profile."""

    rule: str
    ticket: int
    outcome: Literal["found", "ambiguous"]
    levels: dict[str, Level]
    estimated: bool
    message: str
    details: dict = field(default_factory=dict)


@dataclass
class ContextStatus:
    rule: str
    ticket: int
    status: StatusCode
    needed: str = ""


@dataclass
class TradeContext:
    ticket: int
    display_timeframe: str | None
    timeframe_basis: str  # always "inferred": from the holding time
    higher_timeframes: tuple[str, ...]
    grade: Literal["B", "C"]  # the lower of the timestamp and the data-completeness grade
    grade_notes: list[str]
    price_badge: PriceBadge | None
    results: list[ContextResult] = field(default_factory=list)
    notes: list[HindsightNote] = field(default_factory=list)
    statuses: list[ContextStatus] = field(default_factory=list)
    # hindsight, with the notes: how far price went for and against the trade (None: not known)
    outcome_path: dict | None = None


@dataclass
class ContextReport:
    config_version: str
    trades: list[TradeContext]

    @property
    def results(self) -> list[ContextResult]:
        return [r for t in self.trades for r in t.results]

    @property
    def notes(self) -> list[HindsightNote]:
        return [n for t in self.trades for n in t.notes]

    @property
    def statuses(self) -> list[ContextStatus]:
        return [s for t in self.trades for s in t.statuses]
