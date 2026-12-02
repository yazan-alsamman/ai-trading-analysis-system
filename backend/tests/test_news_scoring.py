"""``news.classify``: FinBERT labels for unscored English gold headlines through news-nlp
(mocked), without overwriting stored labels and without touching other markets."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.instrument import MarketType
from app.models.news import NewsArticle, NewsArticleInstrument, NewsSource, SentimentLabel
from app.news import classifier, scoring
from tests.market_utils import make_instrument

NOW = datetime.now(UTC).replace(microsecond=0)


@pytest.fixture
def nlp(monkeypatch: pytest.MonkeyPatch):
    """news-nlp on, answering "negative" for titles with "falls" and "positive" otherwise;
    returns the batches it received."""
    on = get_settings().model_copy(update={"news_nlp_enabled": True})
    monkeypatch.setattr(classifier, "get_settings", lambda: on)
    monkeypatch.setattr(scoring, "get_settings", lambda: on)
    seen: list[list[str]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["texts"]
        seen.append(texts)
        rows = [
            {
                "label": "negative" if "falls" in t else "positive",
                "probabilities": {"negative": 0.1, "neutral": 0.1, "positive": 0.8},
                "score": -0.7 if "falls" in t else 0.7,
            }
            for t in texts
        ]
        return httpx.Response(200, json={"model": "finbert-gold-v1", "results": rows})

    monkeypatch.setattr(classifier, "transport", httpx.MockTransport(respond))
    return seen


async def add(session: AsyncSession, eid: str, title: str, instruments=(), **over) -> NewsArticle:
    source = await session.scalar(select(NewsSource).where(NewsSource.key == "coindesk_rss"))
    article = NewsArticle(
        source_id=source.id,
        external_id=eid,
        url=f"https://news.example.com/{eid}",
        title=title,
        published_at=over.pop("published_at", NOW - timedelta(minutes=10)),
        **over,
    )
    session.add(article)
    await session.flush()
    for instrument in instruments:
        session.add(NewsArticleInstrument(article_id=article.id, instrument_id=instrument.id))
    await session.commit()
    return article


async def test_scores_only_unscored_english_gold_headlines(session_factory, session, nlp):
    gold = await make_instrument(
        session, "XAU/USD", source="twelvedata", market=MarketType.commodity
    )
    btc = await make_instrument(session, "BTC/USDT")
    up = await add(session, "g1", "Gold rises as dollar slips", [gold])
    down = await add(
        session,
        "g2",
        "Gold falls on strong jobs data",
        [gold, btc],
        published_at=NOW - timedelta(minutes=5),
    )
    kept = await add(
        session,
        "g3",
        "Gold falls again",
        [gold],
        sentiment_label=SentimentLabel.neutral,
        sentiment_score=0.0,
        sentiment_model="manual",
    )
    other = await add(session, "b1", "Bitcoin rallies", [btc])
    untagged = await add(session, "u1", "Markets wait for the Fed")
    arabic = await add(session, "a1", "الذهب يرتفع", [gold], language="ar")
    old = await add(session, "o1", "Gold rose", [gold], published_at=NOW - timedelta(days=45))

    report = await scoring.score_pending(session_factory, now=NOW)

    assert report == {"scored": 2}
    assert nlp == [["Gold falls on strong jobs data", "Gold rises as dollar slips"]]
    session.expire_all()
    rows = {a.id: a for a in (await session.scalars(select(NewsArticle))).all()}
    assert rows[up.id].sentiment_label == SentimentLabel.positive
    assert rows[up.id].sentiment_score == pytest.approx(0.7)
    assert rows[up.id].sentiment_model == "finbert-gold-v1"
    assert rows[up.id].sentiment_at is not None
    assert rows[down.id].sentiment_label == SentimentLabel.negative
    assert rows[kept.id].sentiment_label == SentimentLabel.neutral
    assert rows[kept.id].sentiment_model == "manual"
    for skipped in (other, untagged, arabic, old):
        assert rows[skipped.id].sentiment_label is None

    # a second run has nothing left to do and calls nothing
    assert await scoring.score_pending(session_factory, now=NOW) == {"scored": 0}
    assert len(nlp) == 1


async def test_batches_of_32(session_factory, session, nlp):
    gold = await make_instrument(session, "XAUUSD", source="fxpro", market=MarketType.commodity)
    for i in range(40):
        await add(session, f"n{i}", f"Gold headline {i}", [gold])
    assert await scoring.score_pending(session_factory, now=NOW) == {"scored": 40}
    assert [len(batch) for batch in nlp] == [32, 8]


async def test_off_and_unavailable(session_factory, session, nlp, monkeypatch):
    gold = await make_instrument(
        session, "XAU/USD", source="twelvedata", market=MarketType.commodity
    )
    await add(session, "g1", "Gold rises", [gold])

    off = get_settings().model_copy(update={"news_nlp_enabled": False})
    monkeypatch.setattr(scoring, "get_settings", lambda: off)
    assert await scoring.score_pending(session_factory, now=NOW) == {"disabled": True}
    assert nlp == []

    on = get_settings().model_copy(update={"news_nlp_enabled": True})
    monkeypatch.setattr(scoring, "get_settings", lambda: on)
    monkeypatch.setattr(
        classifier, "transport", httpx.MockTransport(lambda _r: httpx.Response(503))
    )
    with pytest.raises(classifier.ClassifierUnavailable):
        await scoring.score_pending(session_factory, now=NOW)
    session.expire_all()
    label = await session.scalar(select(NewsArticle.sentiment_label))
    assert label is None


def test_task_wiring():
    from app.tasks import celery_app
    from app.tasks import news as tasks

    entry = celery_app.conf.beat_schedule["news-classify"]
    assert entry["task"] == "news.classify"
    assert celery_app.conf.task_routes["news.*"] == {"queue": "maintenance"}
    assert tasks.classify.time_limit == 120


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        ("gold_strict", ["Spot XAU/USD slips", "Gold climbs to a record"]),
        (
            "gold",
            [
                "Spot XAU/USD slips",
                "Goldman Sachs upgrades stocks",
                "Asia session wrap: yields rise",
                "Gold climbs to a record",
            ],
        ),
        (
            "all",
            [
                "Bitcoin rallies",
                "Spot XAU/USD slips",
                "Goldman Sachs upgrades stocks",
                "Asia session wrap: yields rise",
                "Gold climbs to a record",
            ],
        ),
    ],
)
async def test_scope(session_factory, session, nlp, monkeypatch, scope, expected):
    on = get_settings().model_copy(update={"news_nlp_enabled": True, "news_nlp_scope": scope})
    monkeypatch.setattr(scoring, "get_settings", lambda: on)
    gold = await make_instrument(
        session, "XAU/USD", source="twelvedata", market=MarketType.commodity
    )
    btc = await make_instrument(session, "BTC/USDT")
    titles = [
        ("Gold climbs to a record", [gold]),
        ("Asia session wrap: yields rise", [gold]),
        ("Goldman Sachs upgrades stocks", [gold]),
        ("Spot XAU/USD slips", [gold]),
        ("Bitcoin rallies", [btc]),
    ]
    for i, (title, tags) in enumerate(titles):
        await add(session, f"s{i}", title, tags, published_at=NOW - timedelta(minutes=50 - i))
    assert await scoring.score_pending(session_factory, now=NOW) == {"scored": len(expected)}
    assert nlp == [expected]
