"""Client of the news-nlp container (docs/news-nlp.md): the frozen F2 FinBERT headline
classifier, finbert-gold-v1 (PREREG_SENTIMENT §11)."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import get_settings


class ClassifierUnavailable(Exception):
    """news-nlp is off, unreachable, has no model loaded, or answered with an error."""


# tests set a mock transport here (no network)
transport: httpx.AsyncBaseTransport | None = None


async def classify(texts: list[str]) -> dict[str, Any]:
    settings = get_settings()
    if not settings.news_nlp_enabled:
        raise ClassifierUnavailable("The news classifier is turned off (NEWS_NLP_ENABLED=false)")
    try:
        async with httpx.AsyncClient(
            base_url=settings.news_nlp_url.rstrip("/"),
            timeout=settings.news_nlp_timeout_seconds,
            transport=transport,
        ) as client:
            response = await client.post("/classify", json={"texts": texts})
    except httpx.HTTPError as exc:
        raise ClassifierUnavailable(f"news-nlp unreachable ({type(exc).__name__})") from exc
    if response.status_code != 200:
        raise ClassifierUnavailable(f"news-nlp answered {response.status_code}")
    body = response.json()
    if len(body.get("results", [])) != len(texts):
        raise ClassifierUnavailable("news-nlp returned a different number of results")
    return body
