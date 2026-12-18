"""The time check, before training (design): is the clock right?

1. On the actual NFP and CPI release minutes of the calendar, the bar of the release shows a jump
   in tick volume and in range against the half hour before it. A clock that is an hour off would
   put the jump in another bar. The same test at a control time (no release) shows how often the
   jump appears by chance.
2. The daily break (and the weekly close and open) sits at the scheduled New York time.

Counts and percentages only, per year.
"""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

UTC = ZoneInfo("UTC")


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


KEYS_FOUND = ("tick", "range", "both", "tick_peak", "range_peak", "tick_peak_1", "range_peak_1")
KEYS = (
    "events",
    "evaluated",
    *KEYS_FOUND,
    "control_evaluated",
    "control_range",
    "control_both",
)


def release_jumps(
    bars_ts: np.ndarray,
    tick: np.ndarray,
    price_range: np.ndarray,
    events: list[tuple[str, datetime]],
    p: dict,
) -> dict:
    """``bars_ts``: minutes (UTC) of the usable bars, sorted; ``events``: (code, naive UTC time)."""
    base_n, base_gap = p["baseline_minutes"], p["baseline_gap_minutes"]
    window = p["peak_window_minutes"]

    def test(minute: int) -> dict | None:
        pos = int(np.searchsorted(bars_ts, minute))
        if pos >= len(bars_ts) or bars_ts[pos] != minute:
            return None
        lo = int(np.searchsorted(bars_ts, minute - base_gap - base_n))
        hi = int(np.searchsorted(bars_ts, minute - base_gap))
        if hi - lo < p["baseline_min_bars"]:
            return None
        base_tick = float(np.median(tick[lo:hi]))
        base_range = float(np.median(price_range[lo:hi]))
        a = int(np.searchsorted(bars_ts, minute - window))
        b = int(np.searchsorted(bars_ts, minute + window, side="right"))
        tick_ok = base_tick > 0 and tick[pos] >= p["tick_multiple"] * base_tick
        range_ok = base_range > 0 and price_range[pos] >= p["range_multiple"] * base_range
        peak_tick = a + int(np.argmax(tick[a:b]))
        peak_range = a + int(np.argmax(price_range[a:b]))
        return {
            "tick": bool(tick_ok),
            "range": bool(range_ok),
            "both": bool(tick_ok and range_ok),
            "tick_peak": bool(tick[pos] >= tick[a:b].max()),
            "range_peak": bool(price_range[pos] >= price_range[a:b].max()),
            "tick_peak_1": bool(abs(int(bars_ts[peak_tick]) - minute) <= 1),
            "range_peak_1": bool(abs(int(bars_ts[peak_range]) - minute) <= 1),
        }

    epoch = datetime(1970, 1, 1)
    rows: dict[tuple[int, str], dict] = {}
    first, last = (int(bars_ts[0]), int(bars_ts[-1])) if len(bars_ts) else (0, -1)
    for code, when in events:
        minute = int((when - epoch).total_seconds() // 60)
        if not first <= minute <= last:
            continue
        row = rows.setdefault(
            (when.year, code),
            dict.fromkeys(KEYS, 0),
        )
        row["events"] += 1
        found = test(minute)
        if found:
            row["evaluated"] += 1
            for key in KEYS_FOUND:
                row[key] += found[key]
        control = test(minute + p["control_shift_minutes"])
        if control:
            row["control_evaluated"] += 1
            row["control_range"] += control["range"]
            row["control_both"] += control["both"]
    return _summarise(rows)


def _summarise(rows: dict[tuple[int, str], dict]) -> dict:
    def shares(row: dict) -> dict:
        n = row["evaluated"]
        return {
            "events_in_data": row["events"],
            "evaluated": n,
            "tick_jump_pct": _pct(row["tick"], n),
            "range_jump_pct": _pct(row["range"], n),
            "both_pct": _pct(row["both"], n),
            "range_peak_at_release_pct": _pct(row["range_peak"], n),
            "range_peak_within_1_minute_pct": _pct(row["range_peak_1"], n),
            "tick_peak_at_release_pct": _pct(row["tick_peak"], n),
            "tick_peak_within_1_minute_pct": _pct(row["tick_peak_1"], n),
            "control_range_jump_pct": _pct(row["control_range"], row["control_evaluated"]),
            "control_both_pct": _pct(row["control_both"], row["control_evaluated"]),
        }

    def merge(selected: list[dict]) -> dict:
        keys = selected[0].keys() if selected else ()
        return shares({k: sum(r[k] for r in selected) for k in keys}) if selected else {}

    per_year: dict[str, dict] = {}
    for year in sorted({y for y, _ in rows}):
        per_year[str(year)] = merge([r for (y, _), r in rows.items() if y == year])
    by_code = {}
    for code in sorted({c for _, c in rows}):
        by_code[code] = merge([r for (_, c), r in rows.items() if c == code])
    return {
        "per_year": per_year,
        "by_code": by_code,
        "all_years": merge(list(rows.values())),
    }


BREAK_KEYS = ("days", "skipped", "last_bar_exact", "reopen_exact", "both_exact", "both_within_1")


def daily_break(bars_ts: np.ndarray, first_min: int, last_min: int, s: dict) -> dict:
    """Does the break sit at its scheduled New York time? ``bars_ts``: minutes (UTC) of the
    usable bars. A day with no bars before (or after) the break is skipped (a holiday)."""
    zone = ZoneInfo(s["schedule_zone"])
    start_hour, end_hour = s["schedule_break_start_hour"], s["schedule_break_end_hour"]
    epoch = datetime(1970, 1, 1)

    def utc_minute(day: date, hour: int) -> int:
        local = datetime(day.year, day.month, day.day, hour, tzinfo=zone)
        return int((local.astimezone(UTC).replace(tzinfo=None) - epoch).total_seconds() // 60)

    close_day, open_day = s["schedule_week_close_weekday"], s["schedule_week_open_weekday"]
    counts: dict[tuple[int, str], dict[str, int]] = {}
    day = (epoch + timedelta(minutes=first_min)).date()
    stop = (epoch + timedelta(minutes=last_min)).date()
    while day <= stop:
        weekday = day.weekday()
        if close_day < weekday < open_day:
            day += timedelta(days=1)
            continue
        kind = (
            "week_close"
            if weekday == close_day
            else "week_open"
            if weekday == open_day
            else "daily"
        )
        begin, reopen = utc_minute(day, start_hour), utc_minute(day, end_hour)
        if begin < first_min or reopen > last_min:
            day += timedelta(days=1)
            continue
        cell = counts.setdefault((day.year, kind), dict.fromkeys(BREAK_KEYS, 0))
        after = int(np.searchsorted(bars_ts, begin))
        before_ok = after > 0 and bars_ts[after - 1] >= begin - 60
        after_ok = after < len(bars_ts) and bars_ts[after] <= reopen + 60
        needs_close = kind != "week_open"
        needs_open = kind != "week_close"
        if (needs_close and not before_ok) or (needs_open and not after_ok):
            cell["skipped"] += 1
            day += timedelta(days=1)
            continue
        cell["days"] += 1
        close_gap = abs(int(bars_ts[after - 1]) - (begin - 1)) if needs_close else 0
        open_gap = abs(int(bars_ts[after]) - reopen) if needs_open else 0
        if needs_close:
            cell["last_bar_exact"] += close_gap == 0
        if needs_open:
            cell["reopen_exact"] += open_gap == 0
        cell["both_exact"] += close_gap == 0 and open_gap == 0
        cell["both_within_1"] += close_gap <= 1 and open_gap <= 1
        day += timedelta(days=1)

    out: dict[str, dict] = {}
    for (year, kind), c in sorted(counts.items()):
        n = c["days"]
        row = {"days_checked": n, "days_skipped_no_bars": c["skipped"]}
        if kind != "week_open":
            row["last_bar_before_break_exact_pct"] = _pct(c["last_bar_exact"], n)
        if kind != "week_close":
            row["reopen_exact_pct"] = _pct(c["reopen_exact"], n)
        row["at_scheduled_time_exact_pct"] = _pct(c["both_exact"], n)
        row["at_scheduled_time_within_1_minute_pct"] = _pct(c["both_within_1"], n)
        out.setdefault(str(year), {})[kind] = row
    return out


def usable_series(bars) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    use = bars.usable
    return (
        bars.ts_utc[use],
        bars.tick_volume[use].astype(float),
        (bars.high[use] - bars.low[use]).astype(float),
    )


def range_verdict(release: dict, p: dict) -> dict:
    """PASS/FAIL of the time check, from the price range only (decision: range is the main
    evidence). A year passes if the release-minute range is at least ``range_multiple`` times its
    baseline on at least ``pass_min_range_jump_pct`` of its events, while the same test at the
    control time passes on at most ``pass_max_control_pct`` (so the test can tell). The range peak
    at the release minute is reported as supporting evidence. Tick volume is informational."""

    def passes(row: dict) -> bool | None:
        if not row.get("evaluated"):
            return None
        control = row["control_range_jump_pct"] or 0.0
        return bool(
            row["range_jump_pct"] >= p["pass_min_range_jump_pct"]
            and control <= p["pass_max_control_pct"]
        )

    years = {y: passes(r) for y, r in release["per_year"].items()}
    return {
        "basis": "price range of the release-minute bar (high - low); tick volume is not used",
        "min_range_jump_pct": p["pass_min_range_jump_pct"],
        "max_control_pct": p["pass_max_control_pct"],
        "per_year": years,
        "supporting_range_peak_within_1_minute_pct": {
            y: r["range_peak_within_1_minute_pct"] for y, r in release["per_year"].items()
        },
        "pass": all(v for v in years.values() if v is not None) and bool(years),
    }


def run(bars, calendar, config) -> dict:
    ts, tick, rng = usable_series(bars)
    codes = set(config.time_check["event_codes"])
    events = [(e.code, e.time_utc) for e in calendar.events if e.code in codes]
    release = release_jumps(ts, tick, rng, events, config.time_check)
    return {
        "calendar_version": calendar.version,
        "event_codes": sorted(codes),
        "criteria": {k: config.time_check[k] for k in config.time_check if k != "event_codes"},
        "release_minute": release,
        "release_minute_verdict": range_verdict(release, config.time_check),
        "release_minute_tick_volume_note": "tick_* fields in release_minute are informational "
        "only: tick volume is excluded from the model (see tick_volume_diagnostic).",
        "scheduled_breaks": daily_break(ts, int(ts[0]), int(ts[-1]), config.market),
    }
