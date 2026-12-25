"""The missing-price guard (step E8a2, preregistration E8a2-price-guard-v1; a change AFTER the
test). Layer B was fitted on histories whose trades were all priced; step E8a showed that without
prices it still ranks traders but its probabilities are far too high. So with 10 or more closed
trades and a price coverage below 0.90, or no price source at all, the report withholds the
outcome score, the final score with its band and grade, and the model-explanation weak points.

coverage = the share of the history's closed trades for which the engine computed per-trade
price facts (``evaluation.facts[trade_id].covered``); 0 with no price source; None with no trade.
"""

from __future__ import annotations

from dataclasses import dataclass

THRESHOLD = 0.90
MIN_TRADES = 10  # Layer B is used from 10 closed trades; below that nothing is withheld
REASON = "prices_unavailable"
TYPE_NOTE = (
    "Price features were unavailable (price coverage below 0.90 or no price source); the type "
    "is estimated without them."
)


@dataclass(frozen=True)
class Guard:
    coverage: float | None
    withheld: bool


def coverage(evaluation) -> float | None:
    trades = evaluation.history.trades
    if not trades:
        return None
    facts = evaluation.facts or {}
    covered = sum(1 for t in trades if (f := facts.get(t.trade_id)) is not None and f.covered)
    return covered / len(trades)


def check(evaluation) -> Guard:
    value = coverage(evaluation)
    n = len(evaluation.history.trades)
    return Guard(value, n >= MIN_TRADES and (value is None or value < THRESHOLD))
