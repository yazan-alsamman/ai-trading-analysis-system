"""Celery maintenance task for the daily GOLD APEX Self-Learning Pillar Health Monitor."""

from __future__ import annotations

import asyncio
import logging

from app.db.session import SessionLocal
from app.services import apex_learning
from app.tasks import celery_app

logger = logging.getLogger(__name__)


async def _run_health_monitor() -> int:
    async with SessionLocal() as session:
        rows = await apex_learning.evaluate_all_pillars(session)
        return len(rows)


@celery_app.task(name="apex.evaluate_pillar_health")
def evaluate_pillar_health() -> dict[str, int]:
    """Run daily CUSUM + Bayesian Edge + Slippage Drift audit across all APEX pillars."""
    count = asyncio.run(_run_health_monitor())
    logger.info("apex.evaluate_pillar_health completed for %d pillars", count)
    return {"pillars_evaluated": count}
