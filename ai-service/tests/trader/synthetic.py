"""Made-up reports for the rules: GOLD trades and deposits, linked by the parser's own linking."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.trader.ledger import build_ledger, load_config
from app.trader.report.linking import link
from app.trader.report.models import (
    Deal,
    Order,
    ParsedReport,
    Position,
    ReportHeader,
    ReportSummary,
)
from app.trader.report.profiles import MT5_EN
from app.trader.rules import evaluate_rules

CONFIG = load_config()
START = datetime(2026, 3, 2, 9, 0)


def at(minutes: float) -> datetime:
    return START + timedelta(minutes=minutes)


@dataclass
class T:
    """A closed GOLD trade. ``open`` and ``close`` are minutes after ``START``."""

    open: float
    close: float
    pnl: float = -1.0  # price move in the trade's favour
    side: str = "buy"
    lots: float = 0.1
    entry: float = 3700.0
    sl: float | None = 3690.0  # at entry
    final_sl: float | None | str = "same"
    tp: float | None = 3720.0
    by: str = ""  # "sl", "tp", "so"; empty: manual


def report(
    trades: list[T],
    cash: list[tuple[float, float, str]] = (),  # (minutes, amount, comment)
    currency: str = "USD",
    exported: datetime | None = datetime(2027, 1, 1),
) -> ParsedReport:
    positions, orders, events = [], [], [(at(-60), None, 10_000.0, "Deposit", None)]
    for minutes, amount, comment in cash:
        events.append((at(minutes), None, amount, comment, None))
    for number, t in enumerate(trades, 1):
        direction = 1 if t.side == "buy" else -1
        exit_price = round(t.entry + direction * t.pnl, 2)
        profit = round(t.pnl * t.lots * 100, 2)
        final_sl = t.sl if t.final_sl == "same" else t.final_sl
        opened, closed = at(t.open), at(t.close)
        positions.append(
            Position(
                number, "GOLD", t.side, t.lots, opened, t.entry, closed, exit_price,
                final_sl, t.tp, 0.0, 0.0, profit,
            )
        )  # fmt: skip
        orders.append(
            Order(
                number, "GOLD", t.side, t.lots, t.lots, None, t.sl, t.tp, opened, opened,
                "filled", "",
            )
        )  # fmt: skip
        other = "sell" if t.side == "buy" else "buy"
        comment = f"[{t.by} {exit_price}]" if t.by else ""
        events.append((opened, (t, number, t.side, "in", t.entry), 0.0, "", None))
        events.append((closed, (t, 1000 + number, other, "out", exit_price), profit, comment, None))

    deals, balance = [], 0.0
    for index, (time, trade, amount, comment, _) in enumerate(sorted(events, key=lambda e: e[0])):
        balance = round(balance + amount, 2)
        if trade is None:
            symbol, kind, direction, volume, price, order = "", "balance", "", None, None, None
        else:
            t, order, kind, direction, price = trade
            symbol, volume = "GOLD", t.lots
        deals.append(
            Deal(
                500_000 + index, time, symbol, kind, direction, volume, price, order,
                0.0, 0.0, 0.0, amount, balance, comment,
            )
        )  # fmt: skip
    link(positions, [], orders, deals, {"GOLD": 0.01}, MT5_EN)
    header = ReportHeader("****0001", currency, "s", "demo", "Hedge", "c", exported)
    operations = [d for d in deals if not d.symbol]
    return ParsedReport(
        "mt5_en", header, positions, orders, deals, operations, [], [],
        ReportSummary(balance, balance),
    )  # fmt: skip


def evaluate(parsed: ParsedReport):
    return evaluate_rules(parsed, build_ledger(parsed, CONFIG), CONFIG)


def run(trades: list[T], **kwargs):
    return evaluate(report(trades, **kwargs))


def hits(result, rule: str) -> list:
    return [r for r in result.results if r.rule == rule]


def hit_positions(result, rule: str) -> list[int]:
    return sorted(t for r in hits(result, rule) for t in r.scope.positions)


def statuses(result, rule: str) -> list:
    return [s for s in result.statuses if s.rule == rule]
