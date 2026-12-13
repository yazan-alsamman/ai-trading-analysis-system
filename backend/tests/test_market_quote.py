"""GET /market/instruments/{id}/quote and /market/quotes: the latest price and its 24 h change
against the 1m close exactly 24 h earlier; the AI chat quotes the same figure."""

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import chat
from app.models.instrument import MarketType
from app.schemas.market import CandleIn
from app.services import market_service
from tests.market_utils import make_instrument

BASE = "/api/v1/market"


def bar(ts: datetime, close: float, high: float | None = None, low: float | None = None):
    return CandleIn(ts=ts, open=close, high=high or close, low=low or close, close=close, volume=1)


async def _gold(session: AsyncSession, now: datetime):
    instrument = await make_instrument(
        session, "XAU/USD", source="fxpro", market=MarketType.commodity, price_precision=2
    )
    candles = [
        bar(now - timedelta(hours=26), 1900.0, high=2500.0),  # outside the window
        bar(now - timedelta(hours=24), 2000.0),  # the reference: exactly 24 h back
        bar(now - timedelta(hours=23, minutes=59), 1990.0, low=1980.0),
        bar(now - timedelta(hours=1), 2050.0, high=2060.0),
        bar(now, 2026.6),
    ]
    await market_service.upsert_candles(session, instrument.id, candles)
    await session.commit()
    return instrument


async def test_quote_and_the_chat_agree(client: AsyncClient, session, admin_headers) -> None:
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    gold = await _gold(session, now)
    res = await client.get(f"{BASE}/instruments/{gold.id}/quote", headers=admin_headers)
    assert res.status_code == 200, res.text
    q = res.json()
    assert q["symbol"] == "XAU/USD" and q["price"] == 2026.6 and q["ref_price"] == 2000.0
    assert round(q["change_24h"], 2) == 1.33 and round(q["change_24h_abs"], 2) == 26.6
    assert (q["high_24h"], q["low_24h"]) == (2060.0, 1980.0)
    assert q["market_closed"] is False

    many = await client.get(
        f"{BASE}/quotes", params={"instrument_id": [str(gold.id)]}, headers=admin_headers
    )
    assert many.status_code == 200 and many.json()[0]["change_24h"] == q["change_24h"]

    lines = await chat._price_lines(session, gold)
    assert "24 h change +1.33%" in lines[0] and "2,000.00" in lines[0]


async def test_quote_without_data(client: AsyncClient, session, admin_headers) -> None:
    empty = await make_instrument(session, "EUR/USD", source="fxpro")
    await session.commit()
    res = await client.get(f"{BASE}/instruments/{empty.id}/quote", headers=admin_headers)
    assert res.status_code == 404
    res = await client.get(
        f"{BASE}/quotes", params={"instrument_id": [str(empty.id)]}, headers=admin_headers
    )
    assert res.status_code == 200 and res.json() == []


async def test_arabic_context_and_no_calendar_events(session) -> None:
    context = await chat.build_context(session, "ar", None)
    assert "Answer language: Arabic" in context
    assert "(next 7 days): none in the platform data." in context  # never "see the calendar"
    assert context.rstrip().endswith("indicator abbreviations such as RSI are fine).")
    assert "no English words" in chat.prompt() and 'economic calendar" page' in chat.prompt()
