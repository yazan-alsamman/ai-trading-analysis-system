"""Public candles for the training images, downloaded from Dukascopy's datafeed (no licensed data).

    python -m chartvision.dukascopy --out build/candles --years 2012-2023

Writes ``<SYMBOL>_<tf>.csv`` (ts_utc,open,high,low,close; bid, UTC) for 1h, 4h and D1 from the
monthly hour files, and 5m and 15m from M1 day files of two random 6-week blocks a year
(seeded). Without hour files, 1h and 4h come from the M1 blocks too and D1 is left out. Bars with zero volume (market
closed) are dropped. Nothing on or after the lockbox start is requested, and by default nothing
after 2023 (the test period is not downloaded until the registration says so).

Same format as ai-service's ``app/data/dukascopy.py``: LZMA files of 24-byte big-endian records
(seconds from the file's start, open, close, low, high as integers x PRICE_SCALE, volume float).
"""

from __future__ import annotations

import argparse
import lzma
import random
import struct
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np

from chartvision.data import LOCKBOX_UTC

BASE = "https://datafeed.dukascopy.com/datafeed/{symbol}/{y}/{m:02d}/"
HOUR = BASE + "BID_candles_hour_1.bi5"  # one file a month, month index from 0
MIN1 = BASE + "{d:02d}/BID_candles_min_1.bi5"  # one file a day
SYMBOLS = ("XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD")
SCALE = {"XAUUSD": 1e3, "USDJPY": 1e3}
REC = struct.Struct(">5if")


def decode(raw: bytes, start: datetime, scale: float) -> list[tuple]:
    """(ts, open, high, low, close) for each record with volume > 0."""
    if not raw:
        return []
    data = lzma.decompress(raw)
    out = []
    for sec, o, c, lo, hi, vol in REC.iter_unpack(data):
        if vol > 0:
            ts = start + timedelta(seconds=sec)
            out.append((ts, o / scale, hi / scale, lo / scale, c / scale))
    return out


HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)", "Accept": "*/*"}
FAILED: list[str] = []  # urls that kept failing (not 404): reported at the end


def fetch(url: str, tries: int = 8) -> bytes:
    """The file, b"" when Dukascopy has none (404) or it kept failing (kept in FAILED)."""
    err = ""
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b""
            err = f"HTTP {e.code}"
        except OSError as e:
            err = type(e).__name__
        time.sleep(min(60.0, 2.0 * 2**k) * (0.5 + random.random()))  # 503s: back off
    FAILED.append(f"{url} ({err})")
    return b""


def resample(rows: list[tuple], hours: int | None, minutes: int | None = None) -> list[tuple]:
    """Buckets on UTC: ``hours`` (4 for 4h, 24 for D1) or ``minutes`` (5, 15)."""
    out: dict[datetime, list] = {}
    for ts, o, h, lo, c in rows:
        if minutes:
            key = ts.replace(minute=ts.minute - ts.minute % minutes, second=0)
        else:
            key = ts.replace(hour=ts.hour - ts.hour % hours, minute=0, second=0)
        b = out.get(key)
        if b is None:
            out[key] = [key, o, h, lo, c]
        else:
            b[2], b[3], b[4] = max(b[2], h), min(b[3], lo), c
    return [tuple(v) for _, v in sorted(out.items())]


def write(path: Path, rows: list[tuple]) -> None:
    rows = [r for r in rows if r[0] < LOCKBOX_UTC]
    with open(path, "w") as f:
        f.write("ts_utc,open,high,low,close\n")
        f.writelines(f"{ts:%Y-%m-%dT%H:%M:%SZ},{o},{h},{lo},{c}\n" for ts, o, h, lo, c in rows)


def weeks(years: range, per_year: int, rng: np.random.Generator, length: int = 1) -> list[date]:
    """Weekdays of ``per_year`` random blocks of ``length`` consecutive weeks in each year."""
    days: list[date] = []
    for y in years:
        first = date(y, 1, 1) + timedelta(days=(7 - date(y, 1, 1).weekday()) % 7)
        starts = 52 - length
        for m in sorted(rng.choice(starts, size=per_year, replace=False)):
            monday = first + timedelta(weeks=int(m))
            days += [monday + timedelta(weeks=w, days=i) for w in range(length) for i in range(5)]
    return days


def run(
    out: Path, symbols, years: range, per_year: int, seed: int, length: int = 6, workers: int = 6
) -> dict:
    if datetime(years.stop, 1, 1, tzinfo=UTC) > LOCKBOX_UTC + timedelta(days=1):
        raise SystemExit("years reach the lockbox (2026-01-10): stop at 2025")
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    counts = {}
    with ThreadPoolExecutor(workers) as pool:
        for sym in symbols:
            scale = SCALE.get(sym, 1e5)
            months = [(y, m) for y in years for m in range(12)]
            raws = pool.map(
                lambda ym, sym=sym: fetch(HOUR.format(symbol=sym, y=ym[0], m=ym[1])), months
            )
            hours = []
            for (y, m), raw in zip(months, raws, strict=True):
                hours += decode(raw, datetime(y, m + 1, 1, tzinfo=UTC), scale)
            days = weeks(years, per_year, rng, length)
            raws = pool.map(
                lambda d, sym=sym: fetch(MIN1.format(symbol=sym, y=d.year, m=d.month - 1, d=d.day)),
                days,
            )
            mins = []
            for d, raw in zip(days, raws, strict=True):
                mins += decode(raw, datetime(d.year, d.month, d.day, tzinfo=UTC), scale)
            has_hour_files = bool(hours)
            if not has_hour_files:  # no hour files: 1h and 4h from the M1 blocks, no D1
                print(f"{sym}: no hour files, 1h and 4h built from M1, no D1", flush=True)
                hours = resample(mins, 1)
            frames = {
                "1h": hours,
                "4h": resample(hours, 4),
                "D1": resample(hours, 24) if has_hour_files else [],
                "5m": resample(mins, None, 5),
                "15m": resample(mins, None, 15),
            }
            for tf, rows in frames.items():
                write(out / f"{sym}_{tf}.csv", rows)
            counts[sym] = {tf: len(rows) for tf, rows in frames.items()}
            print(sym, counts[sym], flush=True)
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--symbols", nargs="*", default=list(SYMBOLS))
    ap.add_argument("--years", default="2012-2023", help="first-last, inclusive")
    ap.add_argument("--blocks-per-year", type=int, default=2, help="M1 blocks a year")
    ap.add_argument("--block-weeks", type=int, default=6, help="weeks in an M1 block")
    ap.add_argument("--seed", type=int, default=20261203)
    args = ap.parse_args(argv)
    a, b = (int(v) for v in args.years.split("-"))
    counts = run(
        args.out, args.symbols, range(a, b + 1), args.blocks_per_year, args.seed, args.block_weeks
    )
    if FAILED:
        print(f"{len(FAILED)} files failed, e.g. {FAILED[0]}", file=sys.stderr)
    if not any(sum(c.values()) for c in counts.values()):
        print("nothing downloaded", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
