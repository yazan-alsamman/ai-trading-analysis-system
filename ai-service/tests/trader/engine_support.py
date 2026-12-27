"""Hand-made histories for the engine's tests. Every expected value in the tests is worked out
by hand from these few numbers."""

from datetime import datetime, timedelta

from app.trader.engine import Trade, normalise
from app.trader.engine.config import default_engine_config
from app.trader.engine.derive import derive
from app.trader.engine.features import Inputs

T0 = datetime(2026, 3, 2, 10, 0)  # a Monday, history clock
CONTRACT = 100.0  # oz per lot
SAME = object()


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def trade(
    i: int,
    *,
    side: str = "buy",
    volume: float = 0.1,
    start: float | None = None,  # minutes after T0; default 60 x i
    hold: float = 30,
    entry: float = 2000.0,
    exit: float | None = None,
    net: float | None = None,
    sl: float | None = 1990.0,
    tp: float | None = 2020.0,
    known: bool = True,
    sl_final=SAME,
    tp_final=SAME,
    commission: float = 0.0,
    swap: float = 0.0,
    utc_offset_hours: float | None = None,  # history clock = UTC + offset; None: unknown
    source: str | None = None,
) -> Trade:
    start = 60 * i if start is None else start
    exit = entry if exit is None else exit
    direction = 1 if side == "buy" else -1
    if net is None:
        net = round(direction * (exit - entry) * volume * CONTRACT + commission + swap, 2)
    opened, closed = at(start), at(start + hold)
    shift = None if utc_offset_hours is None else timedelta(hours=utc_offset_hours)
    return Trade(
        trade_id=f"{i:03d}",
        side=side,
        volume=volume,
        open_time=opened,
        close_time=closed,
        entry_price=entry,
        exit_price=exit,
        initial_known=known,
        sl_initial=sl if known else None,
        tp_initial=tp if known else None,
        sl_final=sl if sl_final is SAME else sl_final,
        tp_final=tp if tp_final is SAME else tp_final,
        commission=commission,
        swap=swap,
        net_pnl=net,
        open_utc=None if shift is None else opened - shift,
        close_utc=None if shift is None else closed - shift,
        source=source,
    )


def history(
    trades, *, balance: float | None = 10_000.0, flows=(), currency="USD", contract=CONTRACT
):
    return normalise(
        trades,
        currency=currency,
        contract_size=contract,
        starting_balance=balance,
        cash_flows=flows,
    )


# The hand-worked examples use 5 qualifying observations, so every expected value stays small
# enough to check by hand. The shipped minimum (10 since score_v2, B5) is tested on its own in
# test_score_v2.py.
HAND_MINIMUM = 5


def settings(**overrides) -> dict:
    return {**default_engine_config().features, "min_qualifying": HAND_MINIMUM, **overrides}


def shipped_settings(**overrides) -> dict:
    return {**default_engine_config().features, **overrides}


def inputs(trades, *, facts=None, calendar=None, price_reason=None, atr=None, s=None, **kw):
    h = history(trades, **kw)
    s = s or settings()
    reason = price_reason if facts else (price_reason or "no prices for the period")
    return Inputs(derive(h, atr, s), s, facts or {}, reason, calendar)
