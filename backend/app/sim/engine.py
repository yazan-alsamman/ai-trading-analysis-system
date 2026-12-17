"""The replay engine of the coach simulator (docs/coach-simulator.md). Pure: no database.

A session's whole state (account, pending orders, open positions, closed trades, the decision
log and the equity curve) is a :class:`SimState`, stored as JSON in ``sim_sessions.state``.
The service feeds it the 1m bars the user has just revealed, in time order; nothing here ever
sees a bar after the cursor.

Fills follow the paper trading engine (docs/paper-trading.md):

- a market order fills at the last revealed 1m close;
- a pending limit / stop order fills on a later 1m bar at its price, or at the bar's open on a
  gap; a new position is checked for SL/TP on the same bar;
- SL/TP close at the level (or the open on a gap); when one bar reaches both, the stop wins;
- P/L = (exit - entry) x lots x contract size (sell: opposite), minus a fixed round-trip cost
  per lot taken at close; margin = price x lots x contract size / leverage;
- stop out: when equity falls to half the margin used or below, every position is closed.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.sim.scenarios import Scenario

EPS = 1e-9
STOP_OUT_LEVEL = 0.5  # equity / margin used
NEWS_COST_WINDOW = timedelta(minutes=5)
NEWS_COST_FACTOR = 2.0
EQUITY_SAMPLE = timedelta(minutes=15)

Side = Literal["buy", "sell"]
OrderType = Literal["market", "limit", "stop"]


class Bar(BaseModel):
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    spread: float | None = None  # the broker's (minimum) spread in the minute, in USD


class SimError(Exception):
    """A rejected action: ``code`` (machine) and ``message``."""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


class Position(BaseModel):
    id: int
    side: Side
    lots: float
    entry_price: float
    entry_time: datetime
    stop_loss: float | None = None
    take_profit: float | None = None
    initial_stop_loss: float | None = None
    initial_take_profit: float | None = None
    margin: float
    equity_at_open: float
    risk_usd: float | None = None  # loss at the initial stop, cost included; None without one
    cost: float | None = None  # the round trip cost fixed at the fill (spread, news margin)
    mae: float = 0.0  # the worst move against the position, in price units
    mfe: float = 0.0  # the best move for it
    order_id: int


class Order(BaseModel):
    id: int
    side: Side
    type: OrderType
    lots: float
    price: float | None = None  # limit / stop
    stop_loss: float | None = None
    take_profit: float | None = None
    created_at: datetime
    status: Literal["pending", "filled", "cancelled", "rejected"] = "pending"
    filled_at: datetime | None = None
    position_id: int | None = None
    reason: str | None = None


class Trade(BaseModel):
    """A closed position."""

    id: int
    side: Side
    lots: float
    entry_price: float
    entry_time: datetime
    exit_price: float
    exit_time: datetime
    reason: str  # manual | stop_loss | take_profit | stop_out | scenario_end
    stop_loss: float | None = None  # at close
    take_profit: float | None = None
    initial_stop_loss: float | None = None
    initial_take_profit: float | None = None
    equity_at_open: float
    risk_usd: float | None = None
    mae: float
    mfe: float
    gross: float
    cost: float
    pnl: float  # net
    position_id: int | None = None  # set on a partial close: the position that stays open
    partial: bool = False


class Event(BaseModel):
    """One entry of the decision log (what the user did, and what the market did to it)."""

    seq: int
    at: datetime  # scenario time
    kind: str  # order_placed | order_filled | order_rejected | order_cancelled |
    #            levels_changed | position_closed | stop_out
    price: float | None = None
    order_id: int | None = None
    position_id: int | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class SimState(BaseModel):
    initial_balance: float
    balance: float  # cash: the initial balance plus every realized P/L
    leverage: int
    contract_size: float
    cost_per_lot: float
    min_lot: float
    lot_step: float
    max_lot: float
    last_price: float | None = None
    last_time: datetime | None = None  # the open time of the last revealed 1m bar
    next_id: int = 1
    orders: list[Order] = Field(default_factory=list)
    positions: list[Position] = Field(default_factory=list)
    trades: list[Trade] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    equity_curve: list[tuple[datetime, float]] = Field(default_factory=list)
    equity_peak: float = 0.0
    max_drawdown_pct: float = 0.0
    stop_outs: int = 0
    spread: float | None = None  # of the bar being processed (or the last one)
    news_times: list[datetime] = Field(default_factory=list)  # high-impact releases
    news_cost_factor: float = NEWS_COST_FACTOR

    # --- money -----------------------------------------------------------------------------

    def direction(self, side: str) -> int:
        return 1 if side == "buy" else -1

    def gross(self, side: str, entry: float, price: float, lots: float) -> float:
        return (price - entry) * self.direction(side) * lots * self.contract_size

    def trade_cost(self, lots: float, at: datetime) -> float:
        """The round trip cost of ``lots`` opened at ``at``: the larger of the scenario's
        floor and the bar's spread, times NEWS_COST_FACTOR within NEWS_COST_WINDOW of a
        high-impact release (MT5 keeps the minimum spread of each minute: news costs more)."""
        per_lot = max(self.cost_per_lot, (self.spread or 0.0) * self.contract_size)
        if any(abs(at - t) <= NEWS_COST_WINDOW for t in self.news_times):
            per_lot *= self.news_cost_factor
        return lots * per_lot

    def margin_for(self, price: float, lots: float) -> float:
        return price * lots * self.contract_size / max(self.leverage, 1)

    def open_pnl(self, price: float | None = None) -> float:
        p = self.last_price if price is None else price
        if p is None:
            return 0.0
        return sum(self.gross(x.side, x.entry_price, p, x.lots) for x in self.positions)

    def equity(self, price: float | None = None) -> float:
        return self.balance + self.open_pnl(price)

    def margin_used(self) -> float:
        return sum(x.margin for x in self.positions)

    def free_margin(self) -> float:
        return self.equity() - self.margin_used()

    def summary(self) -> dict[str, Any]:
        equity = self.equity()
        used = self.margin_used()
        return {
            "balance": round(self.balance, 2),
            "equity": round(equity, 2),
            "open_pnl": round(self.open_pnl(), 2),
            "margin_used": round(used, 2),
            "free_margin": round(equity - used, 2),
            "margin_level_pct": round(equity / used * 100, 1) if used > EPS else None,
            "return_pct": round((equity / self.initial_balance - 1) * 100, 2),
            "max_drawdown_pct": round(self.max_drawdown_pct, 2),
            "last_price": self.last_price,
            "last_time": self.last_time,
        }

    # --- helpers ---------------------------------------------------------------------------

    def _id(self) -> int:
        value = self.next_id
        self.next_id += 1
        return value

    def _log(self, kind: str, at: datetime, **fields: Any) -> Event:
        event = Event(seq=len(self.events) + 1, at=at, kind=kind, **fields)
        self.events.append(event)
        return event


def new_state(scenario: Scenario) -> SimState:
    return SimState(
        initial_balance=scenario.initial_balance,
        balance=scenario.initial_balance,
        leverage=scenario.leverage,
        contract_size=scenario.contract_size,
        cost_per_lot=scenario.cost_per_lot,
        min_lot=scenario.min_lot,
        lot_step=scenario.lot_step,
        max_lot=scenario.max_lot,
        equity_peak=scenario.initial_balance,
    )


def warm_up(state: SimState, bar: Bar) -> None:
    """The last bar before the start: the price a first market order fills at."""
    state.last_price = bar.close
    state.spread = bar.spread
    state.last_time = bar.ts
    if not state.equity_curve:
        state.equity_curve.append((bar.ts + timedelta(minutes=1), round(state.equity(), 2)))


# --- validation ------------------------------------------------------------------------------


def _check_lots(state: SimState, lots: float) -> float:
    if not math.isfinite(lots) or lots < state.min_lot - EPS or lots > state.max_lot + EPS:
        raise SimError("invalid_lots", f"lots must be between {state.min_lot} and {state.max_lot}")
    steps = lots / state.lot_step
    if abs(steps - round(steps)) > 1e-6:
        raise SimError("invalid_lots", f"lots must be a multiple of {state.lot_step}")
    return round(round(steps) * state.lot_step, 8)


def _check_levels(side: str, ref: float, sl: float | None, tp: float | None) -> None:
    """SL below and TP above the reference price for a buy (the opposite for a sell)."""
    up = side == "buy"
    if sl is not None and (sl <= 0 or (sl >= ref if up else sl <= ref)):
        raise SimError(
            "invalid_stop_loss",
            "the stop loss must be below the price for a buy and above it for a sell",
        )
    if tp is not None and (tp <= 0 or (tp <= ref if up else tp >= ref)):
        raise SimError(
            "invalid_take_profit",
            "the take profit must be above the price for a buy and below it for a sell",
        )


def _need_price(state: SimState) -> tuple[float, datetime]:
    if state.last_price is None or state.last_time is None:
        raise SimError("no_price", "the scenario has no price yet", 409)
    return state.last_price, state.last_time + timedelta(minutes=1)


# --- actions ---------------------------------------------------------------------------------


def place_order(
    state: SimState,
    *,
    side: Side,
    type_: OrderType,
    lots: float,
    price: float | None = None,
    stop_loss: float | None = None,
    take_profit: float | None = None,
    note: str | None = None,
    tags: list[str] | None = None,
) -> Order:
    now_price, now = _need_price(state)
    lots = _check_lots(state, lots)
    extra = {k: v for k, v in (("note", note), ("tags", tags or None)) if v}
    if type_ == "market":
        _check_levels(side, now_price, stop_loss, take_profit)
        order = Order(
            id=state._id(), side=side, type="market", lots=lots,
            stop_loss=stop_loss, take_profit=take_profit, created_at=now,
        )  # fmt: skip
        state.orders.append(order)
        state._log(
            "order_placed", now, price=now_price, order_id=order.id,
            data={"side": side, "type": "market", "lots": lots, "stop_loss": stop_loss,
                  "take_profit": take_profit, **extra},
        )  # fmt: skip
        _fill(state, order, now_price, now)
        if order.status == "rejected":
            raise SimError("insufficient_margin", "not enough free margin for this order")
        return order
    if price is None or not math.isfinite(price) or price <= 0:
        raise SimError("invalid_price", "a limit or stop order needs a price")
    below = price < now_price
    if (type_ == "limit") != (below if side == "buy" else not below) or price == now_price:
        raise SimError(
            "invalid_price",
            "a buy limit / sell stop must be below the price, a buy stop / sell limit above it",
        )
    _check_levels(side, price, stop_loss, take_profit)
    order = Order(
        id=state._id(), side=side, type=type_, lots=lots, price=price,
        stop_loss=stop_loss, take_profit=take_profit, created_at=now,
    )  # fmt: skip
    state.orders.append(order)
    state._log(
        "order_placed", now, price=now_price, order_id=order.id,
        data={"side": side, "type": type_, "lots": lots, "order_price": price,
              "stop_loss": stop_loss, "take_profit": take_profit, **extra},
    )  # fmt: skip
    return order


def cancel_order(state: SimState, order_id: int) -> Order:
    _, now = _need_price(state)
    order = next((o for o in state.orders if o.id == order_id), None)
    if order is None:
        raise SimError("not_found", "no such order", 404)
    if order.status != "pending":
        raise SimError("not_pending", "the order is not pending", 409)
    order.status = "cancelled"
    state._log("order_cancelled", now, price=state.last_price, order_id=order.id)
    return order


def _position(state: SimState, position_id: int) -> Position:
    position = next((p for p in state.positions if p.id == position_id), None)
    if position is None:
        raise SimError("not_found", "no such open position", 404)
    return position


def update_levels(
    state: SimState,
    position_id: int,
    *,
    stop_loss: float | None,
    take_profit: float | None,
) -> Position:
    """Move (or remove with None) the stop loss and take profit, checked against the price."""
    price, now = _need_price(state)
    position = _position(state, position_id)
    _check_levels(position.side, price, stop_loss, take_profit)
    old = {"stop_loss": position.stop_loss, "take_profit": position.take_profit}
    position.stop_loss = stop_loss
    position.take_profit = take_profit
    state._log(
        "levels_changed", now, price=price, position_id=position.id,
        data={"old": old, "new": {"stop_loss": stop_loss, "take_profit": take_profit},
              "side": position.side, "entry_price": position.entry_price},
    )  # fmt: skip
    return position


def close_position(
    state: SimState, position_id: int, reason: str = "manual", lots: float | None = None
) -> Trade:
    """Close the position, or only ``lots`` of it (a partial close: taking some profit or
    cutting some risk while the rest runs on the same levels)."""
    price, now = _need_price(state)
    position = _position(state, position_id)
    if lots is None or lots >= position.lots - EPS:
        return _close(state, position, price, now, reason)
    lots = _check_lots(state, lots)
    rest = round(position.lots - lots, 8)
    if rest < state.min_lot - EPS:
        raise SimError("invalid_lots", f"the rest must be at least {state.min_lot} lots")
    return _close_part(state, position, lots, price, now, reason)


def finish(state: SimState) -> None:
    """The end of the scenario: pending orders are cancelled, positions closed at the price."""
    if state.last_price is None or state.last_time is None:
        return
    now = state.last_time + timedelta(minutes=1)
    for order in state.orders:
        if order.status == "pending":
            order.status = "cancelled"
            order.reason = "scenario_end"
            state._log("order_cancelled", now, order_id=order.id, data={"reason": "scenario_end"})
    for position in list(state.positions):
        _close(state, position, state.last_price, now, "scenario_end")
    _sample(state, now, force=True)


# --- fills -----------------------------------------------------------------------------------


def _fill(state: SimState, order: Order, price: float, at: datetime) -> Position | None:
    margin = state.margin_for(price, order.lots)
    if margin > state.free_margin() + EPS:
        order.status = "rejected"
        order.reason = "insufficient_margin"
        state._log(
            "order_rejected", at, price=price, order_id=order.id,
            data={"reason": "insufficient_margin", "margin": round(margin, 2)},
        )  # fmt: skip
        return None
    # a pending order's levels were checked against its own price; on a gap the fill can be
    # beyond them: such a level is dropped rather than closing the position at once
    sl, tp = order.stop_loss, order.take_profit
    up = order.side == "buy"
    if sl is not None and (sl >= price if up else sl <= price):
        sl = None
    if tp is not None and (tp <= price if up else tp >= price):
        tp = None
    equity = state.equity()
    cost = state.trade_cost(order.lots, at)
    risk = None
    if sl is not None:
        risk = abs(price - sl) * order.lots * state.contract_size + cost
    position = Position(
        id=state._id(), side=order.side, lots=order.lots, entry_price=price, entry_time=at,
        stop_loss=sl, take_profit=tp, initial_stop_loss=sl, initial_take_profit=tp,
        margin=margin, equity_at_open=round(equity, 2),
        risk_usd=round(risk, 2) if risk is not None else None, cost=round(cost, 2),
        order_id=order.id,
    )  # fmt: skip
    state.positions.append(position)
    order.status = "filled"
    order.filled_at = at
    order.position_id = position.id
    state._log(
        "order_filled", at, price=price, order_id=order.id, position_id=position.id,
        data={"side": order.side, "lots": order.lots, "stop_loss": sl, "take_profit": tp,
              "risk_usd": position.risk_usd, "equity": round(equity, 2)},
    )  # fmt: skip
    return position


def _close(state: SimState, position: Position, price: float, at: datetime, reason: str) -> Trade:
    gross = state.gross(position.side, position.entry_price, price, position.lots)
    cost = position.cost if position.cost is not None else position.lots * state.cost_per_lot
    pnl = gross - cost
    state.balance += pnl
    state.positions = [p for p in state.positions if p.id != position.id]
    trade = Trade(
        id=position.id, side=position.side, lots=position.lots,
        entry_price=position.entry_price, entry_time=position.entry_time,
        exit_price=price, exit_time=at, reason=reason,
        stop_loss=position.stop_loss, take_profit=position.take_profit,
        initial_stop_loss=position.initial_stop_loss,
        initial_take_profit=position.initial_take_profit,
        equity_at_open=position.equity_at_open, risk_usd=position.risk_usd,
        mae=round(position.mae, 5), mfe=round(position.mfe, 5),
        gross=round(gross, 2), cost=round(cost, 2), pnl=round(pnl, 2),
    )  # fmt: skip
    state.trades.append(trade)
    state._log(
        "position_closed", at, price=price, position_id=position.id,
        data={"reason": reason, "pnl": trade.pnl, "side": position.side, "lots": position.lots},
    )  # fmt: skip
    return trade


def _close_part(
    state: SimState, position: Position, lots: float, price: float, at: datetime, reason: str
) -> Trade:
    share = lots / position.lots
    gross = state.gross(position.side, position.entry_price, price, lots)
    full_cost = position.cost if position.cost is not None else position.lots * state.cost_per_lot
    cost = full_cost * share
    pnl = gross - cost
    state.balance += pnl
    trade = Trade(
        id=state._id(), side=position.side, lots=lots,
        entry_price=position.entry_price, entry_time=position.entry_time,
        exit_price=price, exit_time=at, reason=reason,
        stop_loss=position.stop_loss, take_profit=position.take_profit,
        initial_stop_loss=position.initial_stop_loss,
        initial_take_profit=position.initial_take_profit,
        equity_at_open=position.equity_at_open,
        risk_usd=round(position.risk_usd * share, 2) if position.risk_usd is not None else None,
        mae=round(position.mae, 5), mfe=round(position.mfe, 5),
        gross=round(gross, 2), cost=round(cost, 2), pnl=round(pnl, 2),
        position_id=position.id, partial=True,
    )  # fmt: skip
    keep = 1 - share
    position.lots = round(position.lots - lots, 8)
    position.margin = round(position.margin * keep, 2)
    position.cost = round(full_cost * keep, 2)
    if position.risk_usd is not None:
        position.risk_usd = round(position.risk_usd * keep, 2)
    state.trades.append(trade)
    state._log(
        "position_closed", at, price=price, position_id=position.id,
        data={"reason": reason, "pnl": trade.pnl, "side": position.side, "lots": lots,
              "partial": True, "remaining_lots": position.lots, "trade_id": trade.id},
    )  # fmt: skip
    return trade


def _order_trigger(order: Order, bar: Bar) -> float | None:
    p = order.price
    assert p is not None
    if order.type == "limit" and order.side == "buy" and bar.low <= p:
        return min(bar.open, p)
    if order.type == "limit" and order.side == "sell" and bar.high >= p:
        return max(bar.open, p)
    if order.type == "stop" and order.side == "buy" and bar.high >= p:
        return max(bar.open, p)
    if order.type == "stop" and order.side == "sell" and bar.low <= p:
        return min(bar.open, p)
    return None


def _exit_trigger(position: Position, bar: Bar) -> tuple[float, str] | None:
    sl, tp = position.stop_loss, position.take_profit
    if position.side == "buy":
        if sl is not None and bar.low <= sl:
            return min(bar.open, sl), "stop_loss"
        if tp is not None and bar.high >= tp:
            return max(bar.open, tp), "take_profit"
    else:
        if sl is not None and bar.high >= sl:
            return max(bar.open, sl), "stop_loss"
        if tp is not None and bar.low <= tp:
            return min(bar.open, tp), "take_profit"
    return None


def _excursions(position: Position, low: float, high: float) -> None:
    if position.side == "buy":
        position.mae = max(position.mae, position.entry_price - low)
        position.mfe = max(position.mfe, high - position.entry_price)
    else:
        position.mae = max(position.mae, high - position.entry_price)
        position.mfe = max(position.mfe, position.entry_price - low)


def _sample(state: SimState, at: datetime, force: bool = False) -> None:
    last = state.equity_curve[-1][0] if state.equity_curve else None
    if force or last is None or at - last >= EQUITY_SAMPLE:
        value = round(state.equity(), 2)
        if state.equity_curve and state.equity_curve[-1][0] == at:
            state.equity_curve[-1] = (at, value)
        else:
            state.equity_curve.append((at, value))


def step(state: SimState, bar: Bar) -> None:
    """One revealed 1m bar: pending fills, SL/TP exits, then the mark to market."""
    end = bar.ts + timedelta(minutes=1)
    state.spread = bar.spread
    for order in [o for o in state.orders if o.status == "pending"]:
        fill = _order_trigger(order, bar)
        if fill is not None:
            state.last_price = fill  # the equity the margin check sees
            _fill(state, order, fill, bar.ts)
    for position in list(state.positions):
        hit = _exit_trigger(position, bar)
        if hit is None:
            _excursions(position, bar.low, bar.high)
            continue
        price, reason = hit
        # inside the exit bar the order of high and low is unknown: only the exit price counts
        _excursions(position, price, price)
        _close(state, position, price, bar.ts, reason)
    state.last_price = bar.close
    state.last_time = bar.ts
    # the worst equity inside the bar, for the stop out and the drawdown
    worst = state.balance
    for position in state.positions:
        adverse = bar.low if position.side == "buy" else bar.high
        worst += state.gross(position.side, position.entry_price, adverse, position.lots)
    used = state.margin_used()
    if state.positions and worst <= used * STOP_OUT_LEVEL + EPS:
        state.stop_outs += 1
        state._log(
            "stop_out", bar.ts, price=bar.close,
            data={"equity": round(worst, 2), "margin_used": round(used, 2)},
        )  # fmt: skip
        for position in list(state.positions):
            _close(state, position, bar.close, end, "stop_out")
    equity = state.equity()
    state.equity_peak = max(state.equity_peak, equity)
    for value in (worst, equity):
        if state.equity_peak > EPS:
            dd = (1 - value / state.equity_peak) * 100
            state.max_drawdown_pct = max(state.max_drawdown_pct, dd)
    _sample(state, end)


def run(state: SimState, bars: list[Bar]) -> None:
    for bar in bars:
        step(state, bar)


# --- display bars ----------------------------------------------------------------------------


def aggregate(bars: list[Bar], interval: timedelta) -> list[Bar]:
    """1m bars to a larger timeframe (buckets aligned on the epoch, UTC)."""
    out: list[Bar] = []
    seconds = int(interval.total_seconds())
    for bar in bars:
        bucket_ts = datetime.fromtimestamp(
            int(bar.ts.timestamp()) // seconds * seconds, tz=bar.ts.tzinfo
        )
        if out and out[-1].ts == bucket_ts:
            last = out[-1]
            last.high = max(last.high, bar.high)
            last.low = min(last.low, bar.low)
            last.close = bar.close
            if bar.spread is not None:
                last.spread = max(last.spread or 0.0, bar.spread)
        else:
            out.append(bar.model_copy())
    return out


def atr(bars: list[Bar], period: int = 14) -> float | None:
    """The average true range of the last ``period`` bars (simple mean), or None."""
    if len(bars) < 2:
        return None
    trs = []
    for prev, bar in zip(bars, bars[1:], strict=False):
        trs.append(max(bar.high - bar.low, abs(bar.high - prev.close), abs(bar.low - prev.close)))
    tail = trs[-period:]
    return sum(tail) / len(tail) if tail else None
