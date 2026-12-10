"""The chart-analysis engine (app/vision/engine.py): symbol and timeframe matching, the levels
from swing pivots, the zone to watch, and the swap of the model's levels for the engine's when
the platform has real candles for the uploaded chart."""

import math
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.ai import AISetup
from app.models.candle import Timeframe
from app.models.instrument import MarketType
from app.schemas.market import CandleIn
from app.services import market_service
from app.vision import engine
from app.vision.schemas import finalize
from tests.market_utils import make_instrument
from tests.test_chart_analysis_api import fake as fake  # noqa: F401 - the fixture
from tests.test_chart_analysis_api import post
from tests.test_chart_vision import answer, response
from tests.utils import bearer


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("XAU/USD", "XAUUSD"),
        ("xauusd", "XAUUSD"),
        ("OANDA:XAUUSD", "XAUUSD"),
        ("XAUUSD.r", "XAUUSD"),
        ("XAUUSDm", "XAUUSD"),
        ("Gold Spot / U.S. Dollar", "XAUUSD"),
        ("GOLD", "XAUUSD"),  # MT5 "GOLD, M1" (analysis 08ba5675)
        ("GOLD#", "XAUUSD"),
        ("GOLDm", "XAUUSD"),
        ("GOLD.s", "XAUUSD"),
        ("SILVER", "XAGUSD"),
        ("GOLDMAN", "GOLDMAN"),
        ("BTC/USDT", "BTCUSDT"),
        ("", None),
        (None, None),
    ],
)
def test_normalize_symbol(text, expected) -> None:
    assert engine.normalize_symbol(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("M5", "5m"),
        ("5m", "5m"),
        ("5", "5m"),
        ("1m", "1m"),
        ("H1", "1h"),
        ("1H", "1h"),
        ("30m", "15m"),  # not stored: the nearest below
        ("2h", "1h"),
        ("4H", "4h"),
        ("D", "1d"),
        ("1D", "1d"),
        ("W", "1d"),
        ("tick", None),
        (None, None),
    ],
)
def test_normalize_timeframe(text, expected) -> None:
    tf = engine.normalize_timeframe(text)
    assert (tf.value if tf else None) == expected


def wave(n: int = 200, base: float = 3600.0, drift: float = 0.0) -> engine.Bars:
    """A sine wave of period 40 bars (swing highs near base+10, lows near base-10)."""
    close = [base + 10 * math.sin(2 * math.pi * i / 40) + drift * i for i in range(n)]
    return engine.Bars([c + 1 for c in close], [c - 1 for c in close], close)


def test_levels_from_repeated_swings() -> None:
    lv = engine.compute_levels(wave())
    assert lv.trend == "sideways"
    assert lv.resistance and abs(lv.resistance[0] - 3611) < 1.5  # the repeated swing highs
    assert lv.support and abs(lv.support[0] - 3589) < 1.5
    assert all(r > lv.last_close for r in lv.resistance)
    assert all(s < lv.last_close for s in lv.support)
    assert len(lv.support) <= engine.MAX_LEVELS and len(lv.resistance) <= engine.MAX_LEVELS


def test_trend() -> None:
    assert engine.compute_levels(wave(drift=0.5)).trend == "up"
    assert engine.compute_levels(wave(drift=-0.5)).trend == "down"


def bar(o, h, lo, c):
    return SimpleNamespace(open=o, high=h, low=lo, close=c)


def test_resample_keeps_the_forming_bar() -> None:
    t0 = datetime(2026, 12, 2, 12, 3, tzinfo=UTC)  # 12:03: the 12:00 bucket is partial
    rows = [
        SimpleNamespace(
            ts=t0 + timedelta(minutes=i), open=10 + i, high=11 + i, low=9 + i, close=10.5 + i
        )
        for i in range(9)  # 12:03 .. 12:11
    ]
    bars = engine.resample(rows, 5)
    assert [b.ts.minute for b in bars] == [5, 10]  # partial oldest dropped, forming 12:10 kept
    first, forming = bars
    assert (first.open, first.high, first.low, first.close) == (12, 17, 11, 16.5)
    assert (forming.open, forming.high, forming.close) == (17, 19, 18.5)


