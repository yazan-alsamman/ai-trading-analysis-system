"""TRIAD decisions explained to the assistant (ai-service/triad/docs/WHY_SHAP.md §5-6).

When a question is about a TRIAD setup or minute, the assistant's context gets the matching
pushed events in a compact form: the signal (or the brain's near miss) with the SHAP ``why``
reduced to its top factors, and the rules Fadi set for explaining them. Nothing is computed
here and nothing goes to the VPS: everything comes from what TRIAD already pushed."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.triad import TriadEvent

WINDOW = timedelta(minutes=1)
MAX_EVENTS = 6
EXPLAINED = ("signal", "signal_skipped", "candidate_scored")
SIGNAL_KEYS = (
    "book",
    "side",
    "ref_price",
    "sl_dist",
    "tp_dist",
    "exit_utc",
    "score",
    "threshold",
    "gap",
    "weight",
    "reason",
)
WHY_KEYS = (
    "brain",
    "model",
    "output",
    "score_unit",
    "base_value",
    "score",
    "threshold",
    "sum_for",
    "sum_against",
    "prob",
    "base_prob",
    "family",
    "note",
)
FACTOR_KEYS = ("feature", "value", "value_text", "shap", "effect", "meaning", "meaning_ar")

# Fadi's rules for explaining SHAP (WHY_SHAP.md §5.4 and §6)
RULES = (
    (Path(__file__).parents[1] / "assistant" / "prompts" / "triad_why_v1.md")
    .read_text(encoding="utf-8")
    .strip()
)


def compact_why(why: Any) -> dict[str, Any] | None:
    """The fields the LLM needs (WHY_SHAP.md §5.3): top factors only."""
    if not isinstance(why, dict):
        return None
    if "error" in why:
        return {"error": str(why["error"])[:200]}
    out = {k: why[k] for k in WHY_KEYS if why.get(k) is not None}
    factors = [f for f in why.get("factors") or [] if isinstance(f, dict) and f.get("top")]
    out["factors"] = [{k: f[k] for k in FACTOR_KEYS if f.get(k) is not None} for f in factors[:8]]
    return out


def compact_event(event: TriadEvent) -> dict[str, Any]:
    data = event.data or {}
    item: dict[str, Any] = {
        "type": event.type,
        "brain": event.brain,
        "time_utc": f"{event.ts:%Y-%m-%d %H:%M}",
    }
    if event.setup_id:
        item["setup_id"] = event.setup_id
    item.update({k: data[k] for k in SIGNAL_KEYS if data.get(k) is not None})
    why = compact_why(data.get("why"))
    if why is not None:
        item["why"] = why
    return item


async def events_for(
    session: AsyncSession, *, setup_id: str | None, at: datetime | None
) -> list[TriadEvent]:
    """The setup's signal (or skip) and, for a minute, every brain's signal, skip or near miss
    within one minute of it."""
    filters = []
    if setup_id is not None:
        filters.append(TriadEvent.setup_id == setup_id)
    if at is not None:
        filters.append(and_(TriadEvent.ts >= at - WINDOW, TriadEvent.ts <= at + WINDOW))
    if not filters:
        return []
    rows = await session.scalars(
        select(TriadEvent)
        .where(TriadEvent.type.in_(EXPLAINED), *filters)
        .order_by(TriadEvent.ts, TriadEvent.brain, TriadEvent.id)
        .limit(MAX_EVENTS)
    )
    return list(rows)


async def context_lines(
    session: AsyncSession, *, setup_id: str | None, at: datetime | None
) -> list[str]:
    events = await events_for(session, setup_id=setup_id, at=at)
    asked = f"setup {setup_id}" if setup_id else f"{at:%Y-%m-%d %H:%M} UTC"
    if not events:
        return [
            RULES,
            f"The user asks about TRIAD at {asked}. TRIAD pushed no signal and no near miss "
            "there: no brain had a candidate at that minute. Say so; do not guess a reason.",
        ]
    body = json.dumps([compact_event(e) for e in events], ensure_ascii=False, default=str)
    return [RULES, f"The user asks about TRIAD at {asked}. Events:", body]
