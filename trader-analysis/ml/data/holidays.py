"""Market holiday closures and early closes of gold, from the presence of bars (step 4b).

A DATA-VERIFICATION step like step 2 Part A: it reads the candle export through the loader that
Part A uses and looks at bar PRESENCE only (the timestamps and the summary flag; no price is
read, kept or printed), for every year including the sealed period, because the question is when
the market was closed, not what it did. It never goes through the model access layer and never
weakens it: prices, labels and features of the sealed period stay untouched.

Candidates are US holidays only (a fixed list of rules, below). A candidate date is ACCEPTED only
where the data shows a closure on that New York date: the longest stretch of scheduled-open
minutes without a bar is at least ``MIN_RUN`` minutes and reaches the daily break (so it is a
closure of the day session, not an outage in the middle of the day). It is "closed" if the stretch
starts within ``START_TOLERANCE`` minutes of the day's first scheduled minute, else "early_close".
A date that is not a candidate is never added, whatever the data shows.

    python -m ml.data.holidays      # writes config/model_holidays.toml
"""

import argparse
import os
import sys
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from ml.config import HOLIDAYS_PATH, ModelConfig, load_model_config
from ml.data import integrity as it

NY, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
EPOCH = datetime(1970, 1, 1)
MIN_RUN = 60  # minutes without a bar for a closure
START_TOLERANCE = 30  # a closure starting this close to the day's first minute is a full closure
BREAK_TOLERANCE = 2  # the stretch must end within this many minutes of the daily break
FIRST_DATE = date(2021, 6, 1)  # the first date of the economic calendar


@dataclass(frozen=True)
class Candidate:
    day: date
    name: str


def easter(year: int) -> date:
    """Western Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The n-th ``weekday`` (Monday 0) of a month; n = -1 is the last."""
    if n > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = (date(year + (month == 12), month % 12 + 1, 1)) - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def candidates(first_year: int, last_year: int) -> list[Candidate]:
    """The candidate holiday dates: each US holiday on its date, and the observed weekday when it
    falls on a weekend (Saturday: the Friday before, Sunday: the Monday after)."""
    nominal: dict[date, str] = {}
    observed: dict[date, str] = {}

    def add(day: date, name: str, fixed: bool = False) -> None:
        nominal.setdefault(day, name)
        if fixed and day.weekday() == 5:
            observed.setdefault(day - timedelta(days=1), f"{name} (observed)")
        if fixed and day.weekday() == 6:
            observed.setdefault(day + timedelta(days=1), f"{name} (observed)")

    for year in range(first_year, last_year + 1):
        add(date(year, 1, 1), "New Year's Day", True)
        add(nth_weekday(year, 1, 0, 3), "Martin Luther King Jr. Day")
        add(nth_weekday(year, 2, 0, 3), "Presidents' Day")
        add(easter(year) - timedelta(days=2), "Good Friday")
        add(nth_weekday(year, 5, 0, -1), "Memorial Day")
        if year >= 2022:
            add(date(year, 6, 19), "Juneteenth", True)
        add(date(year, 7, 4), "Independence Day", True)
        add(nth_weekday(year, 9, 0, 1), "Labor Day")
        thanksgiving = nth_weekday(year, 11, 3, 4)
        add(thanksgiving, "Thanksgiving")
        add(thanksgiving + timedelta(days=1), "Day after Thanksgiving")
        add(date(year, 12, 24), "Christmas Eve", True)
        add(date(year, 12, 25), "Christmas Day", True)
        add(date(year, 12, 31), "New Year's Eve", True)
    found = {**{d: n for d, n in observed.items()}, **nominal}  # a real date beats an observed one
    return [Candidate(d, n) for d, n in sorted(found.items())]


