"""Sessions (Asia, London, New York), the running session's range against its typical range,
and the weekly open. Everything for minute ``t`` comes from minutes before ``t``.

A session instance is one local day of one session: it opens at its local open time in its own
IANA zone (so daylight saving moves it in UTC) and runs ``hours``. The session of a minute is the
most recently opened instance still running ("off" if none).
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from ml.config import ModelConfig
from ml.features.spec import SESSION_NAMES
from ml.labels.series import Series

UTC = ZoneInfo("UTC")
EPOCH = datetime(1970, 1, 1)


@dataclass
class Sessions:
    code: np.ndarray  # int8 per minute: the session (0 off)
    since_open: np.ndarray  # minutes since the running instance opened (-1: none)
    open_idx: np.ndarray  # grid index of that instance's open (-1: none)
    range_so_far: np.ndarray  # high-low of the instance over the bars BEFORE this minute
    typical: np.ndarray  # median full range of the same session's previous days (NaN: unknown)


def _instances(config: ModelConfig, base: int, n: int):
    """(code, open minute, end minute) of every instance that can touch the grid."""
    first = (EPOCH + timedelta(minutes=base)).date() - timedelta(days=2)
    last = (EPOCH + timedelta(minutes=base + n)).date() + timedelta(days=2)
    out = []
    for code, name in enumerate(SESSION_NAMES):
        if name == "off":
            continue
        spec = config.sessions[name]
        zone = ZoneInfo(spec["zone"])
        hh, mm = map(int, spec["open"].split(":"))
        day = first
        while day <= last:
            local = datetime.combine(day, time(hh, mm), tzinfo=zone)
            opened = local.astimezone(UTC).replace(tzinfo=None)
            open_min = int((opened - EPOCH).total_seconds() // 60)
            out.append((code, open_min, open_min + spec["hours"] * 60))
            day += timedelta(days=1)
    out.sort(key=lambda x: x[1])
    return out


def compute(s: Series, config: ModelConfig) -> Sessions:
    f = config.features
    n = s.size
    code = np.zeros(n, dtype=np.int8)
    since = np.full(n, -1, dtype=np.int64)
    opened = np.full(n, -1, dtype=np.int64)
    best = np.full(n, -1, dtype=np.int64)  # the open minute of the most recent running instance
    insts = _instances(config, s.base, n)
    for c, a, b in insts:  # sorted by open: later ones overwrite earlier ones
        lo, hi = max(a - s.base, 0), min(b - s.base, n)
        if hi <= lo:
            continue
        code[lo:hi] = c
        best[lo:hi] = a
    running = best >= 0
    since[running] = np.arange(n)[running] + s.base - best[running]
    opened[running] = best[running] - s.base

    range_so_far = np.full(n, np.nan)
    coverage = f["typical_min_coverage"]
    by_code: dict[int, list[tuple[int, float]]] = {1: [], 2: [], 3: []}
    for c, a, b in insts:
        lo, hi = a - s.base, b - s.base
        if hi <= 0 or lo >= n:
            continue
        lo_c, hi_c = max(lo, 0), min(hi, n)
        highs, lows = s.hi[lo_c:hi_c], s.lo[lo_c:hi_c]
        top, bottom = np.fmax.accumulate(highs), np.fmin.accumulate(lows)
        # the range over bars BEFORE minute i: bars lo_c .. i-1
        span = top - bottom
        a_idx = lo_c + 1
        if lo >= 0:
            range_so_far[lo_c] = np.nan  # at its own open nothing has traded yet
        if hi_c > a_idx:
            range_so_far[a_idx:hi_c] = span[: hi_c - a_idx]
        if lo >= 0 and hi <= n:
            n_open = int(s.open_rank[hi] - s.open_rank[lo])
            n_have = n_open - int(s.bad_cum[hi] - s.bad_cum[lo])
            if n_open > 0:
                ok = n_have >= coverage * n_open and np.isfinite(span[-1])
                by_code[c].append((a, float(span[-1]) if ok else np.nan))
    typical = np.full(n, np.nan)
    days = f["typical_session_days"]
    todo = []
    for c, rows in by_code.items():
        rows.sort()
        ranges = np.array([r[1] for r in rows])
        for k, (a, _) in enumerate(rows):
            past = ranges[max(k - days, 0) : k]  # the previous ``days`` instances of the session
            past = past[np.isfinite(past)]
            if len(past) >= f["typical_min_days"]:
                todo.append((a, c, float(np.median(past))))
    for a, c, value in sorted(todo):  # in order of opening, like ``code``: the later one wins
        end = a + config.sessions[SESSION_NAMES[c]]["hours"] * 60
        typical[max(a - s.base, 0) : min(end - s.base, n)] = value
    return Sessions(code, since, opened, range_so_far, typical)


def week_open_index(s: Series) -> np.ndarray:
    """For every minute, the grid index of the latest weekly open at or before it (-1: none in
    the loaded span): the first open minute after a weekend closure."""
    n = s.size
    weekend = np.diff(s.weekend_cum) > 0
    reopen = np.zeros(n, dtype=bool)
    reopen[1:] = weekend[:-1] & ~weekend[1:]
    idx = np.where(reopen, np.arange(n), -1)
    return np.maximum.accumulate(idx)
