"""The FxPro MT5 GOLD M1 export, kept outside the repo.

Tab-separated, times in FxPro server time. The server's offset from UTC is measured from the
file itself (``app.market.clock``) and the measured table is kept with the cache. It says
nothing about a trader's report. Parsing millions of rows takes a while, so the columns can be
cached, in the private folder only.
"""

import hashlib
import json
import tomllib
from array import array
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from pathlib import Path

from app.trader.market import clock
from app.trader.market.candles import Bar, CandleSource, is_summary_bar
from app.trader.report.models import Issue

HEADER = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>"
EPOCH = datetime(1970, 1, 1)
# minutes since EPOCH, then the bar
TYPES = ("q", "d", "d", "d", "d", "q", "q", "d")
CACHE_MAGIC = b"M1C2"
PIN_PATH = Path(__file__).resolve().parents[1] / "config" / "price_export.toml"
CLOCK_SETTINGS = (
    "reference_timezone",
    "clock_reopen_hour_ny",
    "clock_min_break_minutes",
    "clock_tolerance_minutes",
    "clock_min_days_per_week",
    "clock_min_week_agreement",
    "clock_reported_changes",
)


def _minutes(when: datetime) -> float:
    return (when - EPOCH).total_seconds() / 60


def parse(lines: Iterable[str], settings: dict) -> tuple[list[array], Counter, clock.ClockTable]:
    """The columns in time order (UTC), the summary bars removed per year, and the clock table
    the times were converted with."""
    first = settings["first_date"].replace("-", ".")
    point = settings["point"]
    columns = [array(kind) for kind in TYPES]
    removed: Counter = Counter()
    lines = iter(lines)
    if next(lines, "").strip() != HEADER:
        raise ValueError("Not an MT5 M1 export: unexpected header.")

    days: dict[str, int] = {}  # date text -> minutes at its midnight
    for number, line in enumerate(lines, 2):
        if not line.strip():
            continue
        try:
            day, text, o, h, lo, c, ticks, volume, spread = line.split("\t")
            if day < first:
                continue
            ticks, volume = int(ticks), int(volume)
            if is_summary_bar(ticks, volume, settings):
                removed[int(day[:4])] += 1
                continue
            if day not in days:
                parsed = date(int(day[:4]), int(day[5:7]), int(day[8:10]))
                days[day] = (parsed - EPOCH.date()).days * 1440
            minute = days[day] + int(text[:2]) * 60 + int(text[3:5])  # still server time
            values = (minute, float(o), float(h), float(lo), float(c), ticks, volume,
                      int(spread) * point)  # fmt: skip
        except ValueError:
            raise ValueError(f"Line {number} of the candle file cannot be read.") from None
        for column, value in zip(columns, values, strict=True):
            column.append(value)

    times = columns[0]
    if any(a >= b for a, b in zip(times, times[1:], strict=False)):
        order = sorted(range(len(times)), key=times.__getitem__)
        columns = [
            array(kind, (col[i] for i in order)) for kind, col in zip(TYPES, columns, strict=True)
        ]
    table = clock.measure(columns[0], settings)
    clock.to_utc(columns[0], table, settings["reference_timezone"])
    return columns, removed, table


def _save(
    path: Path, key: dict, columns: list[array], removed: Counter, table: clock.ClockTable
) -> None:
    head = {"key": key, "rows": len(columns[0]), "removed": removed, "clock": table.to_json()}
    head = json.dumps(head).encode()
    path.parent.mkdir(exist_ok=True)
    partial = path.with_suffix(".partial")
    with partial.open("wb") as file:
        file.write(CACHE_MAGIC + len(head).to_bytes(4, "little") + head)
        for column in columns:
            column.tofile(file)
    partial.replace(path)


def _load(path: Path, key: dict) -> tuple[list[array], Counter, clock.ClockTable] | None:
    """None if there is no cache, or it was made from another file or other settings."""
    try:
        with path.open("rb") as file:
            if file.read(4) != CACHE_MAGIC:
                return None
            head = json.loads(file.read(int.from_bytes(file.read(4), "little")))
            if head["key"] != key:
                return None
            columns = [array(kind) for kind in TYPES]
            for column in columns:
                column.fromfile(file, head["rows"])
    except (OSError, EOFError, ValueError, KeyError):
        return None
    removed = Counter({int(year): n for year, n in head["removed"].items()})
    return columns, removed, clock.ClockTable.from_json(head["clock"])


