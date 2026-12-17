"""The versioned economic calendar: a CSV and its manifest in ``data/calendar``.

Loading fails loudly (``CalendarError``, naming every problem found) if the checksum or row
count does not match the manifest, an id or event is duplicated, a time is not its local date
and time converted with America/New_York (IANA rules, so daylight saving is right: 08:30 ET is
12:30 UTC in summer and 13:30 UTC in winter), a status does not fit its dates, or an event lies
outside the coverage the manifest states.

Only ``scheduled`` and ``rescheduled`` rows are events. A cancelled row has no date or time and
is never returned by ``events``.
"""

import csv
import hashlib
import io
import json
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data" / "calendar"
COLUMNS = (
    "event_id,event_code,event_name,publisher,reference_period,date_local,time_local,time_zone,"
    "datetime_utc,importance,status,original_date_local,source_url,retrieved_on,note"
).split(",")
STATUSES = ("scheduled", "rescheduled", "cancelled")
ACTIVE = ("scheduled", "rescheduled")
ZONE = "America/New_York"
MANIFEST_KEYS = ("calendar_version", "coverage_from", "coverage_to", "row_count", "checksum_sha256")


class CalendarError(ValueError):
    """The calendar is not valid; the message lists every problem."""


@dataclass(frozen=True)
class Event:
    event_id: str
    code: str
    name: str
    publisher: str
    importance: str
    status: str  # scheduled or rescheduled
    time_utc: datetime  # naive UTC


@dataclass(frozen=True)
class Calendar:
    version: str
    coverage_from: date  # included
    coverage_to: date  # included
    events: tuple[Event, ...]  # usable events only, by time
    cancelled: int  # rows kept out

    def covers(self, when_utc: datetime) -> bool:
        return self.coverage_from <= when_utc.date() <= self.coverage_to

    def near(self, when_utc: datetime, minutes: float) -> list[Event]:
        """The events within ``minutes`` before or after ``when_utc``, both ends included."""
        span = timedelta(minutes=minutes)
        times = [e.time_utc for e in self.events]
        return list(
            self.events[bisect_left(times, when_utc - span) : bisect_right(times, when_utc + span)]
        )


def _utc_text(day: str, clock: str, zone: str) -> str:
    local = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=ZoneInfo(zone))
    return local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_calendar(csv_path: Path, manifest_path: Path) -> Calendar:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        raw = csv_path.read_bytes()
    except (OSError, ValueError) as error:
        raise CalendarError(f"The calendar files cannot be read: {type(error).__name__}") from None
    problems: list[str] = []
    missing = [k for k in MANIFEST_KEYS if k not in manifest]
    if missing:
        raise CalendarError(f"The manifest lacks: {', '.join(missing)}")
    if hashlib.sha256(raw).hexdigest() != manifest["checksum_sha256"]:
        problems.append("the CSV does not match the manifest's checksum")

    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    if reader.fieldnames != COLUMNS:
        raise CalendarError("The calendar's columns are not the expected ones.")
    rows = list(reader)
    if len(rows) != manifest["row_count"]:
        problems.append(f"{len(rows)} rows, the manifest says {manifest['row_count']}")
    try:
        first = date.fromisoformat(manifest["coverage_from"])
        last = date.fromisoformat(manifest["coverage_to"])
    except ValueError:
        raise CalendarError("The manifest's coverage dates are not dates.") from None
    importance = set(manifest.get("importance_included", ()))

    events, seen_ids, seen_events, cancelled = [], set(), set(), 0
    for row in rows:
        ident = row["event_id"]
        if ident in seen_ids:
            problems.append(f"{ident}: duplicate event_id")
        seen_ids.add(ident)
        status = row["status"]
        if status not in STATUSES:
            problems.append(f"{ident}: unknown status")
            continue
        if row["time_zone"] != ZONE:
            problems.append(f"{ident}: time zone is not {ZONE}")
        if importance and row["importance"] not in importance:
            problems.append(f"{ident}: importance not in the manifest's list")
        dates = (row["date_local"], row["time_local"], row["datetime_utc"])
        if status == "cancelled":
            cancelled += 1
            if any(dates):
                problems.append(f"{ident}: a cancelled row has a date or time")
            continue
        if not all(dates):
            problems.append(f"{ident}: {status} but a date or time is missing")
            continue
        try:
            expected = _utc_text(row["date_local"], row["time_local"], row["time_zone"])
        except (ValueError, KeyError):
            problems.append(f"{ident}: date or time cannot be read")
            continue
        if row["datetime_utc"] != expected:
            problems.append(f"{ident}: datetime_utc is not its local time converted")
            continue
        when = datetime.strptime(expected, "%Y-%m-%dT%H:%M:%SZ")
        if not first <= when.date() <= last:
            problems.append(f"{ident}: outside the coverage")
        if status == "rescheduled" and not row["original_date_local"]:
            problems.append(f"{ident}: rescheduled without its original date")
        if status == "rescheduled" and row["date_local"] in row["original_date_local"].split(";"):
            problems.append(f"{ident}: rescheduled to its original date")
        key = (row["event_code"], when)
        if key in seen_events:
            problems.append(f"{ident}: the same event at the same time twice")
        seen_events.add(key)
        events.append(
            Event(
                ident, row["event_code"], row["event_name"], row["publisher"],
                row["importance"], status, when,
            )
        )  # fmt: skip
    if problems:
        raise CalendarError("Calendar not valid: " + "; ".join(problems))
    events.sort(key=lambda e: (e.time_utc, e.event_id))
    return Calendar(manifest["calendar_version"], first, last, tuple(events), cancelled)


def load_calendar(directory: Path = DEFAULT_DIR, version: str | None = None) -> Calendar:
    """The calendar of ``version``, or the newest one in the folder."""
    manifests = {}
    for path in directory.glob("*.manifest.json"):
        try:
            found = json.loads(path.read_text(encoding="utf-8"))["calendar_version"]
        except (OSError, ValueError, KeyError):
            raise CalendarError(f"{path.name} is not a calendar manifest.") from None
        manifests[found] = path

    def order(text: str) -> tuple:
        stamp, _, number = text.partition("-")
        return tuple(int(p) if p.isdigit() else 0 for p in (*stamp.split("."), number))

    if not manifests:
        raise CalendarError("No calendar is in the calendar folder.")
    chosen = version or max(manifests, key=order)
    if chosen not in manifests:
        raise CalendarError(f"Calendar version {chosen} is not in the calendar folder.")
    manifest = manifests[chosen]
    return read_calendar(
        manifest.with_name(manifest.name.removesuffix(".manifest.json") + ".csv"), manifest
    )
