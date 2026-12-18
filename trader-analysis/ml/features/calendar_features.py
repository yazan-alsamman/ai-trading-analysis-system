"""Minutes to and since the nearest High and Medium event, as the world knew the schedule at ``t``.

``Calendar.known_at(moment)`` answers for one moment and walks every row, so it is evaluated once
per STRETCH of time in which its answer cannot change: it changes only at the notice instants of
rescheduled or cancelled rows, at their original times and at their new times (see
``app.news.calendar._known``). Each candidate then reads the event list of its stretch.
"""

from datetime import datetime

import numpy as np

from app.news.calendar import Calendar, _notice_instant

EPOCH = datetime(1970, 1, 1)


def _minute(moment: datetime) -> int:
    return int((moment - EPOCH).total_seconds() // 60)


class CalendarIndex:
    def __init__(self, calendar: Calendar, cap_minutes: int) -> None:
        self.calendar = calendar
        self.cap = cap_minutes
        points: set[datetime] = set()
        for entry in calendar.entries:
            if entry.status == "scheduled":
                continue
            notice = _notice_instant(entry, 0)
            if notice is not None:
                points.add(notice)
            points.update(entry.originals)
            if entry.event is not None:
                points.add(entry.event.time_utc)
        ordered = sorted(points)
        self.starts = np.array([_minute(p) for p in ordered], dtype=np.int64)
        moments = [ordered[0].replace(year=1970)] if ordered else [EPOCH]  # before every change
        self.segments = []
        for moment in moments + ordered:
            events = calendar.known_at(moment)
            self.segments.append(
                {
                    imp: np.array(
                        sorted({_minute(e.time_utc) for e in events if e.importance == imp}),
                        dtype=np.int64,
                    )
                    for imp in ("High", "Medium")
                }
            )

    def events_at(self, moment: datetime, importance: str) -> np.ndarray:
        """The event minutes known at ``moment`` (for tests: the same answer, one moment)."""
        segment = int(np.searchsorted(self.starts, _minute(moment), side="right"))
        return self.segments[segment][importance]

    def query(self, t: np.ndarray) -> dict[str, np.ndarray]:
        """For entry minutes ``t``: minutes to the next and since the last event of each
        importance, capped (and equal to the cap when there is none within it)."""
        segment = np.searchsorted(self.starts, t, side="right")
        out = {
            f"min_{way}_{name}_event": np.full(len(t), float(self.cap))
            for name in ("high", "medium")
            for way in ("to", "since")
        }
        for index in np.unique(segment):
            here = segment == index
            tt = t[here]
            for importance, name in (("High", "high"), ("Medium", "medium")):
                times = self.segments[index][importance]
                if not len(times):
                    continue
                nxt = np.searchsorted(times, tt, side="left")  # first event at or after t
                has_next = nxt < len(times)
                to = np.where(has_next, times[np.minimum(nxt, len(times) - 1)] - tt, self.cap)
                has_prev = nxt > 0
                since = np.where(has_prev, tt - times[np.maximum(nxt - 1, 0)], self.cap)
                out[f"min_to_{name}_event"][here] = np.minimum(to, self.cap)
                out[f"min_since_{name}_event"][here] = np.minimum(since, self.cap)
        return out
