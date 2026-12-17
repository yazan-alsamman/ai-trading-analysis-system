"""The real candle export (outside the repo). Skipped unless it is there.

Only counts are asserted, so a failure prints none of the private history.
"""

import os
from collections import Counter
from pathlib import Path

import pytest

from app.ledger import build_ledger
from app.market import FxProCsvSource, build_market
from app.report import parse_report
from app.rules import evaluate_rules
from tests.conftest import fixture_bytes
from tests.synthetic import CONFIG
from tests.test_real_trader import data  # noqa: F401  (the private history, if present)

pytestmark = pytest.mark.candles


@pytest.fixture(scope="module")
def source():
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    found = FxProCsvSource.find(Path(folder), CONFIG.market) if folder else None
    if found is None:
        pytest.skip("the candle export is not on this machine")
    return found


def test_the_export_loads(source):
    assert len(source) > 3_000_000


@pytest.mark.parametrize("name", ["scenario_fxpro_demo.html", "scenario_fxpro_demo_open.xlsx"])
def test_the_demo_is_two_hours_ahead(source, name):
    market = build_market(parse_report(fixture_bytes(name)), source, CONFIG.market)
    assert [(p.status, p.offset) for p in market.offsets.periods] == [("resolved", 2)]


@pytest.mark.real_trader
def test_the_real_trader_clock_and_pending_cases(source, data):  # noqa: F811
    market = build_market(data.report, source, CONFIG.market)
    # NOT 0: the portal marks its times UTC (assumption B8), but its fills sit on a broker
    # server clock, +3 until the US clock change and +2 after it
    found = [(p.status, p.offset) for p in market.offsets.periods]
    assert found == [("resolved", 3), ("resolved", 2)]
    ledger = build_ledger(data.report, CONFIG, market)
    rules = evaluate_rules(data.report, ledger, CONFIG)
    awaiting = sum(r.status == "awaiting_floating_pnl" for r in ledger.risks)
    pending = Counter(s.rule for s in rules.statuses if s.status == "pending_prices")
    left = (awaiting, pending["M03"], pending["M13"])
    assert left == (0, 0, 0)
