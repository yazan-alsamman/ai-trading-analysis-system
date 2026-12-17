"""The FxPro MT5 GOLD M1 export, kept outside the repo.

Tab-separated, times in FxPro server time (Europe/Athens, for THIS export only: it says nothing
about a trader's report). Parsing millions of rows takes a while, so the columns can be cached,
in the private folder only.
"""

import json
from array import array
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app.market.candles import Bar, CandleSource, is_summary_bar
from app.report.models import Issue

HEADER = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>"
EPOCH = datetime(1970, 1, 1)
# minutes since EPOCH, then the bar
TYPES = ("q", "d", "d", "d", "d", "q", "q", "d")
CACHE_MAGIC = b"M1C1"


def _minutes(when: datetime) -> float:
    return (when - EPOCH).total_seconds() / 60


def parse(lines: Iterable[str], settings: dict) -> tuple[list[array], Counter]:
    """The columns in time order, and the summary bars removed per year."""
    zone = ZoneInfo(settings["source_timezone"])
    first = settings["first_date"].replace("-", ".")
    point = settings["point"]
    columns = [array(kind) for kind in TYPES]
    removed: Counter = Counter()
    lines = iter(lines)
    if next(lines, "").strip() != HEADER:
        raise ValueError("Not an MT5 M1 export: unexpected header.")

    days: dict[str, int] = {}  # date text -> minutes at its midnight
    offsets: dict[tuple[str, str], int] = {}  # (date, hour) -> minutes ahead of UTC
    for number, line in enumerate(lines, 2):
        if not line.strip():
            continue
        try:
            day, clock, o, h, lo, c, ticks, volume, spread = line.split("\t")
            if day < first:
                continue
            ticks, volume = int(ticks), int(volume)
            if is_summary_bar(ticks, volume, settings):
                removed[int(day[:4])] += 1
                continue
            hour = clock[:2]
            if day not in days:
                parsed = date(int(day[:4]), int(day[5:7]), int(day[8:10]))
                days[day] = (parsed - EPOCH.date()).days * 1440
            if (day, hour) not in offsets:
                local = datetime(
                    int(day[:4]), int(day[5:7]), int(day[8:10]), int(hour), tzinfo=zone
                )
                offsets[day, hour] = int(local.utcoffset().total_seconds() // 60)
            minute = days[day] + int(hour) * 60 + int(clock[3:5]) - offsets[day, hour]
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
    return columns, removed


def _save(path: Path, key: dict, columns: list[array], removed: Counter) -> None:
    head = json.dumps({"key": key, "rows": len(columns[0]), "removed": removed}).encode()
    path.parent.mkdir(exist_ok=True)
    partial = path.with_suffix(".partial")
    with partial.open("wb") as file:
        file.write(CACHE_MAGIC + len(head).to_bytes(4, "little") + head)
        for column in columns:
            column.tofile(file)
    partial.replace(path)


def _load(path: Path, key: dict) -> tuple[list[array], Counter] | None:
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
    return columns, Counter({int(year): n for year, n in head["removed"].items()})


class FxProCsvSource(CandleSource):
    def __init__(self, path: Path, settings: dict, cache_dir: Path | None = None) -> None:
        super().__init__(settings)
        stat = path.stat()
        wanted = ("source_timezone", "first_date", "point", "summary_tick_volume")
        key = {
            "file": path.name,
            "size": stat.st_size,
            "modified": stat.st_mtime_ns,
            **{name: settings[name] for name in wanted},
        }
        cache = cache_dir / f"{path.stem}.m1cache" if cache_dir else None
        found = _load(cache, key) if cache else None
        if found is None:
            with path.open(encoding="utf-8-sig") as file:
                found = parse(file, settings)
            if cache:
                _save(cache, key, *found)
        self._columns, self.removed_summary_bars = found
        for year, count in sorted(self.removed_summary_bars.items()):
            message = f"{count} summary bars removed from {year}."
            self.issues.append(Issue("summary_bars_removed", "info", "Candles", None, message))

    @classmethod
    def find(cls, folder: Path, settings: dict) -> "FxProCsvSource | None":
        """The export in the private folder, cached next to it; None if it is not there."""
        files = sorted(folder.glob(settings["file_pattern"]))
        return cls(files[-1], settings, folder / "cache") if files else None

    def __len__(self) -> int:
        return len(self._columns[0])

    def _read(self, start_utc: datetime, end_utc: datetime) -> list[Bar]:
        times = self._columns[0]
        first = bisect_left(times, _minutes(start_utc))
        last = bisect_left(times, _minutes(end_utc))
        return [
            Bar(EPOCH + timedelta(minutes=times[i]), *(c[i] for c in self._columns[1:]))
            for i in range(first, last)
        ]
