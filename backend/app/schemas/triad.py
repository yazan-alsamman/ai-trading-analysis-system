"""TRIAD push contract ``triad-push/0.1`` (docs/triad.md) and the admin read views.

The whole batch is validated before anything is stored: one bad event answers 422 with the
index of each bad event (``loc``: ``["body", "events", <index>, ...]``) and nothing is written,
so the sender can fix or set aside those lines and send the batch again."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.triad import TRIAD_SETUP_EVENT_TYPES

MAX_EVENTS = 500
# a signal carries its SHAP `why` (about 3-4 KB, ai-service/triad/docs/WHY_SHAP.md)
MAX_DATA_BYTES = 32_768
# events may be stamped a little ahead of the server clock, never further
MAX_FUTURE = timedelta(minutes=5)
ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:-]*$"
# account details never belong in an event (BACKEND_PUSH.md §2); refused at any depth of data
FORBIDDEN_KEYS = frozenset(
    {"account", "account_number", "login", "password", "balance", "token", "telegram_token"}
)

EventType = Literal[
    "signal",
    "signal_skipped",
    "trade_opened",
    "trade_closed",
    "paper_closed",
    "heartbeat",
    "model_retrained",
    "candidate_scored",
    "alert",
]
Brain = Literal["LEVELS", "TREND", "SWARM"]
Side = Literal["buy", "sell"]

# keys each type must carry in ``data`` (others are kept as sent)
REQUIRED_DATA: dict[str, tuple[str, ...]] = {
    "signal": ("side", "ref_price", "sl_dist"),
    "signal_skipped": ("side", "reason"),
    "trade_opened": ("ticket", "side", "lots", "entry_price"),
    # r is null when the stop is unknown (BACKEND_PUSH.md §4)
    "trade_closed": ("ticket", "exit_price", "exit_reason"),
    "paper_closed": ("book", "exit_price", "exit_reason"),
    "heartbeat": ("service",),
    "model_retrained": ("model_month",),
    "candidate_scored": ("side", "score", "reason"),
    "alert": ("level", "message"),
}
ENUM_DATA: dict[str, tuple[str, ...]] = {
    "side": ("buy", "sell"),
    # time: LEVELS' paper tracker; ea: the EA closed at the time stop or cap; stop_out: broker
    "exit_reason": ("sl", "tp", "time", "ea", "manual", "stop_out"),
    "level": ("info", "warn", "error"),
}
NUMERIC_DATA = frozenset(
    {
        "ref_price",
        "sl_dist",
        "lots",
        "entry_price",
        "exit_price",
        "r",
        "profit_usd",
        "costs_usd",
        "score",
        "threshold",
        "gap",
    }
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


class TriadEventIn(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    event_id: str = Field(min_length=1, max_length=200, pattern=ID_PATTERN)
    schema_: str = Field(alias="schema", pattern=r"^triad-push/0\.\d+$", max_length=32)
    type: EventType
    brain: Brain
    engine_version: str | None = Field(default=None, max_length=64)
    magic: int | None = Field(default=None, ge=0)
    symbol: str = Field(min_length=1, max_length=20)
    setup_id: str | None = Field(default=None, min_length=1, max_length=200, pattern=ID_PATTERN)
    seq: int | None = Field(default=None, ge=0)
    ts: datetime
    data: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ts")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("ts must be UTC with a 'Z' (or an offset)")
        value = value.astimezone(UTC)
        if value > datetime.now(UTC) + MAX_FUTURE:
            raise ValueError("ts is more than 5 minutes in the future")
        return value

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.type in TRIAD_SETUP_EVENT_TYPES and self.setup_id is None:
            raise ValueError(f"setup_id is required for {self.type} events")
        if len(json.dumps(self.data, default=str)) > MAX_DATA_BYTES:
            raise ValueError(f"data is larger than {MAX_DATA_BYTES} bytes")
        if forbidden := _forbidden_keys(self.data):
            raise ValueError(f"data must not carry account details: {', '.join(sorted(forbidden))}")
        missing = [k for k in REQUIRED_DATA[self.type] if self.data.get(k) is None]
        if missing:
            raise ValueError(f"{self.type} data needs: {', '.join(missing)}")
        for key, allowed in ENUM_DATA.items():
            if key in self.data and self.data[key] not in allowed:
                raise ValueError(f"data.{key} must be one of: {', '.join(allowed)}")
        for key in NUMERIC_DATA & self.data.keys():
            value = self.data[key]
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int | float)
            ):
                raise ValueError(f"data.{key} must be a number")
        return self


class TriadPushRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[TriadEventIn] = Field(min_length=1, max_length=MAX_EVENTS)


class TriadPushResult(BaseModel):
    accepted: int = Field(description="events stored new or changed by this batch")
    duplicates: int = Field(description="events already stored exactly as sent (no change)")
    updated: int = Field(0, description="of accepted: events that replaced an earlier version")


class TriadEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    event_id: str
    schema_: str = Field(serialization_alias="schema", validation_alias="schema")
    type: str
    brain: str
    engine_version: str | None
    magic: int | None
    symbol: str
    setup_id: str | None
    seq: int | None
    ts: datetime
    data: dict[str, Any]
    received_at: datetime


SetupState = Literal["signalled", "open", "skipped", "closed"]
ResultSource = Literal["demo_account", "paper"]


ADVISORY = (
    "TRIAD forward test on a demo account. Advisory only, not financial advice: results are "
    "not guaranteed and past R does not predict future R."
)


class TriadSetupRead(BaseModel):
    """The latest state of one setup (view ``triad_setups``). ``signal``, ``skipped``,
    ``opened`` and ``closed`` are the ``data`` of the latest event of that type."""

    advisory: str = ADVISORY
    setup_id: str
    brain: str
    symbol: str
    magic: int | None
    state: SetupState
    expired: bool = Field(
        description="signalled, no trade, and the signal's exit_utc (time stop) has passed"
    )
    signal_ts: datetime | None
    signal: dict[str, Any] | None
    skipped: dict[str, Any] | None
    opened_ts: datetime | None
    opened: dict[str, Any] | None
    closed_ts: datetime | None
    closed: dict[str, Any] | None
    first_ts: datetime
    last_ts: datetime
    events: int
    result_source: ResultSource | None = Field(
        None,
        description="which result ``closed`` shows: the demo account's MT5 fill, else LEVELS' "
        "paper tracker (observation books never reach MT5)",
    )
    paper: dict[str, Any] | None = Field(
        None, description="data of the latest paper_closed (V12 has it next to the MT5 result)"
    )


class TriadClosedSummary(BaseModel):
    trades: int
    wins: int
    losses: int
    total_r: float
    mean_r: float | None
    profit_usd: float


class TriadClosedPage(BaseModel):
    advisory: str = ADVISORY
    items: list[TriadSetupRead]
    total: int
    limit: int
    offset: int
    summary: TriadClosedSummary = Field(description="over every closed trade the filters match")


class TriadServiceStatus(BaseModel):
    brain: str
    service: str
    last_heartbeat: datetime
    age_seconds: int
    stale: bool
    data: dict[str, Any]


class TriadStatus(BaseModel):
    enabled: bool
    advisory: str = ADVISORY
    stale_after_seconds: int
    services: list[TriadServiceStatus]
    models: list[TriadEventRead] = Field(description="latest model_retrained per brain")
    alerts: list[TriadEventRead] = Field(description="latest 20 alerts (admins only)")
    last_event_at: datetime | None
    open_setups: int
