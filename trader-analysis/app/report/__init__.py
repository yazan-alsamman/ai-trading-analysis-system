"""MT5 Trade History Report parser. Stateless: bytes in, objects out."""

from app.report.errors import ReportParseError
from app.report.models import (
    BalanceOperation,
    Deal,
    Order,
    ParsedReport,
    Position,
    ReportHeader,
    ReportSummary,
)
from app.report.parser import parse_report
from app.report.symbols import is_gold_symbol

__all__ = [
    "BalanceOperation",
    "Deal",
    "Order",
    "ParsedReport",
    "Position",
    "ReportHeader",
    "ReportParseError",
    "ReportSummary",
    "is_gold_symbol",
    "parse_report",
]
