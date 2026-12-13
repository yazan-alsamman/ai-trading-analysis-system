"""Coach simulator engine (docs/coach-simulator.md): fills, levels, SL/TP (the stop wins a
tie), gaps, margin, stop out, excursions, finish, aggregation. Pure: no database."""

from datetime import UTC, datetime, timedelta

import pytest

from app.sim import engine
from app.sim.engine import Bar, SimError
from app.sim.scenarios import BY_KEY, SCENARIOS

T0 = datetime(2022, 9, 13, 12, 0, tzinfo=UTC)
SC = BY_KEY["gold-rates-2022-09"]


def bar(i: int, o: float, h: float, lo: float, c: float) -> Bar:
    return Bar(ts=T0 + timedelta(minutes=i), open=o, high=h, low=lo, close=c)


def fresh(price: float = 1700.0) -> engine.SimState:
    state = engine.new_state(SC)
    engine.warm_up(state, bar(-1, price, price, price, price))
    return state


def test_scenarios_are_well_formed():
    keys = [s.key for s in SCENARIOS]
    assert len(keys) == len(set(keys))
    for s in SCENARIOS:
        assert s.start < s.end and s.history_start < s.start
        assert s.start.tzinfo is not None and s.difficulty in {
            "beginner",
            "intermediate",
            "advanced",
        }


def test_market_order_fills_at_last_close_and_pnl():
    state = fresh(1700)
    order = engine.place_order(state, side="buy", type_="market", lots=0.1, stop_loss=1690)
    assert order.status == "filled"
    (p,) = state.positions
    assert p.entry_price == 1700 and p.entry_time == T0
    # risk: 10 USD x 0.1 lot x 100 oz + cost 3 USD
    assert p.risk_usd == pytest.approx(103.0)
    assert p.margin == pytest.approx(1700 * 0.1 * 100 / 100)
    engine.step(state, bar(0, 1700, 1706, 1699, 1705))
    assert state.open_pnl() == pytest.approx(50.0)
    trade = engine.close_position(state, p.id)
    assert trade.pnl == pytest.approx(50.0 - 3.0)
    assert state.balance == pytest.approx(10_000 + 47.0)
    assert trade.mfe == pytest.approx(6.0) and trade.mae == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"lots": 0.005}, "invalid_lots"),
        ({"lots": 0.015}, "invalid_lots"),
        ({"lots": 0.1, "stop_loss": 1710}, "invalid_stop_loss"),
        ({"lots": 0.1, "take_profit": 1690}, "invalid_take_profit"),
    ],
)
def test_market_validation(kwargs, code):
    state = fresh(1700)
    with pytest.raises(SimError) as exc:
        engine.place_order(state, side="buy", type_="market", **kwargs)
    assert exc.value.code == code
    assert state.positions == []


def test_pending_side_rules():
    state = fresh(1700)
    with pytest.raises(SimError):
        engine.place_order(state, side="buy", type_="limit", lots=0.1, price=1710)
    with pytest.raises(SimError):
        engine.place_order(state, side="buy", type_="stop", lots=0.1, price=1690)
    engine.place_order(state, side="buy", type_="limit", lots=0.1, price=1690)
    engine.place_order(state, side="sell", type_="stop", lots=0.1, price=1690)
    assert len([o for o in state.orders if o.status == "pending"]) == 2


def test_limit_fills_on_reach_and_gap_fills_at_open():
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="limit", lots=0.1, price=1695, stop_loss=1680)
    engine.step(state, bar(0, 1700, 1701, 1696, 1697))
    assert not state.positions
    engine.step(state, bar(1, 1697, 1698, 1694, 1696))
    (p,) = state.positions
    assert p.entry_price == 1695 and p.stop_loss == 1680
    # a buy stop above the price; the next bar opens beyond it (gap): filled at the open
    engine.place_order(state, side="buy", type_="stop", lots=0.1, price=1700)
    engine.step(state, bar(2, 1703, 1704, 1702, 1703))
    assert state.positions[-1].entry_price == 1703


def test_gap_fill_keeps_a_stop_that_still_holds():
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="stop", lots=0.1, price=1705, stop_loss=1702)
    engine.step(state, bar(0, 1701, 1702, 1700, 1701))
    # the next bar opens at 1710, beyond the order price: a gap fill at the open
    engine.step(state, bar(1, 1710, 1712, 1709, 1711))
    (p,) = state.positions
    assert p.entry_price == 1710 and p.stop_loss == 1702  # still below: kept


def test_gap_past_the_take_profit_drops_it():
    state = fresh(1700)
    engine.place_order(state, side="sell", type_="stop", lots=0.1, price=1695, take_profit=1690)
    engine.step(state, bar(0, 1688, 1689, 1687, 1688))  # gap: filled at the open, 1688
    (p,) = state.positions
    assert p.entry_price == 1688 and p.take_profit is None  # 1690 is above the fill now


def test_stop_wins_a_tie_and_take_profit_and_gap_through_stop():
    state = fresh(1700)
    engine.place_order(
        state, side="buy", type_="market", lots=0.1, stop_loss=1695, take_profit=1705
    )
    engine.step(state, bar(0, 1700, 1706, 1694, 1700))
    (t,) = state.trades
    assert t.reason == "stop_loss" and t.exit_price == 1695
    engine.place_order(state, side="sell", type_="market", lots=0.1, take_profit=1690)
    engine.step(state, bar(1, 1700, 1701, 1689, 1690))
    assert state.trades[-1].reason == "take_profit" and state.trades[-1].exit_price == 1690
    engine.place_order(state, side="buy", type_="market", lots=0.1, stop_loss=1685)
    engine.step(state, bar(2, 1680, 1681, 1679, 1680))  # gap below the stop: the open
    assert state.trades[-1].exit_price == 1680


