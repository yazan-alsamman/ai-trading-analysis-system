"""The versioned economic calendar: a CSV and its manifest in ``data/calendar``.

Loading fails loudly (``CalendarError``, naming every problem found) if the checksum or row
count does not match the manifest, an id or event is duplicated, a time is not its local date
and time converted with America/New_York (IANA rules, so daylight saving is right: 08:30 ET is
12:30 UTC in summer and 13:30 UTC in winter), a status does not fit its dates, or an event lies
outside the coverage the manifest states.

Only ``scheduled`` and ``rescheduled`` rows are events. A cancelled row has no date or time and
is never returned by ``events``.

Two file formats are read: the first (15 columns) and the one that adds ``notice_date_local``, the
date the publisher announced a reschedule or cancellation. ``Calendar.events`` and ``near`` (what
M08 uses) are the final, actual schedule and ignore the notice date. ``Calendar.known_at`` answers
the other question, for model features: what was scheduled as the world knew it at a given moment.
"""

import csv
import hashlib
import io
import json
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_DIR = Path(__file__).resolve().parents[1] / "data" / "calendar"
COLUMNS_V1 = (
    "event_id,event_code,event_name,publisher,reference_period,date_local,time_local,time_zone,"
    "datetime_utc,importance,status,original_date_local,source_url,retrieved_on,note"
).split(",")
COLUMNS = [*COLUMNS_V1, "notice_date_local"]  # the current format
ESTIMATED_PREFIX = "ESTIMATED TIME"  # a row's note starts with this when its time is not stated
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
    reference_period: str = ""
    time_estimated: bool = False  # the source did not state this time; the publisher's usual one


@dataclass(frozen=True)
class Entry:
    """One calendar row as the point-in-time query needs it."""

    event: Event | None  # the final event; None for a cancelled row
    event_id: str
    code: str
    name: str
    publisher: str
    importance: str
    reference_period: str
    status: str
    originals: tuple[datetime, ...]  # naive UTC, the dates the event was first scheduled for
    notice: date | None  # the day the publisher announced the change, when it is known
    estimated: bool


@dataclass(frozen=True)
class Calendar:
    version: str
    coverage_from: date  # included
    coverage_to: date  # included
    events: tuple[Event, ...]  # usable events only, by time
    cancelled: int  # rows kept out
    entries: tuple[Entry, ...] = field(default=(), repr=False)  # every row, for known_at

    def covers(self, when_utc: datetime) -> bool:
        return self.coverage_from <= when_utc.date() <= self.coverage_to

    def near(
        self, when_utc: datetime, minutes: float, importance: str | None = None
    ) -> list[Event]:
        """The events within ``minutes`` before or after ``when_utc``, both ends included,
        of one ``importance`` if given."""
        span = timedelta(minutes=minutes)
        times = [e.time_utc for e in self.events]
        found = self.events[
            bisect_left(times, when_utc - span) : bisect_right(times, when_utc + span)
        ]
        return [e for e in found if importance is None or e.importance == importance]

    def known_at(
        self,
        moment_utc: datetime,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        notice_lag_days: int = 0,
    ) -> list[Event]:
        """The events as scheduled and known at ``moment_utc`` (naive UTC), by time.

        For model features, so that nothing is used before the world knew it. An event that was
        later rescheduled appears at its original time until its notice date and at its new time
        from that date on; one that was cancelled disappears from its notice date. A change counts
        as known from the start of its notice date in New York (``notice_lag_days`` pushes that
        later, for a stricter reading: the time of day of a notice is not recorded). A row
        with no notice date is treated as known only when it can no longer be missed: a
        cancelled event is gone from its original time, a rescheduled one is shown at its new time
        only once that time has come, and in between nothing is shown. Rows that never changed are
        known throughout (the publishers issue their schedules well ahead). The original time of
        day of a reschedule is the row's own time (the sources state original dates only), and a
        cancelled row's is the usual time of its event code.

        ``start`` and ``end`` (both included) keep the events whose time lies between them.
        """
        groups: dict[tuple[str, str], list[Entry]] = defaultdict(list)
        for entry in self.entries:
            groups[(entry.code, entry.reference_period)].append(entry)
        found: list[Event] = []
        for rows in groups.values():
            for entry, when in _known(rows, moment_utc, notice_lag_days):
                if (start is None or when >= start) and (end is None or when <= end):
                    found.append(_shown(entry, when))
        found.sort(key=lambda e: (e.time_utc, e.event_id))
        return found


