"""Automatic FinBERT scoring of stored headlines (``news.classify``, every 5 minutes).

Picks English articles with no sentiment yet, newest first, within ``LOOKBACK``, sends their
titles to the news-nlp service and stores the label, score (P(positive) - P(negative)), model
and time. Labels that are already stored (pushed through ``POST /ingest/news/sentiment`` or an
earlier run) are never overwritten.

Which articles count is ``NEWS_NLP_SCOPE``:

- ``gold_strict`` (default): tagged to a gold instrument and the title names gold (gold, bullion,
  XAU, precious metals). General market wraps the tagger linked to gold are left out.
- ``gold``: tagged to a gold instrument.
- ``all``: every English article.

The model was fine-tuned for "good or bad for gold", so outside gold its label is only a rough
tone (PREREG section 11). Switching the scope never deletes stored labels.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import bindparam, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.models.instrument import Instrument
from app.models.news import NewsArticle, NewsArticleInstrument, SentimentLabel
from app.news import classifier

logger = logging.getLogger(__name__)

GOLD_SYMBOLS = ("XAU/USD", "XAUUSD")
# PostgreSQL word boundaries: "gold" and "XAU/USD" match, "Goldman" and "golden" do not
GOLD_TITLE = r"\m(gold|bullion|xau|xauusd|precious metals?)\M"
LOOKBACK = timedelta(days=30)
PER_RUN = 64
BATCH = 32  # the backend's own request limit for one classify call


async def pending(
    session: AsyncSession, now: datetime, scope: str = "gold_strict", limit: int = PER_RUN
) -> list[tuple]:
    """(id, title) of unscored English headlines in the scope, newest first."""
    a, t = NewsArticle, NewsArticleInstrument
    query = select(a.id, a.title).where(
        a.sentiment_label.is_(None), a.language == "en", a.published_at >= now - LOOKBACK
    )
    if scope in ("gold", "gold_strict"):
        query = query.where(
            exists()
            .where(t.article_id == a.id)
            .where(t.instrument_id == Instrument.id)
            .where(Instrument.symbol.in_(GOLD_SYMBOLS))
        )
    if scope == "gold_strict":
        query = query.where(a.title.op("~*")(GOLD_TITLE))
    rows = await session.execute(query.order_by(a.published_at.desc()).limit(limit))
    return [(aid, title) for aid, title in rows.all() if title and title.strip()]


async def score_pending(
    session_factory: async_sessionmaker[AsyncSession],
    now: datetime | None = None,
    limit: int = PER_RUN,
) -> dict[str, Any]:
    """One run. Raises ``classifier.ClassifierUnavailable`` when news-nlp cannot answer (the
    articles stay unscored and the next run tries again)."""
    settings = get_settings()
    if not settings.news_nlp_enabled:
        return {"disabled": True}
    now = now or datetime.now(UTC)
    async with session_factory() as session:
        todo = await pending(session, now, settings.news_nlp_scope, limit)
        if not todo:
            return {"scored": 0}
        scored = 0
        for start in range(0, len(todo), BATCH):
            chunk = todo[start : start + BATCH]
            result = await classifier.classify([title[:1000] for _, title in chunk])
            model = result["model"]
            at = datetime.now(UTC)
            params = [
                {
                    "b_id": aid,
                    "label": SentimentLabel(row["label"]),
                    "score": max(-1.0, min(1.0, float(row["score"]))),
                    "model": str(model)[:64],
                    "at": at,
                }
                for (aid, _), row in zip(chunk, result["results"], strict=True)
            ]
            table = NewsArticle.__table__
            await session.execute(
                update(table)
                .where(table.c.id == bindparam("b_id"))
                .where(table.c.sentiment_label.is_(None))
                .values(
                    sentiment_label=bindparam("label"),
                    sentiment_score=bindparam("score"),
                    sentiment_model=bindparam("model"),
                    sentiment_at=bindparam("at"),
                ),
                params,
            )
            await session.commit()
            scored += len(params)
    return {"scored": scored}