def test_alignment_on_the_last_candle() -> None:
    ours = [bar(3600, 3602, 3599, 3601), bar(3601, 3605, 3600, 3604), bar(3604, 3606, 3603, 3603)]
    assert engine.align(ours, bar(3601.2, 3605.4, 3600.3, 3604.3)) == 1  # another broker, ~$0.3
    assert engine.align(ours, bar(3603, 3606, 3603, 3603)) == 2  # the newest match wins
    assert engine.align(ours, bar(3610, 3612, 3609, 3611)) is None  # not our chart
    assert engine.align(ours, bar(3601, 3609, 3600, 3604)) is None  # close fits, high does not


# --- against the database -----------------------------------------------------------------------


NOW = datetime.now(UTC).replace(second=0, microsecond=0)


async def gold(session: AsyncSession, n: int = 200, base: float = 3600.0, drift: float = 0.0):
    instrument = await make_instrument(
        session, "XAU/USD", source="fxpro", market=MarketType.commodity, price_precision=2
    )
    bars = wave(n, base, drift)
    start = NOW - timedelta(minutes=n - 1)
    opens = [bars.close[i - 1] if i else bars.close[0] for i in range(n)]
    candles = [
        CandleIn(
            ts=start + timedelta(minutes=i),
            open=opens[i],
            high=max(bars.high[i], opens[i] + 1),
            low=min(bars.low[i], opens[i] - 1),
            close=bars.close[i],
            volume=1,
        )
        for i in range(n)
    ]
    await market_service.upsert_candles(session, instrument.id, candles)
    await session.commit()
    return instrument


def axis(lo: float, hi: float) -> list[dict]:
    return [{"price": hi, "y": 0.1}, {"price": lo, "y": 0.9}]


async def last_bar(session: AsyncSession, instrument, back: int = 0) -> dict:
    c = (await market_service.get_candles(session, instrument.id, Timeframe.m1, limit=back + 1))[0]
    return {"open": c.open, "high": c.high, "low": c.low, "close": c.close}


async def test_engine_levels_replace_the_model_levels(
    client: AsyncClient, session: AsyncSession, make_user, fake
) -> None:
    instrument = await gold(session)
    user = await make_user("eng@example.com")
    last = await last_bar(session, instrument)
    fake.answers = [
        response(
            answer(
                symbol_guess="XAUUSD",
                timeframe_guess="1m",
                price_axis=axis(3560, 3640),
                last_candle={k: v + 0.3 for k, v in last.items()},  # another broker's feed
            )
        )
    ]
    body = (await post(client, bearer(create_access_token(user)))).json()
    r = body["result"]
    assert r["levels_source"] == "engine"
    assert r["engine"]["instrument_id"] == str(instrument.id)
    assert (r["engine"]["timeframe"], r["engine"]["setup_source"]) == ("1m", "levels")
    assert r["support_levels"] and r["resistance_levels"]
    # no open engine setup: wait, and no zone or price that would suggest an entry
    assert r["idea"]["action"] == "wait" and r["idea"]["confidence"] is None
    assert r["idea"]["entry_low"] is None and r["idea"]["entry"] is None
    assert r["engine_skipped"] is None
    # the model's own reading is kept aside
    assert r["model_reading"]["support_levels"] == [2380.5, 2391.0]
    assert r["model_reading"]["idea"]["action"] == "buy"


