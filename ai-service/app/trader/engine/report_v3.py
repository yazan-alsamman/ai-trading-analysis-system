"""Report schema v3 (step E4b): the v2 report, with

    trader_type  the classifier's eight calibrated, floored probabilities, the top type, the
                 "Mixed / unclear profile" flag with its reasons, the model hashes, and
                 style_change (step E4e: the classifier on the early and the recent half of a
                 history of 60+ trades; app/trader/style_change.py)
    scores       rule_score (Layer A, as in v2, with its points lost), outcome_score (Score_B =
                 100 x P(good) from Layer B), final_score (0.5 x A + 0.5 x B) with its bootstrap
                 band and grade, and the confidence
    detectors    each with its validation status from docs/trader/model_card_detectors.md

and engine.version "trader-eval/0.5.2" (step E4c: the Layer B offset and the short-history
band rule, the band's reason null, "too_few_trading_days" or "too_few_usable_resamples"; step
E4e: trader_type.style_change); engine.version "trader-eval/0.6" (step E5: weak_points, the
money weak points, the Layer A weak points and the hindsight what-if; they change no score);
engine.version "trader-eval/0.6.1" (step E5c, decision 78: weak points by mean R with a bootstrap
test, the -1% rule and tiers, scores.outcome_score.contributions, the top-level what_if list);
engine.version "trader-eval/0.6.2" (step E5d: descriptive groups never model explanations, a
5-point Score_B gain rule, delta in the contributions); engine.version "trader-eval/0.6.3" (step
E8a2, after the test: with 10+ trades and price coverage below 0.90, or no price source, the
outcome score, final score, band, grade, confidence and model explanations are withheld with
reason "prices_unavailable"; app/trader/price_guard.py); engine.version "trader-eval/0.7" (step E6,
after the test: the narrative, app/trader/narrative/; it changes no other field).
v2's top-level "rule_score" moves into "scores". Schema:
app/trader/analysis/schema/report_v3.schema.json. Schemas v1 and v2 are unchanged.
"""

from __future__ import annotations

import time
from datetime import datetime
from functools import cache

from app.trader import price_guard
from app.trader.analysis import Sources
from app.trader.analysis.serialize import plain
from app.trader.classifier import CLASSES, FLOOR, TraderClassifier
from app.trader.engine.bootstrap import METHODS
from app.trader.engine.config import EngineConfig
from app.trader.engine.report import SCORE_DIGITS, _round, analyse_v2_report
from app.trader.final_score import (
    BOOTSTRAP_SEED,
    GRADES,
    RESAMPLES,
    WEIGHT_A,
    WEIGHT_B,
    LayerB,
    combine,
    feature_values,
    grade,
    score_band,
)
from app.trader.ledger import RulesConfig
from app.trader.narrative import narrative_section
from app.trader.report import parse_report
from app.trader.report.errors import ReportParseError
from app.trader.style_change import not_assessed, style_change
from app.trader.weak_points import weak_points

SCHEMA_VERSION = "3"
ENGINE_VERSION = "trader-eval/0.7"
NOT_YET_AVAILABLE: tuple[str, ...] = ()
PROBABILITY_DIGITS = 6
OUTCOME_LABEL = "Layer B: 100 x the modelled probability of a good outcome over 6 months"
FINAL_LABEL = "Final score: 0.5 x Layer A + 0.5 x Layer B"
GOOD_DEFINITION = (
    "good = over the next 6 months the closed-balance drawdown stays at or below 30% and the "
    "net return is above 0; a blown account is not good (synthetic outcomes, generator v1.3)"
)
# docs/trader/model_card_detectors.md, "Detector validation status" (step E3c)
VALIDATION_STATUS = {
    "revenge": ("validated with caveat", "low recall"),
    "martingale": ("validated with caveat", "low recall"),
    "grid": ("validated", None),
    "overtrading": ("validated with caveat", "validation false-positive rate above target"),
    "tilt": ("experimental", "not validated against the generator"),
    "no_stop": ("validated", None),
    "stop_moved_away": ("validated with caveat", "low recall"),
}
REASON_NAMES = {"low_probability": "low_probability", "out_of_distribution": "out_of_distribution"}


@cache
def models() -> tuple[TraderClassifier, LayerB]:
    """Loaded once per process (every hash checked); read-only afterwards."""
    return TraderClassifier.load(), LayerB.load()


