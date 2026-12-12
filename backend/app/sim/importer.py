"""Load the scenario bars into ``sim_candles`` (docs/coach-simulator.md, "Importing bars").

- ``from_file``: an MT5 "Export Bars" file (``<DATE> <TIME> <OPEN> ...``, tab separated, in
  the broker's server time: pass ``source_tz``, Europe/Athens for FxPro) or a plain CSV with a
  header ``time,open,high,low,close[,spread]`` (spread in USD; ISO 8601 or epoch seconds, UTC
  unless ``source_tz``; ``.csv.gz`` is read too). The repository's
  ``ai-service/tools/mt5/ExportHistory.mq5`` writes the first.
- ``from_candles``: copy the platform's own 1m candles of an instrument (for a scenario inside
  the period the live feed has stored).
- ``demo_bars``: synthetic bars for development only (a random walk): never on production.

Only bars inside a scenario window (history start to end) are kept unless ``keep_all``.
"""

from __future__ import annotations

import csv
import gzip
import math
import random
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.candle import Candle
from app.models.instrument import Instrument
from app.models.sim import SimCandle
from app.sim.engine import Bar
from app.sim.scenarios import SCENARIOS

CHUNK = 4_000  # 8 parameters a row; asyncpg allows 32,767 a statement


def in_scenarios(symbol: str, ts: datetime) -> bool:
    return any(s.symbol == symbol and s.history_start <= ts < s.end for s in SCENARIOS)


def _localize(naive: datetime, tz: ZoneInfo | None) -> datetime:
    if naive.tzinfo is not None:
        return naive.astimezone(UTC)
    return naive.replace(tzinfo=tz or UTC).astimezone(UTC)


def parse_lines(lines: Iterable[str], source_tz: str | None = None) -> list[Bar]:
    tz = ZoneInfo(source_tz) if source_tz else None
    rows = [line.rstrip("\r\n") for line in lines if line.strip()]
    if not rows:
        return []
    bars: list[Bar] = []
    if rows[0].startswith("<DATE>"):
        for line in rows[1:]:
            parts = line.split("\t")
            when = datetime.strptime(f"{parts[0]} {parts[1]}", "%Y.%m.%d %H:%M:%S")
            o, h, lo, c = (float(x) for x in parts[2:6])
            bars.append(Bar(ts=_localize(when, tz), open=o, high=h, low=lo, close=c))
    else:
        reader = csv.DictReader(rows)
        fields = {f.lower().strip(): f for f in reader.fieldnames or []}
        key = next((fields[k] for k in ("time", "ts", "datetime", "date") if k in fields), None)
        if key is None or not {"open", "high", "low", "close"} <= set(fields):
            raise ValueError("expected an MT5 export or a CSV with time,open,high,low,close")
        for row in reader:
            raw = row[key].strip()
            if raw.replace(".", "", 1).isdigit():
                value = float(raw)
                when = datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=UTC)
            else:
                when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            bars.append(
                Bar(
                    ts=_localize(when, tz),
                    open=float(row[fields["open"]]),
                    high=float(row[fields["high"]]),
                    low=float(row[fields["low"]]),
                    close=float(row[fields["close"]]),
                    spread=(
                        float(row[fields["spread"]])
                        if "spread" in fields and row[fields["spread"]].strip()
                        else None
                    ),
                )
            )
    for b in bars:
        if not (b.low <= min(b.open, b.close) and b.high >= max(b.open, b.close)):
            raise ValueError(f"bad bar at {b.ts.isoformat()}: high/low do not hold open/close")
        if b.ts.second or b.ts.microsecond:
            raise ValueError(f"bar at {b.ts.isoformat()} is not on a minute")
    return bars


async def upsert(
    session: AsyncSession, symbol: str, bars: list[Bar], keep_all: bool = False
) -> int:
    kept = [b for b in bars if keep_all or in_scenarios(symbol, b.ts)]
    for i in range(0, len(kept), CHUNK):
        chunk = kept[i : i + CHUNK]
        stmt = insert(SimCandle).values(
            [
                {"symbol": symbol, "ts": b.ts, "open": b.open, "high": b.high, "low": b.low,
                 "close": b.close, "spread": b.spread}
                for b in chunk
            ]
        )  # fmt: skip
        stmt = stmt.on_conflict_do_update(
            index_elements=["symbol", "ts"],
            set_={c: stmt.excluded[c] for c in ("open", "high", "low", "close", "spread")},
        )
        await session.execute(stmt)
    await session.commit()
    return len(kept)


async def from_file(
    session: AsyncSession, path: Path, symbol: str, source_tz: str | None, keep_all: bool
) -> tuple[int, int]:
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in raw[:200]:  # MT5 may write UTF-16
        text = raw.decode("utf-16")
    else:
        text = raw.decode("utf-8-sig", errors="replace")
    bars = parse_lines(text.splitlines(), source_tz)
    return len(bars), await upsert(session, symbol, bars, keep_all)


async def from_candles(
    session: AsyncSession, instrument_symbol: str, symbol: str, keep_all: bool
) -> tuple[int, int]:
    instrument = (
        (await session.execute(select(Instrument).where(Instrument.symbol == instrument_symbol)))
        .scalars()
        .first()
    )
    if instrument is None:
        raise ValueError(f"no instrument {instrument_symbol}")
    total = kept = 0
    for s in SCENARIOS:
        if s.symbol != symbol:
            continue
        rows = await session.execute(
            select(Candle.ts, Candle.open, Candle.high, Candle.low, Candle.close)
            .where(
                Candle.instrument_id == instrument.id,
                Candle.ts >= s.history_start,
                Candle.ts < s.end,
            )
            .order_by(Candle.ts)
        )
        bars = [Bar(ts=r.ts, open=r.open, high=r.high, low=r.low, close=r.close) for r in rows]
        total += len(bars)
        kept += await upsert(session, symbol, bars, keep_all)
    return total, kept


def demo_bars(symbol: str, seed: int = 7) -> list[Bar]:
    """Synthetic 1m bars over every scenario window (Mon 00:00 to Fri 21:00 only)."""
    rng = random.Random(seed)
    bars: list[Bar] = []
    for s in SCENARIOS:
        if s.symbol != symbol:
            continue
        price = 1600.0 + 400 * rng.random()
        t = s.history_start
        while t < s.end:
            weekend = (
                t.weekday() == 5
                or (t.weekday() == 4 and t.hour >= 21)
                or (t.weekday() == 6 and t.hour < 22)
            )
            if not weekend:
                vol = 0.6 * (2.5 if s.difficulty == "advanced" else 1.0)
                o = price
                c = max(1.0, o + rng.gauss(0, vol))
                h = max(o, c) + abs(rng.gauss(0, vol / 2))
                lo = min(o, c) - abs(rng.gauss(0, vol / 2))
                bars.append(Bar(ts=t, open=round(o, 2), high=round(h, 2), low=round(lo, 2),
                                close=round(c, 2)))  # fmt: skip
                price = c
            t += timedelta(minutes=1)
    assert all(math.isfinite(b.close) for b in bars)
    return bars
