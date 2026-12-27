"""One real history, kept OUTSIDE the repo. Skipped unless TRADER_ANALYSIS_PRIVATE_DIR holds it.

Only counts and aggregates are asserted, and the data is wrapped so that a failure cannot print
any of it: compute plain numbers first, then assert on those.
"""

import os
from collections import Counter
from pathlib import Path

import pytest

from app.trader.ledger import build_ledger
from app.trader.profile import build_profile
from app.trader.rules import Severity, evaluate_rules
from tests.trader.synthetic import CONFIG
from tools.trader_synth.portal_export import map_export

pytestmark = pytest.mark.real_trader
# the file's name only (never written in the repository), inside TRADER_ANALYSIS_PRIVATE_DIR
FILE_ENV = "TRADER_REAL_TRADER_FILE"


class Private:
    def __init__(self) -> None:
        folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
        name = os.environ.get(FILE_ENV, "").strip()
        path = Path(folder, Path(name).name) if folder and name else None
        if path is None or not path.is_file():
            pytest.skip("the private export is not on this machine")
        failed = None
        try:
            self.report = map_export(path.read_bytes())
            self.ledger = build_ledger(self.report, CONFIG)
            self.rules = evaluate_rules(self.report, self.ledger, CONFIG)
        except Exception as error:  # a traceback would show the rows
            failed = type(error).__name__
        if failed:
            pytest.fail(f"the private export could not be processed: {failed}", pytrace=False)

    def __repr__(self) -> str:
        return "<private data>"


@pytest.fixture(scope="module")
def data():
    return Private()


def test_positions_and_cash_flows(data):
    positions = data.report.positions
    total, gold = len(positions), sum(p.is_gold for p in positions)
    assert (total, gold, total - gold) == (893, 878, 15)
    categories = dict(Counter(f.category for f in data.ledger.cash_flows))
    assert categories == {
        "wallet_transfer_in": 16,
        "external_withdrawal": 4,
        "wallet_transfer_out": 2,
        "withdrawal_reversal": 1,
    }


def test_the_reversal_takes_the_earlier_withdrawal(data):
    flows = data.ledger.cash_flows
    (reversal,) = [f for f in flows if f.category == "withdrawal_reversal"]
    same = sorted(
        f.time
        for f in flows
        if f.counts_as_withdrawal or f.cancelled
        if f is not reversal and abs(f.amount.value) == abs(reversal.amount.value)
    )
    paired = next(f.time for f in flows if f.deal == reversal.paired_with)
    candidates, is_first = len(same), paired == same[0]
    assert candidates >= 2 and is_first


def test_partial_closes(data):
    volumes = {d.ticket: d.volume for d in data.report.deals}
    parts = [p for p in data.report.positions if len(p.exit_deals) > 1]
    sums = sorted(round(sum(volumes[t] for t in p.exit_deals), 2) for p in parts)
    lots = sorted(p.volume for p in parts)
    assert sums == lots == [0.02, 0.03]


def test_contract_sizes_and_balance(data):
    sizes = {s: c.size.value for s, c in data.ledger.contract_sizes.items()}
    assert sizes["XAUUSD"] == 100
    # FX prices are rounded to 2 decimals in this export: no move, so no size for these
    assert "EURUSD" not in sizes and "AUDUSD" not in sizes
    status, confirmed = data.ledger.balance.status, data.ledger.balance.ok
    assert (status, confirmed) == ("not_applicable", False)


def test_stop_outs_and_m12(data):
    closes = sorted(
        p.close_time for p in data.report.positions if p.is_gold and p.close_reason == "stop_out"
    )
    count = len(closes)
    events = 1 + sum(
        (b - a).total_seconds() > 600 for a, b in zip(closes, closes[1:], strict=False)
    )
    assert (count, events) == (15, 12)
    found = [r for r in data.rules.results if r.rule == "M12"]
    bands = [r.band for r in found]
    assert bands == [Severity.HIGH] * 2 + [Severity.CRITICAL] * 7


def test_stops_unknown_at_entry(data):
    found = [r for r in data.rules.results if r.rule == "M01"]
    hits, severities = len(found), {r.severity for r in found}
    assert (hits, severities) == (87, {Severity.LOW})
    m02 = Counter(s.status for s in data.rules.statuses if s.rule == "M02")
    assert dict(m02) == {"not_assessable_initial_unknown": 878}


def test_profile(data):
    found = build_profile(data.report, data.ledger, data.rules, CONFIG)
    labels = found.labels
    cycle = labels["stop_out_redeposit_cycle"]
    status, cycles = cycle.status, cycle.value
    assert (status, cycles) == ("shown", 9)
    disposition = labels["disposition_pattern"].status
    assert disposition == "not_shown"
    stops = [m.evidence for m in labels["unstructured_trading"].metrics if "stop at" in m.name]
    assert stops == ["not_assessable"]
    disciplined = labels["disciplined"].status
    assert disciplined == "suppressed"
    (no_stop,) = [m for m in labels["excessive_risk"].metrics if "M01" in m.name]
    alone, share = no_stop.met, round(no_stop.value, 2)
    assert (alone, share) == (False, 0.10)
