"""Signal BS Detector (docs/signal-detector.md). JWT only, stateless."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, SessionDep
from app.api.limits import COST_KEY
from app.core.config import get_settings
from app.core.redis import get_redis
from app.schemas.signal_detector import SignalDetectorRequest, SignalDetectorResponse
from app.signal_detector import service

router = APIRouter(prefix="/ai/signal-detector", tags=["signal-detector"])


@router.post(
    "",
    response_model=SignalDetectorResponse,
    openapi_extra={COST_KEY: get_settings().ai_chat_cost},
    responses={422: {"description": "empty text, more than 800 characters, or live_price <= 0"}},
)
async def detect(data: SignalDetectorRequest, user: CurrentUser, session: SessionDep):
    """Audit a trade signal pasted from a Telegram channel (Arabic, English or mixed): a
    credibility score out of 100, a verdict, red flags and an explanation in Arabic and English.

    The AI model only copies the signal's fields out of the text; its answer is used only when
    every price and hype phrase in it is written in the text. Otherwise (model off, busy, out of
    quota, invalid or invented values) the deterministic rule parser reads it (`meta.method` =
    `rules`, `meta.note` says why). The score is pure arithmetic, 7 rules from 100, on the XAU/USD
    scale 1.00 USD = 100 points. Without `live_price` the latest XAU/USD price on the platform is
    used. One unit of the assistant's daily quota when the model is asked (`GET /ai/chat/quota`);
    with none left the rules still answer. Nothing is stored. Educational, not financial
    advice."""
    return await service.detect(session, get_redis(), user, data.text, data.live_price)
