"""B2 before USD releases (app/ai/news_pre_release.py, GET /api/v1/ai/news/pre-release): off by
default; when on, the backend sends the USD high events and the last minute bars to ai-service."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI, Request

from app.ai import client as ai_client
from app.ai import news_pre_release as npr
from app.core.config import get_settings
from app.models.candle import Candle
from app.models.economic_event import EconomicEvent
from app.models.instrument import MarketType
from tests.market_utils import make_instrument

URL = "/api/v1/ai/news/pre-release"
SEEN: list[dict] = []

fake = FastAPI()


@fake.post("/v1/news/pre-release")
async def _answer(request: Request) -> dict:
    body = await request.json()
    SEEN.append(body)
    return {
        "status": "not_ready",
        "version": "news-b2-v1",
        "label": "size estimate, no direction",
        "clusters": [],
    }


def _event(key: str, title: str, impact: str, at: datetime, currency: str = "USD"):
    return EconomicEvent(
        event_key=key,
        source="forexfactory_live",
        currency=currency,
        title=title,
        impact=impact,
        scheduled_at=at,
        scheduled_date=at.date(),
        fetched_at=datetime.now(UTC) - timedelta(hours=1),
        content_hash=key,
    )


async def test_off_by_default(client, trader_headers) -> None:
    assert (await client.get(URL)).status_code == 401
    r = await client.get(URL, headers=trader_headers)
    assert r.status_code == 200 and r.json()["status"] == "disabled"
    assert r.json()["clusters"] == [] and r.json()["label_ar"]


async def test_sends_usd_high_events_and_last_bars(
    session, client, trader_headers, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_news_pre_release_enabled", True)
    real = ai_client.AIServiceClient
    monkeypatch.setattr(
        ai_client,
        "AIServiceClient",
        lambda: real("http://fake", transport=httpx.ASGITransport(app=fake), backoff=0),
    )
    gold = await make_instrument(session, "XAU/USD", "fxpro", MarketType.commodity)
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    session.add_all(
        Candle(
            instrument_id=gold.id,
            ts=now - timedelta(minutes=k),
            open=4000.0 + k / 10,
            high=4001.0 + k / 10,
            low=3999.0 + k / 10,
            close=4000.0 + k / 10,
            volume=1.0,
            source="fxpro_ctrader",
        )
        for k in range(1, 160)
    )
    soon = now + timedelta(hours=2)
    session.add_all(
        [
            _event("nfp", "Non-Farm Employment Change", "high", soon),
            _event("ur", "Unemployment Rate", "high", soon),
            _event("pmi", "Chicago PMI", "medium", soon),
            _event("eur", "German Prelim CPI m/m", "high", soon, currency="EUR"),
            _event("late", "CPI m/m", "high", now + timedelta(hours=30)),
            _event("recent", "Core CPI m/m", "high", now - timedelta(minutes=30)),
            _event("old", "ISM Manufacturing PMI", "high", now - timedelta(minutes=90)),
        ]
    )
    await session.commit()
    SEEN.clear()
    r = await client.get(URL, headers=trader_headers)
    assert r.status_code == 200 and r.json()["status"] == "not_ready"
    (body,) = SEEN
    assert sorted(e["title"] for e in body["events"]) == [
        "Core CPI m/m",
        "Non-Farm Employment Change",
        "Unemployment Rate",
    ]
    assert len(body["bars"]) == npr.BARS
    ts = [datetime.fromisoformat(b["ts"]) for b in body["bars"]]
    assert ts == sorted(ts) and max(ts) < datetime.fromisoformat(body["now"])
