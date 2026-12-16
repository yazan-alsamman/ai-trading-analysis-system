"""Client of the chart-reader container (chart-reader/app.py): support and resistance read from
the screenshot's own pixels, without an LLM (CV-5, chart-vision/cv5/results/RESULTS.md).

Used only when the levels engine was skipped (the platform has no candles for this chart), and
only when ``CHART_READER_ENABLED`` is on (default off). The reader's levels then replace the
vision model's; the model's own are kept in ``model_reading``, and the model still gives the
symbol, timeframe, patterns and summary. Any failure keeps the model's levels and records why in
``reader_skipped``.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import get_settings
from app.vision.schemas import ChartAnalysis, ModelReading, ReaderInfo

logger = logging.getLogger(__name__)

# tests set a mock transport here (no network)
transport: httpx.AsyncBaseTransport | None = None


class ReaderUnavailable(Exception):
    """chart-reader is unreachable, has no model loaded, or answered with an error."""


def enabled() -> bool:
    return get_settings().chart_reader_enabled


async def read(data: bytes) -> dict[str, Any]:
    """The reader's answer for the uploaded image bytes. Raises :class:`ReaderUnavailable`."""
    settings = get_settings()
    try:
        async with httpx.AsyncClient(
            base_url=settings.chart_reader_url.rstrip("/"),
            timeout=settings.chart_reader_timeout_seconds,
            transport=transport,
        ) as client:
            response = await client.post(
                "/read", content=data, headers={"Content-Type": "application/octet-stream"}
            )
    except httpx.HTTPError as exc:
        raise ReaderUnavailable(f"unreachable ({type(exc).__name__})") from exc
    if response.status_code != 200:
        raise ReaderUnavailable(f"answered {response.status_code}")
    return response.json()


def apply(analysis: ChartAnalysis, body: dict[str, Any]) -> ChartAnalysis:
    """The analysis with the reader's levels; unchanged (with ``reader_skipped``) when the
    reader found none."""
    support = [float(p) for p in body.get("support") or []]
    resistance = [float(p) for p in body.get("resistance") or []]
    if not support and not resistance:
        if not body.get("plot_area"):
            reason = "no_plot_area"
        elif not body.get("axis"):
            reason = "no_axis"
        else:
            reason = "no_levels"
        return analysis.model_copy(update={"reader_skipped": reason})
    kept = ModelReading(
        trend=analysis.trend,
        trend_strength=analysis.trend_strength,
        support_levels=analysis.support_levels,
        resistance_levels=analysis.resistance_levels,
        idea=analysis.idea,
        summary=analysis.summary,
    )
    info = ReaderInfo(
        version=str(body.get("version", "")),
        candles=int(body.get("candles") or 0),
        last_close=body.get("last_close"),
        atr=body.get("atr"),
    )
    return analysis.model_copy(
        update={
            "support_levels": support,
            "resistance_levels": resistance,
            "levels_source": "reader",
            "reader": info,
            "model_reading": kept,
        }
    )


async def with_reader(analysis: ChartAnalysis, data: bytes) -> ChartAnalysis:
    """Called by the service after the engine was skipped; never raises."""
    if not enabled():
        return analysis
    try:
        body = await read(data)
    except ReaderUnavailable as exc:
        logger.warning("chart reader unavailable: %s", exc)
        return analysis.model_copy(update={"reader_skipped": "unavailable"})
    except Exception:  # noqa: BLE001 - the model's levels are still a valid answer
        logger.exception("chart reader failed")
        return analysis.model_copy(update={"reader_skipped": "error"})
    logger.info(
        "chart reader levels=%d+%d candles=%s %sms",
        len(body.get("support") or []), len(body.get("resistance") or []),
        body.get("candles"), body.get("elapsed_ms"),
    )  # fmt: skip
    return apply(analysis, body)
