"""A parsed MT5 History Report (milestone 1) into the engine's History (design rule 1).

Only closed gold positions with every needed cell become trades. Close By pairs: MT5 puts the
pair's whole result on one position and 0 on the other; see ``_close_by_exit``. The balance is
rebuilt from the balance before the first deal, the cash flows, and every other closed
position's net result as an adjustment (another symbol, a position with missing cells), so the
balance before each gold trade matches the account's.
"""

from app.trader.engine.history import CashFlow, History, Trade, normalise
from app.trader.ledger import Ledger
from app.trader.report.models import ParsedReport, Position
from app.trader.rules.context import Context

KNOWN_AT_ENTRY = {"none", "added_after_entry", "widened", "tightened", "unchanged", "removed"}


def _close_by_exit(
    p: Position, partner: Position | None, contract: float | None, issues: list[str]
) -> tuple[float, float]:
    """(exit price, net) of one leg of a Close By pair. MT5 shows each leg closed at the other
    leg's open price, which counts the spread twice, and puts the pair's whole result on one leg.
    The market price at the Close By moment is not in the report, so both legs of an equal-volume
    pair are taken to close at the midpoint of the two opens: the legs' results then add up to
    the pair's exactly. Otherwise the reported allocation is kept and the problem noted."""
    if (
        partner is None
        or not contract
        or partner.volume != p.volume
        or None in (p.open_price, partner.open_price)
    ):
        issues.append(f"close_by_allocation_kept:{p.ticket}")
        return p.close_price, p.net_pnl
    middle = (p.open_price + partner.open_price) / 2
    direction = 1 if p.side == "buy" else -1
    gross = direction * (middle - p.open_price) * p.volume * contract
    return middle, round(gross + (p.commission or 0.0) + p.fee + (p.swap or 0.0), 2)


def _contract(ledger: Ledger, symbols: set[str]) -> float | None:
    sizes = {ledger.contract_sizes[s].size.value for s in symbols if s in ledger.contract_sizes}
    return sizes.pop() if len(sizes) == 1 else None


def from_report(report: ParsedReport, ledger: Ledger, context: Context) -> History:
    """``context`` is milestone 1's shared trade context (its trades and their UTC offsets)."""
    issues: list[str] = []
    closed = [
        t
        for t in context.trades
        if t.close_time is not None
        and t.net is not None
        and isinstance(t.position, Position)
        and t.position.close_price is not None
        and t.entry_price is not None
    ]
    contract = _contract(ledger, {t.position.symbol for t in closed})
    by_ticket = {p.ticket: p for p in report.positions}
    trades = []
    for t in closed:
        p = t.position
        known = p.sl_status in KNOWN_AT_ENTRY
        exit_price, net = p.close_price, p.net_pnl
        if p.pnl_allocation == "arbitrary_close_by":
            partner = by_ticket.get(p.close_by_partner)
            exit_price, net = _close_by_exit(p, partner, contract, issues)
        trades.append(
            Trade(
                trade_id=str(t.ticket),
                side=t.side,
                volume=t.lots,
                open_time=t.entry_time,
                close_time=t.close_time,
                entry_price=t.entry_price,
                exit_price=exit_price,
                initial_known=known,
                sl_initial=p.initial_sl if known else None,
                tp_initial=p.initial_tp if known else None,
                sl_final=p.final_sl,
                tp_final=p.final_tp,
                commission=(p.commission or 0.0) + p.fee,
                swap=p.swap or 0.0,
                net_pnl=net,
                open_utc=context.entry_utc(t.entry_time),
                close_utc=context.entry_utc(t.close_time),
            )
        )
    used = {int(t.trade_id) for t in trades}
    flows = [
        CashFlow(f.time, f.amount.value, "deposit" if f.amount.value > 0 else "withdrawal")
        for f in ledger.cash_flows
        if f.in_balance and f.time is not None and f.amount.value is not None
    ]
    for p in report.positions:
        if p.ticket in used or p.close_time is None or p.net_pnl is None:
            continue
        flows.append(CashFlow(p.close_time, p.net_pnl, "adjustment"))
    history = normalise(
        trades,
        currency=report.header.currency,
        contract_size=contract,
        starting_balance=ledger.balance.anchor.value,
        cash_flows=flows,
    )
    if issues:
        history = History(
            history.trades,
            history.currency,
            history.contract_size,
            history.starting_balance,
            history.cash_flows,
            history.symbol,
            history.issues + tuple(issues),
        )
    return history
