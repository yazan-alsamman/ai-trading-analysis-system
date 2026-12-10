"""Requests and responses of ``POST /v1/trade/check`` and ``POST /v1/strategy/review``.

Proposed to the backend in ``docs/phase7/TRADE_CHECK_PROPOSAL.md``; they live here, not in
``app/contract.py``, until Yazan agrees (as ``gold_levels`` did). The shared types are the
contract's, so a request validates the same way."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.contract import (
    Account,
    Bar,
    CalendarEvent,
    Direction,
    Finite,
    Instrument,
    InstrumentSpec,
    Price,
    RiskSettings,
    Timeframe,
    UtcDatetime,
    sl_on_the_right_side,
)

Lots = Annotated[float, Field(gt=0, allow_inf_nan=False)]
NonNegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Verdict(StrEnum):
    support = "support"  # the measure is on the side of the decision
    caution = "caution"  # something to look at before deciding
    against = "against"  # the measure is clearly against the decision
    unavailable = "unavailable"  # not enough input to measure


VERDICT_RANK = {Verdict.support: 0, Verdict.caution: 1, Verdict.against: 2}


class OpenPosition(_Request):
    """A position the user holds now (any instrument ai-service knows)."""

    instrument: Instrument
    direction: Direction
    entry: Price
    sl: Price
    lots: Lots

    @model_validator(mode="after")
    def _sl(self) -> Self:
        if not sl_on_the_right_side(self.direction, self.entry, self.sl):
            raise ValueError("sl must be below the entry for a buy, above it for a sell")
        return self


class TradeCheckRequest(_Request):
    """A trade the user is about to open, checked at ``as_of`` (the last closed bar)."""

    instrument: Instrument
    as_of: UtcDatetime
    direction: Direction
    entry: Price
    sl: Price
    tp: Price | None = None
    spread: NonNegative | None = Field(
        default=None,
        description="the spread now, price units; null: the last 15m bar's spread",
    )
    commission_per_unit: NonNegative | None = Field(
        default=None,
        description="the broker's commission, price units per round trip; null: ai-service's "
        "value for the instrument",
    )
    bars: dict[Timeframe, Annotated[list[Bar], Field(max_length=5000)]] = Field(
        default_factory=dict,
        description="15m bars closed by as_of, oldest first (about 2,500 for the range check)",
    )
    calendar: list[CalendarEvent] = Field(default_factory=list, max_length=500)
    instrument_spec: InstrumentSpec
    account: Account
    risk: RiskSettings
    open_positions: list[OpenPosition] = Field(default_factory=list, max_length=200)
    max_currency_risk_pct: Annotated[float, Field(gt=0, le=100, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def _prices(self) -> Self:
        if not sl_on_the_right_side(self.direction, self.entry, self.sl):
            raise ValueError("sl must be below the entry for a buy, above it for a sell")
        if self.tp is not None and not sl_on_the_right_side(self.direction, self.tp, self.entry):
            raise ValueError("tp must be above the entry for a buy, below it for a sell")
        for tf, bars in self.bars.items():
            for before, after in zip(bars, bars[1:], strict=False):
                if after.ts <= before.ts:
                    raise ValueError(f"bars[{tf}] must be oldest first, without duplicates")
        return self


class Check(_Response):
    id: str = Field(examples=["cost"])
    verdict: Verdict
    reason: str = Field(max_length=64, examples=["cost_small"])
    numbers: dict[str, Any] = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class TradeCheckResponse(_Response):
    verdict: Verdict = Field(description="the worst verdict of the checks that could run")
    checks: list[Check]
    versions: dict[str, str]


class TradeRecord(_Request):
    """One closed trade: its net R, or the prices to compute it."""

    entry_ts: UtcDatetime
    net_r: Finite | None = None
    direction: Direction | None = None
    entry: Price | None = None
    sl: Price | None = None
    exit: Price | None = None
    cost_per_unit: NonNegative | None = Field(
        default=None, description="round-trip cost, price units; null: no cost taken"
    )

    @model_validator(mode="after")
    def _r(self) -> Self:
        if self.net_r is None:
            if None in (self.direction, self.entry, self.sl, self.exit):
                raise ValueError("send net_r, or direction, entry, sl and exit")
            if not sl_on_the_right_side(self.direction, self.entry, self.sl):
                raise ValueError("sl must be below the entry for a buy, above it for a sell")
        return self


class StrategyReviewRequest(_Request):
    strategy: Annotated[str, Field(min_length=1, max_length=128)]
    trades: Annotated[list[TradeRecord], Field(min_length=1, max_length=5000)]


class StrategyReviewResponse(_Response):
    strategy: str
    verdict: Verdict
    reason: str
    numbers: dict[str, Any]
    notes: list[str] = Field(default_factory=list)
    versions: dict[str, str]
