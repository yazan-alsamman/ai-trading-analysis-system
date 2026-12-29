"""Fixed hand-made histories, every trade marked as priced (coverage 1.0), and their v3 sections
(trader_type, scores, weak_points, what_if) as the E8a engine (trader-eval/0.6.2) wrote them.

The reference file e8a2_reference.json was written before the step E8a2 guard existed, from
app/trader/engine/report_v3.py at commit 9cee855 (unchanged since 55cad22), with
``python -m tests.trader.e8a2_reference <path to that report_v3.py>``. Synthetic only."""

from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path

from app.trader.analysis.serialize import plain
from app.trader.engine import evaluate
from app.trader.engine.config import default_engine_config
from app.trader.engine.prices import PriceFacts
from app.trader.engine.report import rule_score_section
from app.trader.engine.score import rule_score
from app.trader.final_score import BOOTSTRAP_SEED, feature_values, score_band
from app.trader.weak_points import weak_points
from tests.trader.e5d_reference import histories

PATH = Path(__file__).with_name("e8a2_reference.json")
CFG = default_engine_config()
RESAMPLES = 50  # fewer than served, to keep the test fast; the same in reference and check


def priced(history, *, share: float = 1.0):
    """The evaluation with the first ``share`` of the trades marked as priced (fixed made-up
    facts: ATR 5, flat slope, excursions 1 and 1.5, spread 0.3)."""
    ev = evaluate(history, None, None, CFG)
    k = round(share * len(history.trades))
    facts = {t.trade_id: PriceFacts(True, 5.0, 0.0, 1.0, 1.5, 0.0, 0.3) if i < k
             else PriceFacts(covered=False) for i, t in enumerate(history.trades)}  # fmt: skip
    return replace(ev, facts=facts)


def score_of(ev):
    return rule_score(ev.features, ev.detectors, len(ev.history.trades), CFG.score, CFG.minimum)


def sections_e8a(module, ev) -> dict:
    """The v3 part of analyse_v3_report as written in E8a, with ``module`` = that report_v3."""
    classifier, layer_b = module.models()
    n = len(ev.history.trades)
    score = score_of(ev)
    features = feature_values(ev.features)
    band = None
    if score.total is not None and n >= CFG.minimum["no_score_below"]:
        band = score_band(ev, CFG, layer_b, RESAMPLES, BOOTSTRAP_SEED)
    out = {"trader_type": module.trader_type_section(classifier, features, n, ev, CFG.features)}
    out["scores"] = module.scores_section(rule_score_section(score, CFG), score, layer_b,
                                          features, band)  # fmt: skip
    found = weak_points(ev, score, CFG, module.VALIDATION_STATUS, layer_b)
    o = out["scores"]["outcome_score"]
    o["contributions"] = found["contributions"] if o["status"] == "scored" else None
    out["weak_points"], out["what_if"] = found["weak_points"], found["what_if"]
    return plain(out)


def sections_now(ev) -> dict:
    from app.trader.engine.report_v3 import v3_sections

    score = score_of(ev)
    return plain(v3_sections(ev, score, CFG, rule_score_section(score, CFG),
                             resamples=RESAMPLES))  # fmt: skip


def dumps(obj) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=True)


if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("report_v3_e8a", sys.argv[1])
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    ref = {name: sections_e8a(old, priced(h)) for name, h in histories().items()}
    PATH.write_text(dumps(ref) + "\n", encoding="utf-8")
    print(f"wrote {PATH.name}: {len(ref)} histories")
