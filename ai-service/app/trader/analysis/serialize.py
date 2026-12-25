"""Objects to plain JSON values. Deterministic: dicts keep their insertion order, sets are
sorted, times are ISO text."""

from dataclasses import fields, is_dataclass
from datetime import date, datetime
from enum import Enum


def utc_text(when: datetime | None) -> str | None:
    """A naive UTC datetime as ISO text with a Z."""
    return None if when is None else when.isoformat() + "Z"


def plain(value):
    if isinstance(value, Enum):  # before int: Level and Severity are IntEnums
        return value.name
    if value is None or isinstance(value, bool | int | float | str):
        return value
    if isinstance(value, datetime | date):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _keyed(f.name, getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, dict):
        return {str(k): _keyed(str(k), v) for k, v in value.items()}
    if isinstance(value, set | frozenset):
        return [plain(v) for v in sorted(value, key=str)]
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    raise TypeError(f"cannot serialise {type(value).__name__}")


def _keyed(key: str, value):
    """A field named ``..._utc`` holds UTC: its text gets the Z."""
    if key.endswith("_utc") and isinstance(value, datetime):
        return utc_text(value)
    return plain(value)
