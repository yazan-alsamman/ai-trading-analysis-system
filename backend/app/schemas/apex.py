"""Pydantic v2 contracts for the GOLD APEX v5.06+ platform endpoints (``/api/v1/apex/*``)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_EVENTS = 500
# Radar snapshots carry up to 17 near-misses + what-if grids, so allow 128 KB per event
MAX_DATA_BYTES = 131_072
MAX_FUTURE = timedelta(minutes=5)
ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]*$"
FORBIDDEN_KEYS = frozenset(
    {"account", "account_number", "login", "password", "token", "telegram_token", "api_key"}
)

ApexEventType = Literal[
    "signal_detected",
    "trade_opened",
    "trade_updated",
    "trade_closed",
    "radar_snapshot",
    "heartbeat",
]
ApexDirection = Literal["buy", "sell"]
ApexSetupState = Literal["signalled", "open", "partial_be", "trailing", "closed", "expired"]
TraderStyle = Literal["scalp", "intraday_balanced", "selective_trend"]
TpPreference = Literal["conservative", "balanced", "runner"]
RiskTolerance = Literal["low", "medium", "high"]
NotifyMode = Literal["all", "matched_only"]
FitGrade = Literal["excellent", "good", "caution", "skip"]

SETUP_EVENT_TYPES = frozenset({"signal_detected", "trade_opened", "trade_updated", "trade_closed"})

APEX_ADVISORY = (
    "GOLD APEX v5.06 analytical signals and personalized risk calculations are decision-support "
    "tools only, not financial advice. Past performance does not guarantee future results."
)


def _forbidden_keys(value: Any) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                found.add(str(key))
            found |= _forbidden_keys(item)
    elif isinstance(value, list):
        for item in value:
            found |= _forbidden_keys(item)
    return found


class ApexEventIn(BaseModel):
    """Canonical ``apex-push/1.0`` event pushed by Windows VPS ``apex-live-service``."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    event_id: str = Field(min_length=1, max_length=200, pattern=ID_PATTERN)
    schema_: str = Field(
        default="apex-push/1.0",
        alias="schema",
        pattern=r"^apex-push/1\.\d+$",
        max_length=32,
    )
    engine_version: str = Field(default="5.06.0", max_length=32)
    type: ApexEventType
    symbol: str = Field(min_length=1, max_length=24)
    pillar: str | None = Field(default=None, max_length=64)
    setup_id: str | None = Field(default=None, min_length=1, max_length=200, pattern=ID_PATTERN)
    ts: datetime | None = None
    ts_iso: datetime | None = None
    ts_utc: int | None = None
    data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate(self) -> Self:
        # Resolve canonical UTC timestamp from ts, ts_iso, or ts_utc
        resolved: datetime | None = self.ts or self.ts_iso
        if resolved is None and self.ts_utc is not None:
            resolved = datetime.fromtimestamp(int(self.ts_utc), tz=UTC)
        if resolved is None:
            raise ValueError("One of ts, ts_iso, or ts_utc is required")
        if resolved.tzinfo is None:
            resolved = resolved.replace(tzinfo=UTC)
        else:
            resolved = resolved.astimezone(UTC)
        if resolved > datetime.now(UTC) + MAX_FUTURE:
            raise ValueError("Event timestamp cannot be more than 5 minutes in the future")
        self.ts = resolved

        # Normalize symbol cleanly (strip broker suffixes / slashes)
        self.symbol = self.symbol.strip().upper().replace("/", "")

        if self.type in SETUP_EVENT_TYPES and not self.setup_id:
            raise ValueError(f"setup_id is required for {self.type} events")
        if len(json.dumps(self.data, default=str)) > MAX_DATA_BYTES:
            raise ValueError(f"data exceeds maximum allowed size ({MAX_DATA_BYTES} bytes)")
        if forbidden := _forbidden_keys(self.data):
            bad = ", ".join(sorted(forbidden))
            raise ValueError(f"data must not carry secrets or credentials: {bad}")
        return self


class ApexPushRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[ApexEventIn] = Field(min_length=1, max_length=MAX_EVENTS)


