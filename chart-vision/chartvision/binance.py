"""Public candles from Binance's data archive (data.binance.vision), a fallback when Dukascopy is down.

    python -m chartvision.binance --out build/candles --years 2018-2023

Writes ``<SYMBOL>_<tf>.csv`` (ts_utc,open,high,low,close) for 5m, 15m, 1h, 4h and D1 from the
monthly kline zips. PAXGUSDT follows the gold price (one token = one troy ounce, listed 2020); the
others are crypto pairs, which the detector only uses for chart shapes. Same lockbox rule as
everywhere: nothing after 2025, nothing on or after 2026-01-09 22:00 UTC is written.
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from chartvision.data import LOCKBOX_UTC
from chartvision.dukascopy import FAILED, fetch

URL = "https://data.binance.vision/data/spot/monthly/klines/{s}/{i}/{s}-{i}-{y}-{m:02d}.zip"
SYMBOLS = ("PAXGUSDT", "BTCUSDT", "ETHUSDT", "BNBUSDT")
INTERVALS = {"5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h", "D1": "1d"}


def parse(raw: bytes) -> list[tuple]:
    """(ts, open, high, low, close) from one monthly zip; open time in ms (us from 2025)."""
    if not raw:
        return []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        text = z.read(z.namelist()[0]).decode()
    rows = []
    for r in csv.reader(io.StringIO(text)):
        if not r or not r[0].isdigit():
            continue  # a header line
        t = int(r[0])
        t = t / 1e6 if t > 1e14 else t / 1e3
        rows.append((datetime.fromtimestamp(t, tz=UTC), *(float(v) for v in r[1:5])))
    return rows


def run(out: Path, symbols, years: range, workers: int = 6) -> dict:
    if datetime(years.stop, 1, 1, tzinfo=UTC) > LOCKBOX_UTC + timedelta(days=1):
        raise SystemExit("years reach the lockbox (2026-01-10): stop at 2025")
    out.mkdir(parents=True, exist_ok=True)
    counts: dict = {}
    with ThreadPoolExecutor(workers) as pool:
        for sym in symbols:
            counts[sym] = {}
            for tf, iv in INTERVALS.items():
                months = [(y, m) for y in years for m in range(1, 13)]
                raws = pool.map(
                    lambda ym, s=sym, i=iv: fetch(URL.format(s=s, i=i, y=ym[0], m=ym[1])), months
                )
                rows = sorted(r for raw in raws for r in parse(raw) if r[0] < LOCKBOX_UTC)
                with open(out / f"{sym}_{tf}.csv", "w") as f:
                    f.write("ts_utc,open,high,low,close\n")
                    f.writelines(
                        f"{ts:%Y-%m-%dT%H:%M:%SZ},{o},{h},{lo},{c}\n" for ts, o, h, lo, c in rows
                    )
                counts[sym][tf] = len(rows)
            print(sym, counts[sym], flush=True)
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--symbols", nargs="*", default=list(SYMBOLS))
    ap.add_argument("--years", default="2018-2023", help="first-last, inclusive")
    args = ap.parse_args(argv)
    a, b = (int(v) for v in args.years.split("-"))
    counts = run(args.out, args.symbols, range(a, b + 1))
    if FAILED:
        print(f"{len(FAILED)} files failed, e.g. {FAILED[0]}", file=sys.stderr)
    if not any(sum(c.values()) for c in counts.values()):
        print("nothing downloaded", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
