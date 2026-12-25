"""The ledger on the four real exports."""

from dataclasses import asdict, replace

import pytest

from app.trader.ledger import Level, build_ledger, load_config
from app.trader.report import parse_report
from tests.trader.conftest import fixture_bytes
from tests.trader.test_report_fixtures import FACTS

FILES = [
    "scenario_fxpro_demo.html",
    "scenario_fxpro_demo.xlsx",
    "scenario_fxpro_demo_open.html",
    "scenario_fxpro_demo_open.xlsx",
]
CONFIG = load_config()
TICKETS = {f["code"].split()[0]: int(f["position"]) for f in FACTS}
GOLD_ALONE = [f for f in FACTS if f["symbol"] == "GOLD" and not f["open_positions_at_entry"]]


@pytest.fixture(scope="module", params=FILES)
def parsed(request):
    return parse_report(fixture_bytes(request.param))


@pytest.fixture(scope="module")
def ledger(parsed):
    return build_ledger(parsed, CONFIG)


@pytest.fixture(scope="module")
def risks(ledger):
    return {r.ticket: r for r in ledger.risks}


def test_no_issues(ledger):
    assert ledger.issues == []
    assert ledger.config_version == "rules_v1"


def test_the_deposit(ledger):
    (flow,) = ledger.cash_flows
    assert flow.category == "external_deposit"
    assert (flow.amount.value, flow.amount.level) == (10000.0, Level.C)
    assert flow.counts_as_redeposit and not flow.cancelled


def test_contract_sizes(ledger):
    sizes = {symbol: (c.size.value, c.size.level) for symbol, c in ledger.contract_sizes.items()}
    assert sizes == {"GOLD": (100, Level.D), "EURUSD": (100000, Level.D)}


def test_balance_chain(parsed, ledger):
    chain = ledger.balance
    assert chain.ok and chain.anchor.value == 0
    assert len(chain.rows) == len(parsed.deals)
    assert all(r.balance.value == pytest.approx(r.reported, abs=0.01) for r in chain.rows)
    assert all(r.balance.level == Level.C for r in chain.rows)
    assert chain.final.value == pytest.approx(parsed.summary.balance, abs=0.01)


@pytest.mark.parametrize("fact", GOLD_ALONE, ids=[f["code"] for f in GOLD_ALONE])
def test_risk_facts(risks, fact):
    risk = risks[int(fact["position"])]
    assert risk.status == "ok"

    def rounded(value):
        return None if value.value is None else round(value.value, 2)

    def expected(key):
        return float(fact[key]) if fact[key] else None

    if fact["code"].startswith("S1"):
        return  # the facts give no confirmed risk for a stop added later; tested below
    assert rounded(risk.risk_pct) == expected("risk_pct")
    assert rounded(risk.planned_rr) == expected("planned_rr")


def test_stop_added_after_entry_is_inferred_risk(risks):
    risk = risks[TICKETS["S1"]]
    assert (risk.risk_stop.value, risk.risk_stop.level) == (3705.26, Level.I)
    assert risk.risk_amount_usd.value == pytest.approx(48.6)
    assert risk.risk_pct.value == pytest.approx(0.49, abs=0.005)
    assert risk.risk_pct.level == Level.I
    assert risk.planned_rr.value is None


@pytest.mark.parametrize("code", ["A2", "T2", "T3"])
def test_equity_waits_for_floating_pnl_while_gold_is_open(risks, code):
    risk = risks[TICKETS[code]]
    assert risk.status == "awaiting_floating_pnl" and risk.open_at_entry
    assert (risk.equity.value, risk.equity.level) == (None, Level.U)
    assert risk.risk_pct.value is None


def test_equity_is_estimated_while_only_non_gold_is_open(risks):
    risk = risks[TICKETS["G1"]]
    assert risk.status == "estimated_non_gold_open"
    assert risk.open_at_entry == (TICKETS["X1"],)
    assert (risk.equity.level, risk.risk_pct.level) == (Level.E, Level.E)
    assert round(risk.risk_pct.value, 2) == 0.03


def test_non_gold_has_no_risk_values(risks):
    risk = risks[TICKETS["X1"]]
    assert risk.status == "not_gold"
    values = (risk.entry_price, risk.risk_stop, risk.risk_amount_usd, risk.equity)
    assert all(v.value is None for v in (*values, risk.risk_pct, risk.planned_rr))


def test_a_confirmed_position(risks):
    risk = risks[TICKETS["D1"]]
    assert (risk.entry_price.level, risk.risk_stop.level, risk.equity.level) == (Level.C,) * 3
    assert (risk.risk_amount_usd.level, risk.risk_pct.level) == (Level.D,) * 2


def test_open_position(parsed, risks):
    if not parsed.open_positions:
        assert 424402022 not in risks
        return
    risk = risks[424402022]
    assert risk.is_open and risk.status == "ok"
    assert risk.risk_stop.value == 3690.0
    assert risk.risk_amount_usd.value == pytest.approx(4.4)
    assert risk.equity.value == pytest.approx(9704.30)
    assert risk.risk_pct.value == pytest.approx(4.4 / 9704.30 * 100)
    assert risk.planned_rr.value == pytest.approx(10.6 / 4.4)


def test_non_usd_account(parsed):
    other = replace(parsed, header=replace(parsed.header, currency="EUR"))
    ledger = build_ledger(other, CONFIG)
    gold = [r for r in ledger.risks if r.symbol == "GOLD"]
    assert gold and all(r.status == "not_assessable_non_usd" for r in gold)
    for risk in gold:
        assert (risk.risk_amount_usd.value, risk.equity.value, risk.risk_pct.value) == (None,) * 3
    assert any(r.planned_rr.value for r in gold)  # a price ratio needs no currency
    assert ledger.balance.ok and ledger.cash_flows
    assert [i.code for i in ledger.issues] == ["not_assessable_non_usd"]


def test_identity_is_never_kept(ledger):
    dump = str(asdict(ledger))
    assert "Test Trader" not in dump and "100000001" not in dump