def _notice_instant(entry: Entry, lag_days: int) -> datetime | None:
    if entry.notice is None:
        return None
    local = datetime.combine(entry.notice + timedelta(days=lag_days), datetime.min.time())
    return local.replace(tzinfo=ZoneInfo(ZONE)).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)


def _known(rows: list[Entry], moment: datetime, lag_days: int) -> list[tuple[Entry, datetime]]:
    """The (row, time) pairs one event shows as at ``moment``."""
    changed = [r for r in rows if r.status != "scheduled"]
    if not changed:
        return [(r, r.event.time_utc) for r in rows if r.event is not None]
    announced = [
        (instant, r)
        for r in changed
        if (instant := _notice_instant(r, lag_days)) is not None and instant <= moment
    ]
    if announced:
        _, last = max(announced, key=lambda pair: (pair[0], pair[1].status == "rescheduled"))
        return [(last, last.event.time_utc)] if last.event is not None else []
    shown: dict[datetime, Entry] = {}
    for row in changed:
        for original in row.originals:
            # an announced-later change leaves the original official; an unannounced one does
            # not outlive the moment it was due
            if row.notice is not None or moment < original:
                shown.setdefault(original, row)
        if row.event is not None and row.notice is None and moment >= row.event.time_utc:
            shown.setdefault(row.event.time_utc, row)
    return [(row, when) for when, row in shown.items()]


def _shown(entry: Entry, when: datetime) -> Event:
    if entry.event is not None and entry.event.time_utc == when:
        return entry.event
    return Event(
        entry.event_id, entry.code, entry.name, entry.publisher, entry.importance,
        "scheduled", when, entry.reference_period, entry.estimated,
    )  # fmt: skip


def _utc_text(day: str, clock: str, zone: str) -> str:
    local = datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=ZoneInfo(zone))
    return local.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")


def _notice(row: dict, problems: list[str]) -> date | None:
    text = row["notice_date_local"]
    if not text:
        return None
    if row["status"] == "scheduled":
        problems.append(f"{row['event_id']}: a notice date on a row that never changed")
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        problems.append(f"{row['event_id']}: the notice date is not a date")
        return None


def _entry(row: dict, event: Event | None, clock: str, notice: date | None) -> Entry:
    originals = []
    for day in filter(None, row["original_date_local"].split(";")):
        try:
            when = datetime.strptime(_utc_text(day, clock, row["time_zone"]), "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            continue  # reported by the checks on the row itself
        originals.append(when)
    return Entry(
        event, row["event_id"], row["event_code"], row["event_name"], row["publisher"],
        row["importance"], row["reference_period"], row["status"], tuple(originals), notice,
        row["note"].startswith(ESTIMATED_PREFIX),
    )  # fmt: skip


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
    if reader.fieldnames not in (COLUMNS_V1, COLUMNS):
        raise CalendarError("The calendar's columns are not the expected ones.")
    rows = list(reader)
    for row in rows:
        row.setdefault("notice_date_local", "")  # the first format has no such column
    usual_time = {
        code: Counter(r["time_local"] for r in rows if r["event_code"] == code and r["time_local"])
        for code in {r["event_code"] for r in rows}
    }
    if len(rows) != manifest["row_count"]:
        problems.append(f"{len(rows)} rows, the manifest says {manifest['row_count']}")
    try:
        first = date.fromisoformat(manifest["coverage_from"])
        last = date.fromisoformat(manifest["coverage_to"])
    except ValueError:
        raise CalendarError("The manifest's coverage dates are not dates.") from None
    importance = set(manifest.get("importance_included", ()))

    events, entries, seen_ids, seen_events, cancelled = [], [], set(), set(), 0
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
        notice = _notice(row, problems)
        if status == "cancelled":
            cancelled += 1
            if any(dates):
                problems.append(f"{ident}: a cancelled row has a date or time")
                continue
            clock = (usual_time[row["event_code"]].most_common(1) or [("08:30", 0)])[0][0]
            entries.append(_entry(row, None, clock, notice))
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
        if notice is not None and notice > when.date():
            problems.append(f"{ident}: the notice date is after the event")
        event = Event(
            ident, row["event_code"], row["event_name"], row["publisher"],
            row["importance"], status, when, row["reference_period"],
            row["note"].startswith(ESTIMATED_PREFIX),
        )  # fmt: skip
        events.append(event)
        entries.append(_entry(row, event, row["time_local"], notice))
    if problems:
        raise CalendarError("Calendar not valid: " + "; ".join(problems))
    events.sort(key=lambda e: (e.time_utc, e.event_id))
    return Calendar(
        manifest["calendar_version"], first, last, tuple(events), cancelled, tuple(entries)
    )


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
