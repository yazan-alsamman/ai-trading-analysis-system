"""Coach simulator requests and responses (docs/coach-simulator.md)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class SimScenarioRead(BaseModel):
    key: str
    symbol: str
    title_ar: str
    title_en: str
    briefing_ar: str
    briefing_en: str
    difficulty: Literal["beginner", "intermediate", "advanced"]
    skills_ar: list[str]
    start: datetime
    end: datetime
    history_start: datetime
    days: float
    initial_balance: float
    leverage: int
    contract_size: float
    cost_per_lot: float
    min_lot: float
    lot_step: float
    max_lot: float
    price_precision: int
    available: bool
    coverage_pct: float


class SimStart(BaseModel):
    scenario_key: str = Field(max_length=48)
    step: Literal["1m", "5m", "15m", "1h"] = "5m"


class SimAdvance(BaseModel):
    steps: int = Field(1, ge=1, le=500)
    to: Literal["next_event"] | None = None


class SimOrderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    side: Literal["buy", "sell"]
    type: Literal["market", "limit", "stop"] = "market"
    lots: float = Field(gt=0)
    price: float | None = Field(None, gt=0)
    stop_loss: float | None = Field(None, gt=0)
    take_profit: float | None = Field(None, gt=0)
    note: str | None = Field(None, max_length=280)  # why: kept in the decision log
    tags: list[Literal["trend", "level", "news", "pattern", "gut"]] = Field(
        default_factory=list, max_length=5
    )


class SimLevelsUpdate(BaseModel):
    stop_loss: float | None = Field(None, gt=0)
    take_profit: float | None = Field(None, gt=0)


class SimClose(BaseModel):
    lots: float | None = Field(None, gt=0)  # a partial close; empty closes the whole position


class SimBar(BaseModel):
    ts: datetime
    open: float
    high: float
    low: float
    close: float


class SimSessionRead(BaseModel):
    id: Any
    scenario: SimScenarioRead
    step: str
    status: Literal["active", "finished", "abandoned"]
    cursor: datetime
    progress_pct: float
    account: dict[str, Any]
    positions: list[dict[str, Any]]
    orders: list[dict[str, Any]]
    trades: list[dict[str, Any]]
    log: list[dict[str, Any]]
    events: list[dict[str, Any]]
    next_event: dict[str, Any] | None
    equity_curve: list[tuple[datetime, float]]
    score: dict[str, Any] | None
    report: dict[str, Any] | None
    created_at: datetime
    finished_at: datetime | None


class SimAdvanceRead(BaseModel):
    session: SimSessionRead
    bars: list[SimBar]  # the newly revealed bars, in the session's step timeframe
    log: list[dict[str, Any]]  # what this advance did (fills, stops, take profits)


class SimSessionItem(BaseModel):
    id: Any
    scenario_key: str
    title_ar: str
    status: str
    step: str
    total: float | None
    grade: str | None
    return_pct: float | None
    created_at: datetime
    finished_at: datetime | None
