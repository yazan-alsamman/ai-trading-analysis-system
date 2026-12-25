"""MT5 Trade History Report parser. Stateless: bytes in, objects out."""

from app.trader.report.errors import ReportParseError
from app.trader.report.models import (
    BalanceOperation,
    Deal,
    Issue,
    OpenPosition,
    Order,
    ParsedReport,
    Position,
    ReportHeader,
    ReportSummary,
    WorkingOrder,
)
from app.trader.report.parser import parse_report
from app.trader.report.symbols import is_gold_symbol

__all__ = [
    "BalanceOperation",
    "Deal",
    "Issue",
    "OpenPosition",
    "Order",
    "ParsedReport",
    "Position",
    "ReportHeader",
    "ReportParseError",
    "ReportSummary",
    "WorkingOrder",
    "is_gold_symbol",
    "parse_report",
]
