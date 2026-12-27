"""The demo exports: one active day, so no label that needs more may be decided."""

import pytest

from app.trader.ledger import build_ledger
from app.trader.profile import build_profile
from app.trader.report import parse_report
from app.trader.rules import evaluate_rules
from tests.trader.conftest import fixture_bytes
from tests.trader.synthetic import CONFIG

NAMES = [f"scenario_fxpro_demo{part}.{kind}" for part in ("", "_open") for kind in ("html", "xlsx")]


@pytest.mark.parametrize("name", NAMES)
def test_the_demo_runs_and_decides_nothing_it_cannot(name):
    parsed = parse_report(fixture_bytes(name))
    ledger = build_ledger(parsed, CONFIG)
    found = build_profile(parsed, ledger, evaluate_rules(parsed, ledger, CONFIG), CONFIG)
    for window in (found.overall, *found.months):
        for label in (window.style, *window.labels.values()):
            for measure in label.metrics:
                assert measure.evidence != "sufficient" or measure.n >= measure.minimum
            if label.status in ("shown", "not_shown"):
                assert label.evidence == "sufficient"
        assert window.labels["overtrading"].status == "insufficient_evidence"
        assert window.labels["disciplined"].status != "shown"
