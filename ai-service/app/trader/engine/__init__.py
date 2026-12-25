"""Trader Report Scoring Engine, version 1 (Component 3, decisions 69-72): the normalised input,
features, behaviour detectors and the Layer A rule score. Imports no other ai-service module."""

from dataclasses import dataclass

from app.trader.engine.config import EngineConfig, default_engine_config, load_engine_config
from app.trader.engine.derive import Derived, derive
from app.trader.engine.detectors import Detection, run_detectors
from app.trader.engine.features import Feature, Inputs, compute_features
from app.trader.engine.history import (
    CashFlow,
    ClippedPrices,
    FutureAccessError,
    History,
    Trade,
    clip,
    normalise,
)
from app.trader.engine.prices import price_facts

NO_SOURCE = "no prices for the period (no candle source)"
NO_UTC = (
    "no prices for the period: the report's clock offset is unknown (it is measured from prices)"
)
NOT_COVERED = "no prices for the period"


@dataclass(frozen=True)
class Evaluation:
    history: History
    derived: Derived
    features: dict[str, Feature]
    detectors: dict[str, Detection]
    prices: ClippedPrices | None
    facts: dict  # trade id -> PriceFacts
    price_reason: str | None = None  # why there are no price facts, if there are none
    calendar: object | None = None  # the calendar the features read (reused by the bootstrap)


def evaluate(
    history: History, candles=None, calendar=None, config: EngineConfig | None = None
) -> Evaluation:
    """Features and detectors of one history. ``candles``: an M1 source (UTC; clipped here at
    the history's last close before anything reads it); ``calendar``: the economic calendar."""
    config = config or default_engine_config()
    s = config.features
    prices = clip(candles, history)
    facts = price_facts(history, prices, s)
    if candles is None:
        reason = NO_SOURCE
    elif prices is None:
        reason = NO_UTC
    else:
        reason = None if any(f.covered for f in facts.values()) else NOT_COVERED
    atr = {k: f.atr for k, f in facts.items() if f.covered and f.atr}
    derived = derive(history, atr, s)
    inputs = Inputs(derived, s, facts, reason, calendar)
    return Evaluation(
        history,
        derived,
        compute_features(inputs),
        run_detectors(derived, config.detectors, s),
        prices,
        facts,
        reason,
        calendar,
    )


__all__ = [
    "CashFlow",
    "ClippedPrices",
    "Detection",
    "EngineConfig",
    "Evaluation",
    "Feature",
    "FutureAccessError",
    "History",
    "Trade",
    "evaluate",
    "load_engine_config",
    "normalise",
]