async def test_an_open_ai_setup_is_the_idea(session: AsyncSession, make_user) -> None:
    instrument = await gold(session)
    user = await make_user("eng2@example.com")
    session.add(
        AISetup(
            setup_id="s-1",
            instrument_id=instrument.id,
            profile="gold_levels",
            direction="buy",
            state="ACTIVE",
            entry=3595.0,
            sl=3585.0,
            tp=None,
            last_payload={},
            first_request_id="r",
            last_request_id="r",
        )
    )
    await session.commit()
    last = SimpleNamespace(**await last_bar(session, instrument))
    reading = await engine.read(
        session, user, symbols=["XAUUSD"], timeframes=["1m"], last_candle=last, language="ar"
    )
    assert not isinstance(reading, str) and reading.setup_source == "ai_setup"
    assert reading.idea["action"] == "buy" and reading.idea["stop_loss"] == 3585.0
    result = engine.apply(finalize(answer(), "ar"), reading)
    assert result.idea.entry == 3595.0 and result.idea.confidence is None
    assert "ليس توصية" in " ".join(result.reasoning)


async def test_why_the_engine_is_skipped(session: AsyncSession, make_user, monkeypatch) -> None:
    instrument = await gold(session, drift=0.2)  # no bar repeats an older one
    user = await make_user("eng3@example.com")
    last = SimpleNamespace(**await last_bar(session, instrument))
    old = SimpleNamespace(**await last_bar(session, instrument, back=150))
    far = SimpleNamespace(open=2400.0, high=2401.0, low=2399.0, close=2400.5)

    async def read(symbol="XAUUSD", tf="1m", candle=last, **kw):
        return await engine.read(
            session,
            user,
            symbols=[symbol],
            timeframes=[tf],
            last_candle=candle,
            language="en",
            **kw,
        )

    assert await read(candle=far) == "no_alignment"  # another market, or not our data
    # no readable last candle: gold is taken as current, on our newest bar, without setups
    latest = await read(candle=None)
    ours = await market_service.get_candles(session, instrument.id, Timeframe.m1, limit=500)
    assert not isinstance(latest, str) and latest.alignment == "latest"
    assert latest.as_of == ours[-1].ts and latest.setup_source == "levels"
    assert "could not be read" in latest.reasoning[2]
    monkeypatch.setattr(engine, "LATEST_FALLBACK", ())
    assert await read(candle=None) == "no_last_candle"  # other instruments keep the model's
    assert await read(symbol="EURUSD") == "not_covered"
    assert await read(tf=None) == "not_covered"
    assert await read(now=NOW + timedelta(days=10)) == "not_covered"  # our data is too old
    # an older candle of the same chart: aligned on that bar, without the open setups
    reading = await read(candle=old)
    expected = ours[engine.align(ours, old)].ts  # the newest bar that matches it
    assert not isinstance(reading, str) and reading.as_of == expected < ours[-1].ts
    assert reading.setup_source == "levels"


async def test_five_minutes_from_one_minute(session: AsyncSession, make_user) -> None:
    instrument = await gold(session, n=1200, drift=0.01)
    user = await make_user("eng5@example.com")
    ours = await market_service.get_candles(session, instrument.id, Timeframe.m1, limit=10)
    k = int(ours[-1].ts.timestamp()) // 300 * 300  # the 5m bar still forming
    part = [c for c in ours if int(c.ts.timestamp()) >= k]
    forming = SimpleNamespace(
        open=part[0].open,
        high=max(c.high for c in part),
        low=min(c.low for c in part),
        close=part[-1].close,
    )
    reading = await engine.read(
        session, user, symbols=["XAUUSD"], timeframes=["M5"], last_candle=forming, language="en"
    )
    assert not isinstance(reading, str) and reading.timeframe == Timeframe.m5
    assert reading.alignment == "matched" and int(reading.as_of.timestamp()) == k
    assert reading.bars >= engine.MIN_BARS


async def test_the_model_reading_stays_without_candles(
    client: AsyncClient, make_user, fake
) -> None:
    user = await make_user("eng4@example.com")
    fake.answers = [response(answer(symbol_guess="XAUUSD", timeframe_guess="1m"))]
    body = (await post(client, bearer(create_access_token(user)))).json()
    assert body["result"]["levels_source"] == "model" and body["result"]["engine"] is None
    assert body["result"]["engine_skipped"] == "not_covered"
