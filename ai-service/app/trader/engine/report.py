"""Report schema v2: the v1 report unchanged in content, plus "features", "detectors",
"rule_score" (Layer A, labelled as the rule-based part, not the final score) and "engine".
Schema: app/trader/analysis/schema/report_v2.schema.json. v1 stays as it is."""

import time
from datetime import datetime

from app.trader.analysis import Sources
from app.trader.analysis.analyse import analyse_report
from app.trader.analysis.serialize import plain
from app.trader.engine import evaluate
from app.trader.engine.config import EngineConfig, default_engine_config
from app.trader.engine.convert import from_report
from app.trader.engine.detectors import Detection
from app.trader.engine.features import FEATURES, Feature
from app.trader.engine.score import LABEL, RuleScore, rule_score
from app.trader.ledger import RulesConfig
from app.trader.report import parse_report
from app.trader.report.errors import ReportParseError

SCHEMA_VERSION = "2"
ENGINE_VERSION = "trader-eval/0.4"
NOT_YET_AVAILABLE = ("final_score", "trader_type", "weak_points", "narrative")
NOT_YET = {"value": None, "reason": "not yet available"}
DIGITS = 6  # feature values and detector details
SCORE_DIGITS = 2


def _round(value, digits: int = DIGITS):
    if isinstance(value, float):
        return round(value, digits)
    if isinstance(value, dict):
        return {k: _round(v, digits) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_round(v, digits) for v in value]
    return value


def features_section(features: dict[str, Feature], history, facts_count: int) -> dict:
    specs = {spec.name: spec for spec in FEATURES}
    items = {
        name: {
            "axis": specs[name].axis,
            "unit": specs[name].unit,
            "value": _round(f.value),
            "reason": f.reason,
            "n": f.n,
            "note": f.note,
        }
        for name, f in features.items()
    }
    return {
        "input": {
            "closed_trades": len(history.trades),
            "with_real_times": sum(t.open_utc is not None for t in history.trades),
            "priced_trades": facts_count,
            "issues": list(history.issues),
        },
        "unavailable": sum(f.value is None for f in features.values()),
        "items": items,
    }


def detectors_section(detectors: dict[str, Detection]) -> dict:
    return {
        name: {
            "flag": d.flag,
            "strength": _round(d.strength),
            "episodes": d.episodes,
            "trade_ids": list(d.trade_ids),
            "reason": d.reason,
            "mode": d.mode,
            "details": _round(d.details),
        }
        for name, d in detectors.items()
    }


def rule_score_section(result: RuleScore, config: EngineConfig) -> dict:
    return {
        "label": LABEL,
        "config": {"version": config.version, "sha256": config.sha256},
        "status": result.status,
        "reason": result.reason,
        "confidence": result.confidence,
        "trades": result.trades,
        "total": _round(result.total, SCORE_DIGITS),
        "total_before_caps": _round(result.total_before_caps, SCORE_DIGITS),
        "axes": {
            a.axis: {
                "score": _round(a.score, SCORE_DIGITS),
                "weight": a.weight,
                "effective_weight": _round(a.effective_weight, 4),
                "features": _round(a.features, SCORE_DIGITS),
                "reason": a.reason,
            }
            for a in result.axes
        },
        "caps_applied": result.caps_applied,
        "points_lost": [
            {
                **item,
                "points": _round(item["points"], SCORE_DIGITS),
                "effective_weight": _round(item["effective_weight"], 4),
                "points_lost": _round(item["points_lost"], SCORE_DIGITS),
            }
            for item in result.points_lost
        ],
    }


def analyse_v2(
    file_bytes: bytes,
    sources: Sources,
    config: RulesConfig,
    engine_config: EngineConfig | None = None,
    generated_at: datetime | None = None,
) -> dict:
    """Parse an official MT5 report and return the schema-v2 report. Raises ReportParseError.
    Stateless; the same input gives the same output apart from ``generated_at``."""
    started = time.monotonic()
    parsed = parse_report(file_bytes, config.upload)
    fmt = "xlsx" if file_bytes[:2] == b"PK" else "html"
    return analyse_v2_report(parsed, sources, config, engine_config, generated_at, fmt, started)


def analyse_v2_report(
    parsed,
    sources: Sources,
    config: RulesConfig,
    engine_config: EngineConfig | None = None,
    generated_at: datetime | None = None,
    source_format: str | None = None,
    started: float | None = None,
    capture: dict | None = None,
) -> dict:
    """The same from an already parsed report (tests and offline tools). ``capture``, when given,
    receives the engine's objects (history, evaluation, Layer A, config) for schema v3."""
    started = time.monotonic() if started is None else started
    engine_config = engine_config or default_engine_config()
    shared: dict = {}
    report = analyse_report(
        parsed, sources, config, generated_at, source_format, started, capture=shared
    )
    history = from_report(shared["parsed"], shared["ledger"], shared["context"])
    result = evaluate(history, sources.candles, sources.calendar, engine_config)
    score = rule_score(
        result.features,
        result.detectors,
        len(history.trades),
        engine_config.score,
        engine_config.minimum,
    )
    if time.monotonic() - started > config.upload["time_budget_seconds"]:
        raise ReportParseError("The analysis took too long.")
    if capture is not None:
        capture.update(history=history, evaluation=result, score=score, config=engine_config)
    priced = sum(f.covered for f in result.facts.values())
    header = report["header"]
    header["report_schema_version"] = SCHEMA_VERSION
    header["versions"]["score_config"] = {
        "version": engine_config.version,
        "sha256": engine_config.sha256,
    }
    header["feature_set"] = {"value": engine_config.version, "reason": None}
    header["label_definition"] = dict(NOT_YET)
    header["model"] = dict(NOT_YET)
    report["features"] = features_section(result.features, history, priced)
    report["detectors"] = detectors_section(result.detectors)
    report["rule_score"] = rule_score_section(score, engine_config)
    report["engine"] = {"version": ENGINE_VERSION, "not_yet_available": list(NOT_YET_AVAILABLE)}
    return plain(report)
