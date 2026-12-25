"""What ``evaluate_rules`` returns."""

from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum
from typing import Literal

from app.trader.ledger import Level
from app.trader.report.models import Issue

Kind = Literal["objective_error", "risk_warning", "behavioural_warning", "context_warning", "info"]
StatusCode = Literal[
    "pending_prices",
    "unavailable_offset_unresolved",
    "unavailable_no_calendar_coverage",
    "not_assessable_non_usd",
    "insufficient_evidence",
    "excluded_non_gold",
    "not_assessable_initial_unknown",
    "not_assessable_open_position_without_stop",
    "not_applicable_netting",
]


class Severity(IntEnum):
    INFO = 1
    LOW = 2
    MEDIUM = 3
    HIGH = 4
    CRITICAL = 5


@dataclass(frozen=True)
class Scope:
    kind: Literal["position", "day", "burst", "trader"]
    positions: tuple[int, ...]
    day: date | None = None


@dataclass
class RuleResult:
    rule: str
    config_version: str
    scope: Scope
    measured: float | None
    threshold: float | None
    band: Severity  # magnitude only, before the evidence cap and aggravation
    severity: Severity
    kind: Kind
    levels: dict[str, Level]  # the evidence level of each input
    message: str
    threshold_source: str = "default"
    estimated: bool = False  # rests on estimated or inferred inputs
    aggravated: bool = False
    provisional: bool = False  # uses report-time day boundaries
    details: dict = field(default_factory=dict)


@dataclass
class RuleStatus:
    """A rule that could not be evaluated, instead of a guess."""

    rule: str  # "*": every rule
    status: StatusCode
    positions: tuple[int, ...]
    needed: str = ""


@dataclass
class StopNote:
    position: int
    change: str  # the ledger's sl_status
    level: Level
    message: str


@dataclass
class RuleReport:
    config_version: str
    timestamp_grade: str
    results: list[RuleResult]
    statuses: list[RuleStatus]
    stop_notes: list[StopNote]
    issues: list[Issue] = field(default_factory=list)
    calendar_version: str | None = None  # of the economic calendar M08 used
