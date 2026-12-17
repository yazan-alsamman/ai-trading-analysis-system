"""Evidence sufficiency, and how a label is read from its measures."""

from collections.abc import Callable

from app.ledger import Level, weakest
from app.profile.models import Label, Metric

WORST = ("sufficient", "limited", "insufficient", "not_assessable")  # from best to worst


def metric(
    name: str,
    n: int,
    minimum: int,
    settings: dict,
    *,
    unit: str = "trades",
    excluded: int = 0,
    levels: list[Level] = (),
    value: float | None = None,
    interval: tuple[float, float] | None = None,
    met: bool | None = None,
    missing: str = "",
    details: dict | None = None,
) -> Metric:
    """``value``, ``interval`` and ``met`` are kept only as far as the evidence allows."""
    if n >= minimum:
        evidence, missing = "sufficient", ""
    else:
        evidence = "limited" if n >= minimum * settings["limited_share"] else "insufficient"
        missing = missing or f"needs {minimum - n} more {unit}"
        met = None
    if evidence == "insufficient":
        value = interval = None
    return Metric(
        name=name,
        unit=unit,
        n=n,
        minimum=minimum,
        excluded=excluded,
        evidence=evidence,
        value=value,
        interval=interval,
        level=weakest(*levels) if levels else Level.U,
        met=met,
        missing=missing,
        details=details or {},
    )


def not_assessable(name: str, why: str, *, unit: str = "trades", excluded: int = 0) -> Metric:
    return Metric(name, unit, 0, 0, excluded, "not_assessable", missing=why)


def label(
    name: str,
    metrics: list[Metric],
    holds: Callable[[], bool],
    *,
    value: float | str | None = None,
    interval: tuple[float, float] | None = None,
    details: dict | None = None,
) -> Label:
    """A label is decided only when every one of its measures has sufficient evidence."""
    evidence = max((m.evidence for m in metrics), key=WORST.index)
    if all(m.evidence == "not_assessable" for m in metrics):
        status = "not_assessable"
    elif evidence != "sufficient":
        status = "insufficient_evidence"
    else:
        status = "shown" if holds() else "not_shown"
    levels = [m.level for m in metrics if m.evidence == "sufficient"]
    level = weakest(*levels) if levels else Level.U
    return Label(
        name=name,
        status=status,
        evidence=evidence,
        level=level,
        estimated=level in (Level.E, Level.I),
        metrics=metrics,
        value=value,
        interval=interval,
        missing=[f"{m.name}: {m.missing}" for m in metrics if m.missing],
        details=details or {},
    )
