"""The style-change check (preregistration E4e-style-change-v1, A1): the frozen trader-type
classifier on the early and the recent half of a history.

    assessed    only with at least 60 closed trades (else "not_assessed", "too_few_trades")
    halves      the trades in the engine's order (entry time, then id): the first floor(n/2)
                are the early half, the rest the recent half (the middle trade goes to the
                recent half when n is odd)
    balances    each half keeps the starting balance and the real cash flows; every trade of
                the other half enters as an "adjustment" cash flow of its net result at its
                close time, so each trade keeps its real account balance
    features    the classifier's engine features of each half, from the whole history's
                per-trade price facts and news check (reused, as the bootstrap reuses them)
    detected    neither half unclear; both top probabilities >= 0.5; the top types differ;
                the pair is not conservative/disciplined or novice/gambler

The check only adds trader_type.style_change: the whole-history type, Layer A, Layer B, the final
score, its band and grade are not touched. Stateless; nothing about the trader is stored.
"""

from __future__ import annotations

from collections.abc import Mapping

from app.trader.classifier import CATEGORICAL, NUMERIC, TraderClassifier
from app.trader.engine.derive import derive
from app.trader.engine.features import FEATURES, Inputs
from app.trader.engine.history import CashFlow, History

MIN_TRADES = 60
TOP_PROBABILITY_MIN = 0.5
SIMILAR_PAIRS = (frozenset({"conservative", "disciplined"}), frozenset({"novice", "gambler"}))
TOO_FEW_TRADES = "too_few_trades"
REASONS = ("half_unclear", "top_below_0_5", "same_type", "similar_pair")
STATUSES = ("detected", "not_detected", "not_assessed")
INPUT_FEATURES = frozenset(NUMERIC) | frozenset(CATEGORICAL)
_SPECS = tuple(spec for spec in FEATURES if spec.name in INPUT_FEATURES)


def split_counts(n: int) -> tuple[int, int]:
    """(early, recent) sizes: equal, the middle trade to the recent half when n is odd."""
    return n // 2, n - n // 2


def half_history(history: History, keep: range) -> History:
    """The trades at positions ``keep``; the others become adjustment cash flows."""
    trades = history.trades
    kept = tuple(trades[i] for i in keep)
    others = [trades[i] for i in range(len(trades)) if i not in keep]
    flows = list(history.cash_flows) + [
        CashFlow(t.close_time, t.net_pnl, "adjustment") for t in others
    ]
    flows.sort(key=lambda f: f.time)
    return History(kept, history.currency, history.contract_size, history.starting_balance,
                   tuple(flows), history.symbol, history.issues)  # fmt: skip


def halves(history: History) -> tuple[History, History]:
    early, _ = split_counts(len(history.trades))
    n = len(history.trades)
    return half_history(history, range(0, early)), half_history(history, range(early, n))


def half_features(evaluation, half: History, settings: Mapping) -> dict:
    """The classifier's input features of one half (plain values), reusing the evaluation's
    per-trade facts, price-source reason and calendar."""
    facts = {t.trade_id: evaluation.facts[t.trade_id] for t in half.trades
             if t.trade_id in evaluation.facts}  # fmt: skip
    atr = {k: f.atr for k, f in facts.items() if f.covered and f.atr}
    x = Inputs(derive(half, atr, settings), settings, facts, evaluation.price_reason,
               evaluation.calendar)  # fmt: skip
    return {spec.name: getattr(f := spec.function(x), "value", f) for spec in _SPECS}


def decide(early: dict, recent: dict) -> tuple[str, str | None]:
    """The rule on two classifier outputs (each with top_class, top_probability, unclear)."""
    if early["unclear"] or recent["unclear"]:
        return "not_detected", "half_unclear"
    if min(early["top_probability"], recent["top_probability"]) < TOP_PROBABILITY_MIN:
        return "not_detected", "top_below_0_5"
    if early["top_class"] == recent["top_class"]:
        return "not_detected", "same_type"
    if frozenset({early["top_class"], recent["top_class"]}) in SIMILAR_PAIRS:
        return "not_detected", "similar_pair"
    return "detected", None


def not_assessed() -> dict:
    return {"status": "not_assessed", "reason": TOO_FEW_TRADES, "early": None, "recent": None}


def style_change(evaluation, settings: Mapping, classifier: TraderClassifier,
                 digits: int = 4) -> dict:  # fmt: skip
    """trader_type.style_change for one evaluated history."""
    history = evaluation.history
    if len(history.trades) < MIN_TRADES:
        return not_assessed()
    outs = []
    for half in halves(history):
        outs.append(classifier.classify(half_features(evaluation, half, settings),
                                        len(half.trades)))  # fmt: skip
    status, reason = decide(*outs)
    part = [{"top_type": o["top_class"], "top_probability": round(o["top_probability"], digits)}
            for o in outs]  # fmt: skip
    return {"status": status, "reason": reason, "early": part[0], "recent": part[1]}
