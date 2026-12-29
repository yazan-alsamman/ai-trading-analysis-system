"""AI assistant chat (docs/ai-chat.md)."""

import uuid
from datetime import datetime
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_MESSAGES = 20
MAX_CHARS = 2_000


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChatTurn(_Strict):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_CHARS)


class AIChatRequest(_Strict):
    messages: list[ChatTurn] = Field(
        min_length=1,
        max_length=MAX_MESSAGES,
        description="the conversation so far, oldest first; the last one is the new question",
        examples=[[{"role": "user", "content": "What moves gold today?"}]],
    )
    language: Literal["ar", "en"] | None = Field(
        default=None, description="answer language; default: the user's notification language"
    )
    instrument_id: uuid.UUID | None = Field(
        default=None,
        description="the instrument the question is about (price context); default XAU/USD",
    )
    triad_setup_id: str | None = Field(
        default=None,
        max_length=200,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
        description="a TRIAD setup the question is about: its signal and SHAP `why` are added "
        "to the context (when TRIAD reads are open to the user)",
    )
    triad_at: datetime | None = Field(
        default=None,
        description="a minute (UTC) the question is about: every TRIAD signal or near miss "
        "within one minute of it is added to the context",
    )
    apex_setup_id: str | None = Field(
        default=None,
        max_length=200,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
        description="a GOLD APEX setup to focus on (adds TreeSHAP, Multi-TP, updates & your "
        "personal lot plan when entitled)",
    )
    apex_symbol: str | None = Field(
        default=None,
        max_length=24,
        description="GOLD APEX symbol for live setups, Radar & What-If context (default XAUUSD)",
    )
    what_if_price: float | None = Field(
        default=None,
        gt=0.0,
        description="optional hypothetical close price to evaluate live GOLD APEX What-If rules",
    )
    include_apex_context: bool = Field(
        default=True,
        description="attach live GOLD APEX setups, Near-Miss Radar & Trader DNA profile to context",
    )

    @model_validator(mode="after")
    def _last_is_user(self) -> Self:
        if self.messages[-1].role != "user":
            raise ValueError("the last message must be the user's question")
        if not self.messages[-1].content.strip():
            raise ValueError("the question is empty")
        if self.triad_at is not None and self.triad_at.tzinfo is None:
            raise ValueError("triad_at must be UTC with a 'Z' (or an offset)")
        return self


class AIChatQuota(BaseModel):
    limit: int
    used: int
    remaining: int
    resets_at: datetime


class AIChatUsage(BaseModel):
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int


class AIChatResponse(BaseModel):
    reply: str = Field(description="plain text (may contain simple Markdown: lists, bold)")
    language: Literal["ar", "en"]
    model: str
    usage: AIChatUsage
    quota: AIChatQuota
    disclaimer: str
    apex_context: dict[str, Any] | None = Field(
        default=None,
        description="compact metadata of attached GOLD APEX live setups, Radar & What-If state",
    )


class AIChatSuggestion(BaseModel):
    label: str
    prompt: str
    apex_setup_id: str | None = None
    what_if_price: float | None = None


class AIChatSuggestionsResponse(BaseModel):
    symbol: str
    language: Literal["ar", "en"]
    entitled: bool
    suggestions: list[AIChatSuggestion]
