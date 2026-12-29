"""Signal BS Detector (docs/signal-detector.md): the request, the answer, and the strict schema
a model's extraction must match."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.signal_detector.audit import SIGNAL_MAX_CHARS, normalize_symbol

Price = Annotated[float, Field(strict=True, gt=0)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SignalDetectorRequest(_Strict):
    text: str = Field(
        min_length=1,
        max_length=SIGNAL_MAX_CHARS,
        description="the trade signal as pasted (Arabic, English or mixed), at most 800 characters",
        examples=["XAUUSD BUY @ 4120\nSL: 4118\nTP1: 4126"],
    )
    live_price: float | None = Field(
        default=None,
        gt=0,
        description="the live XAU/USD price the entry is compared with; default: the latest "
        "1-minute close of XAU/USD on the platform",
        examples=[None],
    )

    @field_validator("text")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("the signal text is empty")
        return value


class ModelExtraction(BaseModel):
    """What the model must answer (the web's Zod ``ExtractedSignalSchema``): strict types, so a
    price written as a string is refused, not converted. Unknown keys are ignored."""

    model_config = ConfigDict(extra="ignore")

    symbol: Annotated[str, StringConstraints(min_length=1)] | None
    direction: Literal["BUY", "SELL", "UNKNOWN"]
    entry_price: Price | None
    entry_zone: tuple[Price, Price] | None
    stop_loss: Price | None
    take_profits: list[Price] = Field(max_length=10)
    has_open_or_trailing_sl: Annotated[bool, Field(strict=True)]
    hype_phrases: list[Annotated[str, StringConstraints(min_length=1)]] = Field(max_length=20)
    is_pure_advertisement: Annotated[bool, Field(strict=True)]

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, value: str | None) -> str | None:
        return normalize_symbol(value)


class SignalExtractionRead(BaseModel):
    symbol: str | None = Field(description="`XAUUSD` for every gold alias")
    direction: Literal["BUY", "SELL", "UNKNOWN"]
    entry_price: float | None
    entry_zone: tuple[float, float] | None = Field(description="[low, high]")
    stop_loss: float | None
    take_profits: list[float]
    has_open_or_trailing_sl: bool
    hype_phrases: list[str] = Field(description="exactly as written in the message")
    is_pure_advertisement: bool


class SignalMetricsRead(BaseModel):
    entry_reference: float | None = Field(
        description="the price distances are measured from: the entry, the middle of the entry "
        "zone, or the live price"
    )
    entry_source: Literal["entry", "zone", "live"] | None
    sl_points: float | None = Field(description="|entry - stop loss| in points (1.00 USD = 100)")
    tp1_points: float | None = Field(description="|entry - first target| in points")
    risk_reward_ratio: float | None = Field(
        description="tp1_points / sl_points; null when missing or the levels are inverted"
    )
    risk_reward_formatted: str | None = Field(examples=["1 : 3.00"])
    live_price: float | None
    live_price_deviation: float | None = Field(
        description="entry reference - live price, USD (positive: the entry is above the market)"
    )
    live_price_deviation_points: float | None


class Bilingual(BaseModel):
    en: str
    ar: str


class SignalFlagRead(BaseModel):
    code: Literal[
        "MISSING_STOP_LOSS",
        "INVERTED_LEVELS",
        "RR_TRAP",
        "WIDE_STOP_LOSS",
        "STALE_ENTRY",
        "HYPE_PHRASE",
        "PURE_ADVERTISEMENT",
        "NO_DIRECTION",
        "NO_TAKE_PROFIT",
        "ENTRY_FROM_LIVE_PRICE",
    ]
    severity: Literal["critical", "high", "warning", "info"]
    penalty: int = Field(description="points taken off the score (0 for information flags)")
    title: Bilingual
    en: str
    ar: str


class SignalDetectorMeta(BaseModel):
    method: Literal["model", "rules"] = Field(
        description="who read the message: the AI model (its answer passed the schema and the "
        "grounding check) or the deterministic rule parser"
    )
    model: str | None = Field(description="the model asked, when one was")
    note: str | None = Field(description="why the rules read the message instead of the model")
    live_price_source: Literal["request", "market"] | None = Field(
        description="`request`: the live_price sent; `market`: the platform's latest XAU/USD "
        "1-minute close; null: no live price (the stale-entry rule is skipped)"
    )
    live_price_at: datetime | None = Field(description="the time of that candle (market only)")


class SignalDetectorResponse(BaseModel):
    extraction: SignalExtractionRead
    metrics: SignalMetricsRead
    flags: list[SignalFlagRead]
    credibility_score: int = Field(ge=0, le=100)
    verdict: Literal["PROFESSIONAL_SETUP", "HIGH_RISK_CAUTION", "LIKELY_BS_TRAP"] = Field(
        description="PROFESSIONAL_SETUP >= 75, HIGH_RISK_CAUTION 45..74, LIKELY_BS_TRAP < 45"
    )
    explanation: Bilingual
    meta: SignalDetectorMeta
    disclaimer: str
