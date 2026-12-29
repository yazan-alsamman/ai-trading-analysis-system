"""B2 before USD high-impact releases (ai-service ``POST /v1/news/pre-release``): the 20-80 range
of gold's 60-minute move after the release, in dollars, labelled as a size estimate with no
direction (PREREG_NEWS_REVISED.md Addendum 2, PREREG_E7_FINAL.md P2.7).

Off unless ``AI_NEWS_PRE_RELEASE_ENABLED``; ai-service has its own flag and answers ``not_ready``
until its frozen params carry the 2026 cTrader coverage (after the single read). The backend only
gathers inputs: the calendar's USD high events from one hour ago (a cluster stays shown for the hour
after its release, ``released`` true) to ``AI_NEWS_PRE_RELEASE_HOURS`` ahead, and the last 130
one-minute XAU/USD bars (the hour before t0 of a release up to an hour old)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.calendar import service as calendar
from app.core.config import get_settings
from app.models.candle import Candle
from app.models.instrument import Instrument

SHOW_AFTER = timedelta(hours=1)  # ai-service keeps a cluster for the hour after its release
BARS = 130  # the hour before t0 of a release up to SHOW_AFTER old, plus a margin


class PreReleaseEvent(BaseModel):
    title: str
    currency: str
    impact: str
    scheduled_at: datetime


class PreReleaseBar(BaseModel):
    ts: datetime
    close: float


class PreReleaseRequest(BaseModel):
    symbol: str = "XAUUSD"
    now: datetime
    events: list[PreReleaseEvent]
    bars: list[PreReleaseBar]


class PreReleaseCluster(BaseModel):
    scheduled_at: datetime
    events: list[str]
    lead: str | None
    status: str  # ok | provisional | hidden_coverage | no_lead | no_bars
    released: bool = False  # the release time has passed; numbers are the final ones
    range_usd_q20: float | None = None
    range_usd_q50: float | None = None
    range_usd_q80: float | None = None
    coverage_2026: float | None = None
    reference_price: float | None = None


class PreReleaseResponse(BaseModel):
    status: str  # ok | disabled | not_ready
    version: str | None
    label: str
    label_ar: str = ""
    clusters: list[PreReleaseCluster]


async def build_request(
    session: AsyncSession, instrument: Instrument, now: datetime
) -> PreReleaseRequest:
    hours = get_settings().ai_news_pre_release_hours
    events = await calendar.latest_as_of(
        session,
        now - SHOW_AFTER,
        now + timedelta(hours=hours),
        currencies=["USD"],
        min_impact="high",
        timed_only=True,
    )
    rows = await session.scalars(
        select(Candle)
        .where(Candle.instrument_id == instrument.id, Candle.ts < now)
        .order_by(Candle.ts.desc())
        .limit(BARS)
    )
    bars = [PreReleaseBar(ts=c.ts, close=c.close) for c in reversed(list(rows))]
    return PreReleaseRequest(
        now=now,
        events=[
            PreReleaseEvent(
                title=e.title,
                currency=e.currency,
                impact=e.impact,
                scheduled_at=e.scheduled_at.astimezone(UTC),
            )
            for e in events
        ],
        bars=bars,
    )


INSTRUMENT = ("fxpro", "XAU/USD")


async def fetch(session: AsyncSession, now: datetime, client=None) -> PreReleaseResponse | None:
    """ai-service's answer for gold, or ``None`` when the instrument is not there. Raises the
    client's errors (``AIContractError``, ``AIUnavailableError``)."""
    from app.ai.client import AIServiceClient

    source, symbol = INSTRUMENT
    instrument = await session.scalar(
        select(Instrument).where(Instrument.source == source, Instrument.symbol == symbol)
    )
    if instrument is None:
        return None
    req = await build_request(session, instrument, now)
    request_id = f"news-pre-release-{now.astimezone(UTC):%Y-%m-%dT%H:%M}Z"
    own = client is None
    client = client or AIServiceClient()
    try:
        return await client.news_pre_release(req, request_id)
    finally:
        if own:
            await client.aclose()
