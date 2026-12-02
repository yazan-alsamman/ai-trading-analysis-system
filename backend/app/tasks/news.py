"""News tasks on the default queue (the ``worker`` service).

- ``news.fetch`` (beat, every 5 minutes): due RSS feeds and optional Finnhub gold headlines.
  Requests have a 10 s deadline and a 2 MB cap by default. The task has a 60 s hard limit.
- ``news.classify`` (beat, every 5 minutes, 2 minutes after the fetch): FinBERT labels for new
  gold headlines through the news-nlp service (``app.news.scoring``), when ``NEWS_NLP_ENABLED``.
- ``news.cleanup`` (beat, daily): retention (``NEWS_RETENTION_DAYS``).
"""

import logging

from app.core.config import get_settings
from app.news import scoring, service
from app.news.classifier import ClassifierUnavailable
from app.tasks import celery_app
from app.tasks.signals import run_async

logger = logging.getLogger(__name__)


@celery_app.task(name="news.fetch", soft_time_limit=45, time_limit=60, ignore_result=True)
def fetch() -> dict:
    settings = get_settings()
    if not (settings.news_rss_enabled or settings.news_finnhub_enabled):
        return {"disabled": True}
    report = run_async(service.fetch_scheduled)
    if report:
        logger.info("news.fetch %s", report)
    return report


@celery_app.task(name="news.classify", soft_time_limit=100, time_limit=120, ignore_result=True)
def classify() -> dict:
    if not get_settings().news_nlp_enabled:
        return {"disabled": True}
    try:
        report = run_async(lambda factory, _redis: scoring.score_pending(factory))
    except ClassifierUnavailable as exc:
        # news-nlp down or restarting: the articles stay unscored, the next run retries
        logger.warning("news.classify skipped: %s", exc)
        return {"error": str(exc)}
    if report.get("scored"):
        logger.info("news.classify %s", report)
    return report


@celery_app.task(name="news.cleanup")
def cleanup() -> int:
    deleted = run_async(lambda factory, _redis: service.cleanup(factory))
    logger.info("news.cleanup deleted=%d", deleted)
    return deleted
