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