def test_insufficient_margin_is_rejected_and_logged():
    state = fresh(1700)
    with pytest.raises(SimError) as exc:
        engine.place_order(state, side="buy", type_="market", lots=10)  # 17,000 margin
    assert exc.value.code == "insufficient_margin"
    assert state.events[-1].kind == "order_rejected"
    assert not state.positions


def test_stop_out_closes_everything():
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="market", lots=5)  # margin 8,500
    # equity 10,000 - 5 x 100 x 40 = -10,000 at the low: far below half the margin
    engine.step(state, bar(0, 1700, 1700, 1660, 1665))
    assert state.stop_outs == 1 and not state.positions
    assert state.trades[0].reason == "stop_out"
    assert state.max_drawdown_pct > 50


def test_levels_change_is_logged_and_checked():
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="market", lots=0.1, stop_loss=1690)
    pid = state.positions[0].id
    engine.update_levels(state, pid, stop_loss=1680, take_profit=None)
    e = state.events[-1]
    assert e.kind == "levels_changed" and e.data["old"]["stop_loss"] == 1690
    with pytest.raises(SimError):
        engine.update_levels(state, pid, stop_loss=1710, take_profit=None)


def test_finish_closes_and_cancels():
    state = fresh(1700)
    engine.place_order(state, side="sell", type_="market", lots=0.1)
    engine.place_order(state, side="buy", type_="limit", lots=0.1, price=1600)
    engine.step(state, bar(0, 1700, 1700, 1690, 1690))
    engine.finish(state)
    assert not state.positions
    assert state.trades[-1].reason == "scenario_end" and state.trades[-1].pnl == pytest.approx(97)
    assert all(o.status != "pending" for o in state.orders)


def test_state_round_trips_as_json():
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="market", lots=0.1, stop_loss=1690, note="x")
    engine.step(state, bar(0, 1700, 1702, 1699, 1701))
    again = engine.SimState.model_validate(state.model_dump(mode="json"))
    assert again == state


def test_aggregate_and_atr():
    bars = [bar(i, 100 + i, 101 + i, 99 + i, 100.5 + i) for i in range(10)]
    agg = engine.aggregate(bars, timedelta(minutes=5))
    assert len(agg) == 2
    assert agg[0].open == 100 and agg[0].close == 104.5 and agg[0].high == 105
    assert engine.atr(agg) == pytest.approx(6.0)  # 110 - 104


def flat_spread(ts: datetime, spread: float) -> Bar:
    return Bar(ts=ts, open=1700, high=1700, low=1700, close=1700, spread=spread)


def test_cost_uses_the_spread_and_a_news_margin():
    s = engine.new_state(SC)
    t0 = datetime(2022, 9, 13, 12, 0, tzinfo=UTC)
    s.news_times = [t0 + timedelta(minutes=30)]
    engine.warm_up(s, Bar(ts=t0, open=1700, high=1700, low=1700, close=1700, spread=0.2))
    floor = SC.cost_per_lot  # 0.20 * 100 = 20 < the floor
    engine.place_order(s, side="buy", type_="market", lots=1)
    assert s.positions[0].cost == floor
    engine.step(s, flat_spread(t0 + timedelta(minutes=1), 0.8))
    engine.place_order(s, side="buy", type_="market", lots=1)
    assert s.positions[1].cost == 80  # 0.80 spread on 100 oz
    engine.step(s, flat_spread(t0 + timedelta(minutes=27), 0.8))
    engine.place_order(s, side="buy", type_="market", lots=1)
    assert s.positions[2].cost == 80 * engine.NEWS_COST_FACTOR
    engine.finish(s)
    assert [t.cost for t in s.trades] == [floor, 80, 160]


def test_partial_close_books_part_and_keeps_the_rest():
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="market", lots=0.1, stop_loss=1690)
    (p,) = state.positions
    engine.step(state, bar(0, 1700, 1711, 1699, 1710))
    part = engine.close_position(state, p.id, lots=0.04)
    assert part.partial and part.position_id == p.id and part.id != p.id
    # 10 USD x 0.04 lot x 100 oz, 40% of the 3 USD cost
    assert part.pnl == pytest.approx(40.0 - 1.2)
    (rest,) = state.positions
    assert rest.lots == pytest.approx(0.06) and rest.cost == pytest.approx(1.8)
    assert rest.risk_usd == pytest.approx(103.0 * 0.6)
    assert rest.margin == pytest.approx(1700 * 0.1 * 100 / 100 * 0.6)
    closed = [e for e in state.events if e.kind == "position_closed"]
    assert closed[-1].data["partial"] and closed[-1].data["remaining_lots"] == pytest.approx(0.06)
    final = engine.close_position(state, p.id)
    assert not final.partial and final.lots == pytest.approx(0.06)
    assert state.balance == pytest.approx(10_000 + 100.0 - 3.0)


@pytest.mark.parametrize("lots", [0.1, 0.2])
def test_closing_all_lots_or_more_closes_the_position(lots):
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="market", lots=0.1)
    (p,) = state.positions
    trade = engine.close_position(state, p.id, lots=lots)
    assert not trade.partial and state.positions == []


def test_partial_close_rejects_bad_lots():
    state = fresh(1700)
    engine.place_order(state, side="buy", type_="market", lots=0.1)
    (p,) = state.positions
    with pytest.raises(SimError) as e:
        engine.close_position(state, p.id, lots=0.015)
    assert e.value.code == "invalid_lots"