def _utc_minute(day: date, clock: time, days: int = 0) -> int:
    local = datetime.combine(day + timedelta(days=days), clock, tzinfo=NY)
    return int((local.astimezone(UTC).replace(tzinfo=None) - EPOCH).total_seconds() // 60)


def _ny_clock(minute: int) -> str:
    local = (EPOCH + timedelta(minutes=minute)).replace(tzinfo=UTC).astimezone(NY)
    return local.strftime("%H:%M")


def classify(present: np.ndarray, day: date, market: dict) -> tuple[str, dict]:
    """("closed" | "early_close" | reason of rejection, details) for one candidate New York date.

    ``present``: sorted unique UTC minutes with a real bar."""
    a, b = _utc_minute(day, time(0)), _utc_minute(day, time(0), 1)
    grid = it.OpenMinutes(a, b, market)
    scheduled = np.flatnonzero(grid.mask[a - grid.base : b - grid.base]) + a
    if not len(scheduled):
        return "rejected: no scheduled open minutes (a weekend date)", {}
    has_bar = np.isin(scheduled, present[(present >= a) & (present < b)])
    absent = ~has_bar
    # longest run of absent scheduled minutes, in the order of the scheduled minutes
    edges = np.diff(np.concatenate([[0], absent.view(np.int8), [0]]))
    starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    if not len(starts):
        return "rejected: not confirmed by data (bars all day)", {}
    k = int(np.argmax(stops - starts))
    first, last = int(scheduled[starts[k]]), int(scheduled[stops[k] - 1]) + 1
    brk = _utc_minute(day, time(market["schedule_break_start_hour"]))
    length = int(stops[k] - starts[k])
    detail = {"from": _ny_clock(first), "to": "24:00" if last == b else _ny_clock(last)}
    if length < MIN_RUN or last < brk - BREAK_TOLERANCE:
        return "rejected: not confirmed by data (no closure reaching the daily break)", detail
    if first <= int(scheduled[0]) + START_TOLERANCE:
        return "closed", detail
    return "early_close", detail


def detect(present: np.ndarray, market: dict, last_day: date) -> tuple[list[dict], dict]:
    """The confirmed entries and the counts of what was rejected and why."""
    entries, rejected = [], {}
    for c in candidates(FIRST_DATE.year, last_day.year):
        if c.day < FIRST_DATE or c.day > last_day:
            continue
        kind, detail = classify(present, c.day, market)
        if kind in ("closed", "early_close"):
            entries.append({"date": c.day.isoformat(), "name": c.name, "type": kind, **detail})
        else:
            rejected.setdefault(kind, []).append(c.day.isoformat())
    return entries, rejected


def closed_minutes(base: int, n: int, holidays: tuple) -> np.ndarray:
    """A boolean per minute of the grid [base, base + n): the minutes a confirmed holiday closure
    or early close covers (only the scheduled-open ones matter to the caller)."""
    out = np.zeros(n, dtype=bool)
    for h in holidays:
        day = date.fromisoformat(h["date"])
        hh, mm = map(int, h["from"].split(":"))
        a = _utc_minute(day, time(hh, mm))
        eh, em = map(int, h["to"].split(":"))
        b = _utc_minute(day, time(0), 1) if eh == 24 else _utc_minute(day, time(eh, em))
        lo, hi = max(a - base, 0), min(b - base, n)
        if hi > lo:
            out[lo:hi] = True
    return out


def render(entries: list[dict], rejected: dict, config: ModelConfig, last_day: date) -> str:
    lines = [
        "# Market holiday closures and early closes of gold (ml side only; step 4b).",
        "# Generated by `python -m ml.data.holidays` from the PRESENCE of bars in the export",
        "# (timestamps only; no price). A date is listed only if it is on the candidate list of",
        "# ml/data/holidays.py AND the data shows a closure reaching the daily break on that New",
        "# York date. Times are New York local; `to` is exclusive. For features these minutes are",
        "# closed market like the weekend; for labels a window crossing them stays excluded.",
        f"# Checked from {FIRST_DATE.isoformat()} to {last_day.isoformat()}.",
        f"# Accepted {len(entries)}; rejected "
        + ", ".join(f"{len(v)} ({k.removeprefix('rejected: ')})" for k, v in rejected.items())
        + ".",
        "",
    ]
    for e in entries:
        lines += [
            "[[holiday]]",
            f'date = "{e["date"]}"',
            f'name = "{e["name"]}"',
            f'type = "{e["type"]}"',
            f'from = "{e["from"]}"',
            f'to = "{e["to"]}"',
            "",
        ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    from ml.data import bars as bars_mod
    from ml.data.build import find_export

    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--private-dir", default=os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"))
    parser.add_argument("--out", default=str(HOLIDAYS_PATH))
    args = parser.parse_args(argv)
    if not args.private_dir:
        print("Set TRADER_ANALYSIS_PRIVATE_DIR (or --private-dir).", file=sys.stderr)
        return 2
    config = load_model_config()
    export = find_export(Path(args.private_dir), config.market["file_pattern"])
    raw = bars_mod.read_export(export, config)
    bars = bars_mod.build_bars(raw, config)
    real = (bars.flags & it.F_SUMMARY) == 0  # a summary bar is no bar
    present = np.unique(bars.ts_utc[real])  # the ONLY thing used from the export: timestamps
    del raw, bars
    last_day = (EPOCH + timedelta(minutes=int(present[-1]))).date() - timedelta(days=1)
    entries, rejected = detect(present, config.market, last_day)
    Path(args.out).write_text(render(entries, rejected, config, last_day), encoding="utf-8")
    print(f"accepted {len(entries)}; rejected " + str({k: len(v) for k, v in rejected.items()}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
