"""Golden snapshots: every anonymised fixture, analysed with the private candles, must give
exactly the stored report JSON (tests/snapshots/). Skipped without TRADER_ANALYSIS_PRIVATE_DIR.

A change that is meant to change results regenerates the snapshots on purpose:

    .\\.venv\\Scripts\\python -m tools.trader_synth.snapshots

and the snapshot diff is then reviewed like any other code change.
"""

import json

import pytest

from tools.trader_synth import snapshots

pytestmark = pytest.mark.candles


@pytest.fixture(scope="module")
def found():
    sources = snapshots.sources()
    if sources is None:
        pytest.skip("the candle export is not on this machine")
    return sources


def test_every_fixture_has_a_snapshot_and_no_snapshot_is_orphaned():
    names = snapshots.fixture_names()
    stored = sorted(p.name for p in snapshots.SNAPSHOTS.glob("*.json"))
    assert stored == sorted(f"{n}.json" for n in names)


@pytest.mark.parametrize("name", snapshots.fixture_names())
def test_the_report_matches_its_snapshot(found, name):
    expected_text = snapshots.snapshot_path(name).read_text(encoding="utf-8")
    actual = snapshots.normalised(name, found)
    if snapshots.text_of(actual) != expected_text:
        changes = snapshots.differences(json.loads(expected_text), actual)
        pytest.fail(
            f"{name} no longer matches its snapshot ({len(changes)}+ differences):\n  "
            + "\n  ".join(changes)
            + "\nIf the change is intended: python -m tools.trader_synth.snapshots",
            pytrace=False,
        )


def test_the_diff_names_the_rule_and_the_trade():
    old = {"rules": {"results": [{"id": "M03#1", "severity": "HIGH"}]},
           "trades": [{"position": 7, "stop": {"value": 1.0}}]}  # fmt: skip
    new = {"rules": {"results": [{"id": "M03#1", "severity": "MEDIUM"}]},
           "trades": [{"position": 7, "stop": {"value": 2.0}}]}  # fmt: skip
    assert snapshots.differences(old, new) == [
        "/rules/results[id=M03#1]/severity: HIGH -> MEDIUM",
        "/trades[position=7]/stop/value: 1.0 -> 2.0",
    ]
