"""What ``build_profile`` returns."""

from dataclasses import dataclass, field
from typing import Literal

from app.trader.ledger import Level
from app.trader.report.models import Issue

# how much evidence a measure has
Evidence = Literal["sufficient", "limited", "insufficient", "not_assessable"]
LabelStatus = Literal["shown", "not_shown", "insufficient_evidence", "not_assessable", "suppressed"]


@dataclass
class Metric:
    name: str
    unit: str  # what is counted
    n: int  # units that pass the quality filter
    minimum: int
    excluded: int  # units that failed it
    evidence: Evidence
    value: float | None = None  # None when the evidence is insufficient
    interval: tuple[float, float] | None = None
    level: Level = Level.U
    met: bool | None = None  # the label's condition; None unless the evidence is sufficient
    missing: str = ""
    details: dict = field(default_factory=dict)
    # what the minimum counts: "trade", "day" or "episode"; n_effective = distinct report days
    # among the observations (they are not independent within a day)
    unit_basis: str = "trade"
    n_effective: int | None = None


@dataclass
class Label:
    name: str
    status: LabelStatus
    evidence: Evidence
    level: Level  # the weakest input
    estimated: bool  # rests on estimated or inferred inputs
    metrics: list[Metric]
    value: float | str | None = None  # the headline figure
    interval: tuple[float, float] | None = None
    missing: list[str] = field(default_factory=list)
    decided_by: list[str] = field(default_factory=list)  # measures behind shown / not_shown
    details: dict = field(default_factory=dict)


@dataclass
class Window:
    name: str  # "all", or "YYYY-MM" in report time
    trades: int
    style: Label
    labels: dict[str, Label]
    notes: list[str] = field(default_factory=list)


@dataclass
class Profile:
    config_version: str
    overall: Window  # the whole file
    months: list[Window]
    issues: list[Issue] = field(default_factory=list)

    @property
    def style(self) -> Label:
        return self.overall.style

    @property
    def labels(self) -> dict[str, Label]:
        return self.overall.labels
