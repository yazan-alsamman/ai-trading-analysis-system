"""AI assistant chat (docs/ai-chat.md). JWT only."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, SessionDep
from app.api.limits import COST_KEY
from app.assistant import chat
from app.core.config import get_settings
from app.core.redis import get_redis
from app.schemas.ai_chat import (
    AIChatQuota,
    AIChatRequest,
    AIChatResponse,
    AIChatSuggestionsResponse,
)
from app.services import apex_chat_context
from app.vision.service import default_language

router = APIRouter(prefix="/ai/chat", tags=["ai-chat"])


@router.post(
    "",
    response_model=AIChatResponse,
    openapi_extra={COST_KEY: get_settings().ai_chat_cost},
    responses={
        422: {"description": "invalid conversation, or `blocked` / `empty_answer`"},
        429: {"description": "`quota_exceeded` (daily) with Retry-After, or the rate limit"},
        503: {
            "description": "`not_configured`, `model_busy`, `model_unavailable`, `timeout` "
            "(Retry-After)"
        },
    },
)
async def ask(data: AIChatRequest, user: CurrentUser, session: SessionDep):
    """Ask the AI assistant. Send the whole conversation (at most 20 turns) each time; nothing
    is stored. The answer uses the platform's live context (price, news sentiment and headlines,
    upcoming high-impact USD events) and is educational, not investment advice. One unit of the
    daily quota per answer (`GET /ai/chat/quota`); a failed model call does not count.
    With `triad_setup_id` or `triad_at`, TRIAD's pushed signal or near miss and its SHAP
    factors are added, so the answer explains that decision (demo / forward test)."""
    chat.require_enabled()
    language = data.language or await default_language(session, user)
    messages = [m.model_dump() for m in data.messages]
    triad = None
    if data.triad_setup_id is not None or data.triad_at is not None:
        triad = chat.TriadQuestion(setup_id=data.triad_setup_id, at=data.triad_at)
    apex = chat.ApexQuestion(
        setup_id=data.apex_setup_id,
        symbol=data.apex_symbol,
        what_if_price=data.what_if_price,
        include_context=data.include_apex_context,
    )
    return await chat.answer(
        session,
        get_redis(),
        user,
        messages,
        language,
        data.instrument_id,
        triad=triad,
        apex=apex,
    )


@router.get("/quota", response_model=AIChatQuota)
async def ask_quota(user: CurrentUser):
    """Questions left today (UTC day)."""
    return await chat.quota(get_redis(), user)


@router.get("/suggestions", response_model=AIChatSuggestionsResponse)
async def chat_suggestions(
    user: CurrentUser,
    session: SessionDep,
    symbol: Annotated[str, Query(max_length=24)] = "XAUUSD",
    language: Literal["ar", "en"] | None = None,
) -> AIChatSuggestionsResponse:
    """Contextual quick-prompt chips grounded in live GOLD APEX setups & Near-Miss Radar."""
    lang = language or await default_language(session, user)
    data = await apex_chat_context.get_chat_suggestions(
        session, user, symbol=symbol, language=lang
    )
    return AIChatSuggestionsResponse(**data)
