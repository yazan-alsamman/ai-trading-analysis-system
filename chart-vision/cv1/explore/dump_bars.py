"""Exploration only (CV1's 90 shots are no longer a test set, Fadi 2026-12-10).

Dumps the last 150 Binance archive bars (high, low, close) of every CV1 shot, so detector changes
can be measured offline where data.binance.vision is not reachable. Standard library only.

    python3 cv1/explore/dump_bars.py OUTDIR   -> OUTDIR/bars150.json.gz
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import sys
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone

UTC = timezone.utc  # noqa: UP017 (runs on older host Pythons)
from pathlib import Path

CV1 = Path(__file__).resolve().parent.parent
URL = "https://data.binance.vision/data/spot/monthly/klines/{s}/{i}/{s}-{i}-{y}-{m:02d}.zip"
IV = {"4h": ("4h", timedelta(hours=4)), "D1": ("1d", timedelta(days=1))}
N = 150


def months(start: datetime, end: datetime):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def bars(symbol: str, tf: str, last: datetime) -> list[list[str]]:
    iv, step = IV[tf]
    rows = []
    for y, m in months(last - step * (N + 20), last):
        raw = urllib.request.urlopen(URL.format(s=symbol, i=iv, y=y, m=m), timeout=60).read()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            text = z.read(z.namelist()[0]).decode()
        for r in csv.reader(io.StringIO(text)):
            if not r[0].isdigit():
                continue
            ts = int(r[0])
            ts = ts // 1000 if ts > 10**14 else ts  # 2025+ archives are in microseconds
            rows.append((datetime.fromtimestamp(ts / 1000, UTC), r[2], r[3], r[4]))
    rows = sorted(r for r in rows if r[0] <= last)
    assert rows[-1][0] == last, (symbol, tf, rows[-1][0], last)
    return [[h, lo, c] for _, h, lo, c in rows[-N:]]


def when(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    items = []
    for name in ("t1_list.csv", "t1b_list.csv"):
        items += list(csv.DictReader((CV1 / name).open()))
    data = {it["id"]: bars(it["symbol"], it["timeframe"], when(it["last_bar_utc"])) for it in items}
    raw = json.dumps(data, separators=(",", ":")).encode()
    (out / "bars150.json.gz").write_bytes(gzip.compress(raw, 9))
    print(len(data), "shots,", len(raw), "bytes raw")


if __name__ == "__main__":
    main()