class PriceExportError(ValueError):
    """The pinned export is not the file its SHA-256 says it is."""


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_pin(path: Path = PIN_PATH) -> dict:
    return tomllib.loads(path.read_text(encoding="utf-8"))["fxpro_export"]


class FxProCsvSource(CandleSource):
    def __init__(
        self,
        path: Path,
        settings: dict,
        cache_dir: Path | None = None,
        drop_last_bar: bool = False,
    ) -> None:
        """``drop_last_bar``: leave out the file's final bar (still forming at export time)."""
        super().__init__(settings)
        stat = path.stat()
        wanted = ("first_date", "point", "summary_tick_volume", *CLOCK_SETTINGS)
        key = {
            "file": path.name,
            "size": stat.st_size,
            "modified": stat.st_mtime_ns,
            **{name: settings[name] for name in wanted},
        }
        if drop_last_bar:  # a key the older caches never had, so they stay valid
            key["drop_last_bar"] = True
        cache = cache_dir / f"{path.stem}.m1cache" if cache_dir else None
        found = _load(cache, key) if cache else None
        if found is None:
            with path.open(encoding="utf-8-sig") as file:
                found = parse(file, settings)
            if drop_last_bar and len(found[0][0]):
                found = ([column[:-1] for column in found[0]], found[1], found[2])
            if cache:
                _save(cache, key, *found)
        self._columns, self.removed_summary_bars, self.clock = found
        for year, count in sorted(self.removed_summary_bars.items()):
            message = f"{count} summary bars removed from {year}."
            self.issues.append(Issue("summary_bars_removed", "info", "Candles", None, message))
        for period in self.clock.unexplained:
            message = f"The candle clock changes on {period.start}, which is not a DST date."
            self.issues.append(Issue("candle_clock_change", "warning", "Candles", None, message))

    @classmethod
    def find(cls, folder: Path, settings: dict) -> "FxProCsvSource | None":
        """The export in the private folder, cached next to it; None if it is not there."""
        # the most recently written export, not the last by name: a re-export may be named
        # differently, and the cache is keyed on the file's size and modification time as well
        files = sorted(
            folder.glob(settings["file_pattern"]), key=lambda f: (f.stat().st_mtime_ns, f.name)
        )
        return cls(files[-1], settings, folder / "cache") if files else None

    @classmethod
    def pinned(
        cls, folder: Path, settings: dict, pin: dict | None = None
    ) -> "FxProCsvSource | None":
        """The export named in config/price_export.toml, checked against its SHA-256 and cached
        next to it; None if it is not in the folder. A file with another hash raises
        PriceExportError: the engine never reads an export it has not been pinned to."""
        pin = pin or load_pin()
        path = folder / pin["file"]
        if not path.is_file():
            return None
        if file_sha256(path) != pin["sha256"]:
            raise PriceExportError("The price export does not match its recorded SHA-256.")
        return cls(path, settings, folder / "cache", drop_last_bar=pin["drop_last_bar"])

    def bounds(self) -> tuple[datetime, datetime] | None:
        times = self._columns[0]
        if not len(times):
            return None
        return EPOCH + timedelta(minutes=times[0]), EPOCH + timedelta(minutes=times[-1])

    def __len__(self) -> int:
        return len(self._columns[0])

    def spread_columns(self) -> tuple:
        """The bar times (minutes since 1970-01-01 UTC) and spreads (price units), for
        aggregates only (market/spread_stats.py)."""
        return self._columns[0], self._columns[-1]

    def range_columns(self) -> tuple:
        """The bar times, highs and lows, for the calendar's price check (news/validation.py),
        which returns ratios only."""
        return self._columns[0], self._columns[2], self._columns[3]

    def _read(self, start_utc: datetime, end_utc: datetime) -> list[Bar]:
        times = self._columns[0]
        first = bisect_left(times, _minutes(start_utc))
        last = bisect_left(times, _minutes(end_utc))
        return [
            Bar(EPOCH + timedelta(minutes=times[i]), *(c[i] for c in self._columns[1:]))
            for i in range(first, last)
        ]
