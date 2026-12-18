"""Helpers for the ml/ tests: small synthetic M1 exports and bar sets."""

from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from ml.config import load_model_config

NY, ATHENS, UTC = ZoneInfo("America/New_York"), ZoneInfo("Europe/Athens"), ZoneInfo("UTC")
EPOCH = datetime(1970, 1, 1)
HEADER = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>"
CONFIG = load_model_config()


def minutes(when: datetime) -> int:
    return int((when - EPOCH).total_seconds() // 60)


def ny_to_utc(day: date, hour: int, minute: int = 0) -> datetime:
    local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=NY)
    return local.astimezone(UTC).replace(tzinfo=None)


def server_text(utc: datetime) -> tuple[str, str]:
    """The export's DATE and TIME for a UTC moment: Athens wall-clock time."""
    local = utc.replace(tzinfo=UTC).astimezone(ATHENS)
    return local.strftime("%Y.%m.%d"), local.strftime("%H:%M:%S")


def row(utc: datetime, price=1900.0, tick=10, vol=2500, spread=20, **over) -> str:
    day, clock = server_text(utc)
    o = over.get("o", price)
    h = over.get("h", price + 0.2)
    lo = over.get("lo", price - 0.2)
    c = over.get("c", price + 0.1)
    return f"{day}\t{clock}\t{o:.2f}\t{h:.2f}\t{lo:.2f}\t{c:.2f}\t{tick}\t{vol}\t{spread}"


def break_edges(first: date, last: date) -> list[datetime]:
    """Bars (UTC) around the daily break and the weekend: 16:30-16:59 and 18:00-18:04 New York
    each trading day, which is all the clock measurement needs."""
    out, day = [], first
    while day <= last:
        weekday = day.weekday()
        if weekday in (0, 1, 2, 3, 4):
            out += [ny_to_utc(day, 16, m) for m in range(30, 60)]
        if weekday in (0, 1, 2, 3, 6):
            out += [ny_to_utc(day, 18, m) for m in range(5)]
        day += timedelta(days=1)
    return sorted(out)


def write_export(path: Path, rows: list[str], header: str = HEADER) -> Path:
    path.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return path


def raw_arrays(server_minutes, **columns) -> dict[str, np.ndarray]:
    """What ``read_export`` returns, built by hand (server times are minutes since 1970)."""
    n = len(server_minutes)
    base = {
        "server_min": np.asarray(server_minutes, dtype=np.int64),
        "open": np.full(n, 1900.0),
        "high": np.full(n, 1900.2),
        "low": np.full(n, 1899.8),
        "close": np.full(n, 1900.1),
        "tick": np.full(n, 10, dtype=np.int64),
        "vol": np.full(n, 2500, dtype=np.int64),
        "spread": np.full(n, 20, dtype=np.int64),
        "dropped": np.array([0]),
    }
    for key, value in columns.items():
        base[key] = np.asarray(value)
    return base


def server_minute(year, month, day, hour, minute) -> int:
    return minutes(datetime(year, month, day, hour, minute))


# --- synthetic bars with known answers (labels) --------------------------------------------
def open_minutes(start: datetime, end: datetime) -> np.ndarray:
    """The UTC minutes in [start, end) that the gold schedule says are open."""
    from ml.data import integrity as it

    a, b = minutes(start), minutes(end)
    grid = it.OpenMinutes(a, b, CONFIG.market)
    every = np.arange(a, b, dtype=np.int64)
    return every[grid.mask[every - grid.base]]


def flat_table(times: np.ndarray, price=1900.0, half=0.5, spread_points=0, edits=None, flags=None):
    """Bars at ``times`` (UTC minutes), each with range ``2 * half`` around a flat ``price``, so
    the true range, and the ATR, is exactly ``2 * half``. ``edits``: {minute: {"h": .., "l": ..,
    "c": .., "o": .., "sp": ..}}; ``flags``: {minute: flag bits}. A summary-flagged bar has no
    prices, as in the dataset."""
    from ml.data import bars as bars_mod
    from ml.data import integrity as it

    n = len(times)
    o = np.full(n, price)
    h = np.full(n, price + half)
    lo = np.full(n, price - half)
    c = np.full(n, price)
    sp = np.full(n, spread_points, dtype=np.int64)
    fl = np.zeros(n, dtype=np.uint8)
    where = {int(m): i for i, m in enumerate(times)}
    for minute, e in (edits or {}).items():
        i = where[int(minute)]
        o[i] = e.get("o", o[i])
        h[i] = e.get("h", h[i])
        lo[i] = e.get("l", lo[i])
        c[i] = e.get("c", c[i])
        sp[i] = e.get("sp", sp[i])
    for minute, bits in (flags or {}).items():
        fl[where[int(minute)]] |= bits
    bars = bars_mod.Bars(
        ts_utc=np.asarray(times, dtype=np.int64),
        ts_server=np.asarray(times, dtype=np.int64) + 120,
        open=o, high=h, low=lo, close=c,
        tick_volume=np.full(n, 10), volume=np.full(n, 2500), spread_points=sp,
        flags=fl, clock_table=None,
    )  # fmt: skip
    del it
    return bars_mod.to_table(bars, {"dataset": {"id": "ds-synthetic"}})


# --- features ------------------------------------------------------------------------------
def walk_edits(times: np.ndarray, seed: int = 42, start: float = 1900.0) -> dict:
    """A random walk with a range on every bar: {minute: {o, h, l, c, sp}}, one entry per time
    (the same minute always gets the same bar, whatever other minutes are asked for)."""
    rng = np.random.default_rng(seed)
    n = int(times[-1] - times[0] + 1)
    steps = rng.normal(0, 0.4, n)
    close = start + np.cumsum(steps)
    spread = np.abs(rng.normal(0.5, 0.3, n))
    out = {}
    for m in times:
        i = int(m - times[0])
        o = close[i - 1] if i else start
        out[int(m)] = {
            "o": o, "c": close[i], "h": max(o, close[i]) + spread[i],
            "l": min(o, close[i]) - spread[i], "sp": int(spread[i] * 100),
        }  # fmt: skip
    return out


def walk_table(times: np.ndarray, edits: dict, upto: int | None = None, since: int | None = None):
    """The walk's bars at ``times`` with minutes < ``upto`` (truncation) and >= ``since``."""
    keep = times
    if upto is not None:
        keep = keep[keep < upto]
    if since is not None:
        keep = keep[keep >= since]
    return flat_table(keep, edits={int(m): edits[int(m)] for m in keep})


_CALENDAR = {}


def calendar_index():
    if "index" not in _CALENDAR:
        from app.news import load_calendar
        from ml.features.calendar_features import CalendarIndex

        _CALENDAR["index"] = CalendarIndex(
            load_calendar(version=CONFIG.features["calendar_version"]),
            CONFIG.features["calendar_cap_minutes"],
        )
    return _CALENDAR["index"]


def feature_context(table):
    from ml.features import compute
    from ml.labels.series import Series

    return compute.Context(Series.from_table(table, CONFIG), CONFIG, calendar_index())
