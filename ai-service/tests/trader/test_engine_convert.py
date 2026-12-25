"""The milestone-1 parser output converted into the engine's History (design rule 1)."""

from dataclasses import fields

import pytest

from app.trader.engine.convert import from_report
from app.trader.engine.history import Trade
from app.trader.ledger import build_ledger, load_config
from app.trader.report import parse_report
from app.trader.rules.context import build_context
from tests.trader.conftest import fixture_bytes

CONFIG = load_config()


def convert(name: str):
    parsed = parse_report(fixture_bytes(name))
    ledger = build_ledger(parsed, CONFIG, None)
    context = build_context(parsed, ledger, CONFIG)
    return parsed, ledger, context, from_report(parsed, ledger, context)


@pytest.mark.parametrize("name", ["scenario_fxpro_demo.html", "scenario_fxpro_demo.xlsx"])
def test_closed_gold_positions_become_trades(name):
    parsed, ledger, context, h = convert(name)
    closed = [t for t in context.trades if t.close_time is not None and t.net is not None]
    assert [t.trade_id for t in h.trades] == sorted(
        (str(t.ticket) for t in closed),
        key=lambda k: next((t.entry_time, k) for t in closed if str(t.ticket) == k),
    )
    assert h.currency == "USD" and h.contract_size == 100
    assert h.starting_balance == ledger.balance.anchor.value
    # no candles: the clock offset is unknown, so no trade has real (UTC) times
    assert all(t.open_utc is None and t.close_utc is None for t in h.trades)


def test_the_rebuilt_balance_ends_at_the_reports_balance():
    parsed, _, _, h = convert("scenario_fxpro_demo.html")
    end = h.starting_balance + sum(f.amount for f in h.cash_flows)
    end += sum(t.net_pnl for t in h.trades)
    assert end == pytest.approx(parsed.summary.balance, abs=0.01)


def test_close_by_legs_close_at_the_midpoint_and_add_up_to_the_pair():
    # MT5 shows the buy 3657.69 -> 3658.09 and the sell 3658.09 -> 3657.69 (each "closed" at
    # the other's open: the 0.40 move counted twice); the pair made 0.40 - 0.08 commission.
    # At the midpoint 3657.89 each 0.01-lot leg makes 0.20 - 0.04 = 0.16.
    parsed, _, _, h = convert("scenario_closeby_fxpro_demo.html")
    pair = [p for p in parsed.positions if p.pnl_allocation == "arbitrary_close_by"]
    legs = [t for t in h.trades if t.trade_id in {str(p.ticket) for p in pair}]
    assert len(legs) == 2
    assert all(t.exit_price == pytest.approx(3657.89) for t in legs)
    assert [t.net_pnl for t in legs] == [0.16, 0.16]
    assert sum(t.net_pnl for t in legs) == pytest.approx(pair[0].pair_net_pnl)
    assert not h.issues


def test_the_input_model_has_no_report_only_field():
    # decision 83: every field is one the synthetic generator can fill too
    names = {f.name for f in fields(Trade)}
    assert names == {
        "trade_id", "side", "volume", "open_time", "close_time", "entry_price", "exit_price",
        "initial_known", "sl_initial", "tp_initial", "sl_final", "tp_final", "commission",
        "swap", "net_pnl", "open_utc", "close_utc", "stop_changes", "source",
    }  # fmt: skip