def trader_type_section(
    classifier: TraderClassifier,
    features: dict,
    trades: int,
    evaluation=None,
    settings=None,
    prices_unavailable: bool = False,
) -> dict:
    out = classifier.classify(features, trades)
    change = (
        style_change(evaluation, settings, classifier, PROBABILITY_DIGITS)
        if evaluation is not None
        else not_assessed()
    )
    model = {
        "id": classifier.manifest["model_id"],
        "runtime_sha256": classifier_runtime_sha256(),
        "floor": FLOOR,
    }
    if out["status"] != "classified":
        return {"status": "insufficient_history", "reason": "fewer than 10 closed trades",
                "label": None, "top_type": None, "top_probability": None, "unclear": None,
                "unclear_reasons": [], "probabilities": None, "model": model,
                "style_change": change}  # fmt: skip
    note = {"note": price_guard.TYPE_NOTE} if prices_unavailable else {}
    return {
        "status": "classified",
        "reason": None,
        "label": out["label"],
        "top_type": out["top_class"],
        "top_probability": round(out["top_probability"], PROBABILITY_DIGITS),
        "unclear": out["unclear"],
        "unclear_reasons": [REASON_NAMES[r] for r in out["reasons"]],
        "probabilities": {c: round(out["probabilities"][c], PROBABILITY_DIGITS) for c in CLASSES},
        "model": model,
        "style_change": change,
        **note,
    }


def classifier_runtime_sha256() -> str:
    from app.trader.classifier import RUNTIME_MANIFEST_SHA256

    return RUNTIME_MANIFEST_SHA256


def layer_b_sha256() -> str:
    from app.trader.final_score import LAYER_B_RUNTIME_SHA256

    return LAYER_B_RUNTIME_SHA256


def withheld_scores(rule_section: dict, layer_b: LayerB, guard) -> dict:
    """Step E8a2: the outcome and final scores withheld for missing prices."""
    coverage = _round(guard.coverage, PROBABILITY_DIGITS)
    outcome = {
        "label": OUTCOME_LABEL,
        "status": "withheld",
        "reason": price_guard.REASON,
        "value": None,
        "p_good": None,
        "target": GOOD_DEFINITION,
        "model": {"id": layer_b.manifest["model_id"], "runtime_sha256": layer_b_sha256()},
        "price_coverage": coverage,
    }
    final_out = {
        "label": FINAL_LABEL,
        "status": "withheld",
        "reason": price_guard.REASON,
        "value": None,
        "weights": {"rule_score": WEIGHT_A, "outcome_score": WEIGHT_B},
        "band": None,
        "grade": None,
        "grade_scale": [
            {"grade": g, "from": None if lower == float("-inf") else lower} for g, lower in GRADES
        ],  # fmt: skip
        "price_coverage": coverage,
    }
    return {"rule_score": rule_section, "outcome_score": outcome, "final_score": final_out,
            "confidence": None}  # fmt: skip


def scores_section(rule_section: dict, score_a, layer_b: LayerB, features: dict, band) -> dict:
    trades = rule_section["trades"]
    p_good = layer_b.p_good(features) if trades >= 10 else None
    score_b = None if p_good is None else 100.0 * p_good
    final = combine(score_a.total, score_b)
    outcome = {
        "label": OUTCOME_LABEL,
        "status": "scored" if score_b is not None else "not_scored",
        "reason": None if score_b is not None else "fewer than 10 closed trades",
        "value": _round(score_b, SCORE_DIGITS),
        "p_good": _round(p_good, PROBABILITY_DIGITS),
        "target": GOOD_DEFINITION,
        "model": {"id": layer_b.manifest["model_id"], "runtime_sha256": layer_b_sha256()},
    }
    reason = None
    if final is None:
        reason = "fewer than 10 closed trades" if trades < 10 else "Layer A has no total"
    band_out = None
    if final is not None and band is not None:
        band_out = {
            "low": _round(band.low, SCORE_DIGITS),
            "high": _round(band.high, SCORE_DIGITS),
            "percentiles": [5, 95],
            "resamples": band.resamples,
            "used": band.used,
            "seed": band.seed,
            "method": None if band.method is None else METHODS[band.method],
            "reason": band.reason,
        }
    final_out = {
        "label": FINAL_LABEL,
        "status": "scored" if final is not None else "not_scored",
        "reason": reason,
        "value": _round(final, SCORE_DIGITS),
        "weights": {"rule_score": WEIGHT_A, "outcome_score": WEIGHT_B},
        "band": band_out,
        "grade": grade(final),
        "grade_scale": [
            {"grade": g, "from": None if lower == float("-inf") else lower} for g, lower in GRADES
        ],  # fmt: skip
    }
    return {
        "rule_score": rule_section,
        "outcome_score": outcome,
        "final_score": final_out,
        "confidence": score_a.confidence if final is not None else None,
    }


def detectors_v3(section: dict) -> dict:
    out = {}
    for name, item in section.items():
        status, caveat = VALIDATION_STATUS[name]
        out[name] = {**item, "validation_status": status, "caveat": caveat}
    return out


