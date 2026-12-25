"""The price known at a moment of a report: candles plus the report's offset."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.trader.market.candles import CandleSource
from app.trader.market.offset import OffsetEstimate, estimate_offsets
from app.trader.report.models import ParsedReport

MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float  # a floor: the bar keeps only its lowest spread


@dataclass
class Market:
    source: CandleSource
    offsets: OffsetEstimate
    max_age_minutes: int

    def quote(self, report_time: datetime) -> Quote | None:
        """From the last bar that had CLOSED by then (nothing later is used). None if the
        offset is unresolved or there is no recent bar."""
        offset = self.offsets.offset_at(report_time)
        if offset is None:
            return None
        now = report_time - timedelta(hours=offset)
        bars = self.source.get_m1(now - (self.max_age_minutes + 1) * MINUTE, now)
        closed = [b for b in bars if b.time + MINUTE <= now]
        if not closed:
            return None
        return Quote(closed[-1].close, closed[-1].close + closed[-1].spread)


def build_market(report: ParsedReport, source: CandleSource, settings: dict) -> Market:
    """``settings`` is the config's [market] table."""
    offsets = estimate_offsets(report, source, settings)
    return Market(source, offsets, settings["quote_max_age_minutes"])
