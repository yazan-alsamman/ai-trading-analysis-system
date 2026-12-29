"""Evidence sufficiency, and how a label is read from its measures."""

from collections.abc import Callable

from app.trader.ledger import Level, weakest
from app.trader.profile.models import Label, Metric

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
    basis: str = "trade",
    n_effective: int | None = None,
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
        unit_basis=basis,
        n_effective=n_effective,
    )


def not_assessable(name: str, why: str, *, unit: str = "trades", excluded: int = 0) -> Metric:
    return Metric(name, unit, 0, 0, excluded, "not_assessable", missing=why)


def label(
    name: str,
    metrics: list[Metric],
    holds: Callable[[], bool] | None = None,
    *,
    at_least: int | None = None,
    value: float | str | None = None,
    interval: tuple[float, float] | None = None,
    details: dict | None = None,
) -> Label:
    """Two ways to decide a label.

    ``holds`` ("all of"): only when every measure has sufficient evidence.
    ``at_least=k`` ("any of" is 1): shown as soon as k sufficient measures are met, since a missing
    one cannot cancel them; not shown only if k could not be met even counting every missing one.
    """
    sufficient = [m for m in metrics if m.evidence == "sufficient"]
    status, decided = None, []
    if at_least is None:
        if len(sufficient) == len(metrics):
            status, decided = "shown" if holds() else "not_shown", metrics
    else:
        met = [m for m in sufficient if m.met]
        if len(met) >= at_least:
            status, decided = "shown", met
        elif len(met) + len(metrics) - len(sufficient) < at_least:
            status, decided = "not_shown", [m for m in sufficient if not m.met]

    if status:
        evidence = "sufficient"
    else:
        evidence = max((m.evidence for m in metrics), key=WORST.index)
        nothing = all(m.evidence == "not_assessable" for m in metrics)
        status = "not_assessable" if nothing else "insufficient_evidence"
    levels = [m.level for m in (decided or sufficient)]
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
        decided_by=[m.name for m in decided],
        details=details or {},
    )