def analyse_v3(
    file_bytes: bytes,
    sources: Sources,
    config: RulesConfig,
    engine_config: EngineConfig | None = None,
    generated_at: datetime | None = None,
    resamples: int = RESAMPLES,
    lang: str = "en",
    narrative: str = "auto",
) -> dict:
    """Parse an official MT5 report and return the schema-v3 report. Raises ReportParseError.
    Stateless; the same input gives the same output apart from ``generated_at``."""
    started = time.monotonic()
    parsed = parse_report(file_bytes, config.upload)
    fmt = "xlsx" if file_bytes[:2] == b"PK" else "html"
    return analyse_v3_report(parsed, sources, config, engine_config, generated_at, fmt, started,
                             resamples, lang, narrative)  # fmt: skip


def analyse_v3_report(
    parsed,
    sources: Sources,
    config: RulesConfig,
    engine_config: EngineConfig | None = None,
    generated_at: datetime | None = None,
    source_format: str | None = None,
    started: float | None = None,
    resamples: int = RESAMPLES,
    lang: str = "en",
    narrative: str = "auto",
) -> dict:
    started = time.monotonic() if started is None else started
    captured: dict = {}
    report = analyse_v2_report(parsed, sources, config, engine_config, generated_at,
                               source_format, started, capture=captured)  # fmt: skip
    classifier, layer_b = models()
    evaluation, score_a, cfg = captured["evaluation"], captured["score"], captured["config"]
    band = band_for(evaluation, score_a, cfg, price_guard.check(evaluation), resamples)
    if time.monotonic() - started > config.upload["time_budget_seconds"]:
        raise ReportParseError("The analysis took too long.")
    header = report["header"]
    header["report_schema_version"] = SCHEMA_VERSION
    header["label_definition"] = {"value": GOOD_DEFINITION, "reason": None}
    header["model"] = {
        "value": {
            "trader_type": {"id": classifier.manifest["model_id"],
                            "runtime_sha256": classifier_runtime_sha256()},
            "outcome": {"id": layer_b.manifest["model_id"], "runtime_sha256": layer_b_sha256()},
        },
        "reason": None,
    }  # fmt: skip
    rule_section = report.pop("rule_score")
    report["detectors"] = detectors_v3(report["detectors"])
    engine = report.pop("engine")
    report.update(v3_sections(evaluation, score_a, cfg, rule_section, band))
    budget_left = config.upload["time_budget_seconds"] - (time.monotonic() - started)
    report["narrative"] = narrative_section(plain(report), lang, narrative, budget_left=budget_left)
    report["engine"] = {**engine, "version": ENGINE_VERSION,
                        "not_yet_available": list(NOT_YET_AVAILABLE)}  # fmt: skip
    return plain(report)


COMPUTE = object()  # v3_sections: compute the band here


def band_for(evaluation, score_a, cfg, guard, resamples: int = RESAMPLES):
    """The final score's band, or None (fewer trades than the minimum, no Layer A total, or the
    outcome withheld for missing prices)."""
    trades = len(evaluation.history.trades)
    if guard.withheld or score_a.total is None or trades < cfg.minimum["no_score_below"]:
        return None
    return score_band(evaluation, cfg, models()[1], resamples, BOOTSTRAP_SEED)


def v3_sections(evaluation, score_a, cfg, rule_section: dict, band=COMPUTE,
                resamples: int = RESAMPLES) -> dict:  # fmt: skip
    """trader_type, scores, weak_points and what_if of one evaluated history."""
    classifier, layer_b = models()
    trades = len(evaluation.history.trades)
    features = feature_values(evaluation.features)
    guard = price_guard.check(evaluation)
    if band is COMPUTE:
        band = band_for(evaluation, score_a, cfg, guard, resamples)
    out = {"trader_type": trader_type_section(classifier, features, trades, evaluation,
                                              cfg.features, guard.withheld)}  # fmt: skip
    if guard.withheld:
        out["scores"] = withheld_scores(rule_section, layer_b, guard)
        found = weak_points(evaluation, score_a, cfg, VALIDATION_STATUS, None)
        out["scores"]["outcome_score"]["contributions"] = None
    else:
        out["scores"] = scores_section(rule_section, score_a, layer_b, features, band)
        found = weak_points(evaluation, score_a, cfg, VALIDATION_STATUS, layer_b)
        outcome = out["scores"]["outcome_score"]
        outcome["contributions"] = found["contributions"] if outcome["status"] == "scored" else None
    out["weak_points"] = found["weak_points"]
    out["what_if"] = found["what_if"]
    return out