class ApexPushResult(BaseModel):
    accepted: int
    duplicates: int
    setups_upserted: int
    notifications_queued: int


class ApexEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    event_id: str
    schema_: str = Field(serialization_alias="schema", validation_alias="schema")
    engine_version: str
    type: str
    symbol: str
    pillar: str | None
    setup_id: str | None
    ts: datetime
    data: dict[str, Any]
    received_at: datetime


class ApexPersonalPlan(BaseModel):
    """Personalized Risk Fit, optimal lot, and Multi-TP choice for the calling user."""

    fit_score: int = Field(ge=0, le=100)
    fit_grade: FitGrade
    recommended_lots: float = Field(ge=0.0)
    effective_risk_usd: float = Field(ge=0.0)
    effective_risk_pct: float = Field(ge=0.0)
    sl_dist: float
    sl_pct_price: float
    is_micro_account: bool
    micro_graduation_pct: float
    sl_taper_applied: bool
    sl_taper_mult: float
    margin_required_usd: float
    margin_ok: bool
    recommended_tp_choice: TpPreference
    warnings_ar: list[str] = Field(default_factory=list)
    warnings_en: list[str] = Field(default_factory=list)
    reasons_ar: list[str] = Field(default_factory=list)
    reasons_en: list[str] = Field(default_factory=list)


class ApexSetupRead(BaseModel):
    """Live or closed GOLD APEX setup with TreeSHAP, Multi-TP, timeline, and personal sizing."""

    advisory: str = APEX_ADVISORY
    setup_id: str
    symbol: str
    pillar: str
    pillar_title_en: str | None = None
    pillar_title_ar: str | None = None
    magic: int | None = None
    direction: str
    state: str
    locked: bool = Field(
        default=False,
        description="True when live details are redacted because an active subscription is needed",
    )
    entry_price: float | None = None
    initial_sl: float | None = None
    current_sl: float | None = None
    sl_dist: float | None = None
    tp_price: float | None = None
    partial_tp1_price: float | None = None
    multi_tp: dict[str, Any] | None = None
    percentile_score: float | None = None
    threshold: float | None = None
    conviction_mult: float = 1.0
    sl_taper_applied: bool = False
    shap_why: dict[str, Any] | None = None
    explanation_ar: str | None = None
    explanation_en: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    updates: list[dict[str, Any]] = Field(default_factory=list)
    realized_r: float | None = None
    net_pnl_usd: float | None = None
    slippage_pts: float | None = None
    exit_price: float | None = None
    exit_reason: str | None = None
    opened_at: datetime | None = None
    closed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    personal_plan: ApexPersonalPlan | None = None


class ApexClosedSummary(BaseModel):
    trades: int
    wins: int
    losses: int
    win_rate_pct: float
    profit_factor: float | None = None
    total_r: float
    mean_r: float | None = None
    net_pnl_usd: float


class ApexClosedPage(BaseModel):
    advisory: str = APEX_ADVISORY
    items: list[ApexSetupRead]
    total: int
    limit: int
    offset: int
    summary: ApexClosedSummary


class ApexOpenPage(BaseModel):
    advisory: str = APEX_ADVISORY
    entitled: bool
    subscription_required: bool
    items: list[ApexSetupRead]
    total: int
    limit: int
    offset: int


class ApexOverview(BaseModel):
    enabled: bool
    advisory: str = APEX_ADVISORY
    engine_version: str = "5.06.0"
    active_symbols: list[str]
    entitled: bool
    subscription_required: bool
    heartbeat_stale: bool
    last_heartbeat_at: datetime | None = None
    heartbeat_age_seconds: int | None = None
    last_event_at: datetime | None = None
    open_setups_count: int
    closed_summary: ApexClosedSummary
    onboarding_completed: bool


class ApexRadarRead(BaseModel):
    symbol: str
    ts: datetime
    close_price: float
    data: dict[str, Any]


class ApexTraderProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    style: TraderStyle = "intraday_balanced"
    tp_preference: TpPreference = "balanced"
    risk_tolerance: RiskTolerance = "medium"
    risk_pct: float = Field(default=0.50, ge=0.10, le=5.0)
    daily_loss_limit_pct: float = Field(default=3.0, ge=0.5, le=20.0)
    max_net_dir_risk_pct: float = Field(default=4.5, ge=0.5, le=25.0)
    max_sl_pct_accept: float = Field(default=1.60, ge=0.30, le=5.0)
    notify_mode: NotifyMode = "all"
    notify_open_updates: bool = True
    min_fit_score: int = Field(default=65, ge=0, le=100)
    preferred_pillars: list[str] = Field(default_factory=list, max_length=25)
    onboarding_completed: bool = True
    # Optional convenience sync to base RiskProfile account_size & leverage during onboarding
    account_size: float | None = Field(default=None, gt=0.0, le=100_000_000.0)
    leverage: float | None = Field(default=None, ge=1.0, le=2000.0)

    @field_validator("preferred_pillars")
    @classmethod
    def _clean_pillars(cls, value: list[str]) -> list[str]:
        return [p.strip() for p in value if p and p.strip()]


class ApexTraderProfileRead(BaseModel):
    style: TraderStyle
    tp_preference: TpPreference
    risk_tolerance: RiskTolerance
    risk_pct: float
    daily_loss_limit_pct: float
    max_net_dir_risk_pct: float
    max_sl_pct_accept: float
    notify_mode: NotifyMode
    notify_open_updates: bool
    min_fit_score: int
    preferred_pillars: list[str]
    onboarding_completed: bool
    account_size: float
    quote_currency: str
    leverage: float
    is_micro_account: bool
    micro_graduation_pct: float
    updated_at: datetime | None = None


class ApexRiskPreviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = "XAUUSD"
    pillar: str = "P03_Round50_AI"
    direction: ApexDirection = "buy"
    entry_price: float = Field(gt=0.0)
    sl_price: float = Field(gt=0.0)
    conviction_mult: float = Field(default=1.0, ge=0.5, le=1.5)
    account_size: float | None = Field(default=None, gt=0.0)
    risk_pct: float | None = Field(default=None, ge=0.10, le=5.0)
    leverage: float | None = Field(default=None, ge=1.0, le=2000.0)


class ApexRiskPreviewOut(BaseModel):
    personal_plan: ApexPersonalPlan
    multi_tp: dict[str, Any]


class ApexWhatIfIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbol: str = "XAUUSD"
    hypothetical_close: float = Field(gt=0.0)
    hypothetical_high: float | None = Field(default=None, gt=0.0)
    hypothetical_low: float | None = Field(default=None, gt=0.0)


class ApexWhatIfOut(BaseModel):
    symbol: str
    hypothetical_close: float
    reference_close: float | None = None
    delta_usd: float = 0.0
    scenarios: list[dict[str, Any]] = Field(default_factory=list)
    summary_ar: str
    summary_en: str


class ApexPillarHealthRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    pillar: str
    symbol: str
    window_trades: int
    live_pf: float | None
    live_avg_r: float | None
    cusum_score: float
    bayesian_edge_prob: float
    avg_slippage_pts: float
    status: str
    suggested_weight: float
    override_weight: float | None
    override_status: str | None
    notes: str | None
    updated_at: datetime


class ApexPillarOverrideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    override_weight: float | None = Field(default=None, ge=0.0, le=1.5)
    override_status: Literal["healthy", "watch", "dampened", "shadow"] | None = None
    notes: str | None = Field(default=None, max_length=500)


class ApexChallengerCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version_id: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    train_cutoff_utc: datetime
    wf_metrics: dict[str, Any]
    stress_metrics: dict[str, Any]
    placebo_p: float | None = Field(default=None, ge=0.0, le=1.0)
    max_parity_err: float = Field(default=0.0, ge=0.0)
    mqh_artifact_path: str | None = Field(default=None, max_length=500)
    models_dir_path: str | None = Field(default=None, max_length=500)


class ApexChallengerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_id: str
    status: str
    train_cutoff_utc: datetime
    wf_metrics: dict[str, Any]
    stress_metrics: dict[str, Any]
    placebo_p: float | None
    mqh_artifact_path: str | None
    models_dir_path: str | None
    approved_by: uuid.UUID | None
    promoted_at: datetime | None
    created_at: datetime
