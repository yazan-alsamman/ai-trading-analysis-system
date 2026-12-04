"""Dukascopy M1 sample for the P1 cross-check (bid candles, UTC).

    python -m app dukascopy download              # the sample below, every instrument in the store
    python -m app dukascopy download --symbol XAUUSD
    python -m app dukascopy export --symbol XAUUSD    # full history, MT5-style export (paper 1)

``export`` rebuilds the research data from this free source for replication (paper 1): every day
from the instrument's first study year to the day before the lockbox start, bid and ask M1
candles, written as one MT5 "Export Bars" file on the server clock (``Europe/Athens``) with the
spread in points from ask minus bid at the close. Minutes without volume (closed market) are left
out, as MT5 does. The file then goes through the normal importer:

    python -m app import --raw-dir data/dukascopy/export --out data/dukascopy_store

A rerun on it is a robustness look that decides nothing: its quotes and spreads are not the
broker's (INZO) used in the study.

The sample was fixed before any file was looked at: for every year of each instrument's FxPro
history up to 2025, the first full Monday-Friday week of February, May, August and November, plus
the two days of the longest FxPro holes (2024-07-02 and 2025-07-02). No date on or after the
lockbox start is ever requested.

Files come from Dukascopy's public datafeed, one per day:
``https://datafeed.dukascopy.com/datafeed/<SYMBOL>/<YYYY>/<MM-1>/<DD>/BID_candles_min_1.bi5``,
LZMA-compressed records of 24 bytes (big-endian): seconds since 00:00 UTC, open, close, low, high
(integers, price × ``PRICE_SCALE``) and volume (float). They are cached as downloaded under
``data/dukascopy/<SYMBOL>/`` (untracked) and only decoded with the standard library."""

from __future__ import annotations

import argparse
import http.client
import lzma
import struct
import sys
import time
import urllib.parse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from app.config import instruments, splits
from app.data.importer import DEFAULT_OUT as STORE

CACHE = Path(__file__).resolve().parents[2] / "data" / "dukascopy"
URL = (
    "https://datafeed.dukascopy.com/datafeed/{symbol}/{y}/{m:02d}/{d:02d}/{side}_candles_min_1.bi5"
)
EXPORT_DIR = CACHE / "export"
SERVER_TZ = "Europe/Athens"
# First study year per instrument (paper 1: gold from 2012, AUDUSD from 2018, the others from 2016)
FIRST_YEAR = {
    "XAUUSD": 2012,
    "AUDUSD": 2018,
    "EURUSD": 2016,
    "GBPUSD": 2016,
    "USDCAD": 2016,
    "USDJPY": 2016,
}
# others 1e5; the last two are the discovery round's F1 drivers
PRICE_SCALE = {"XAUUSD": 1e3, "USDJPY": 1e3, "DOLLARIDXUSD": 1e3, "USTBONDTRUSD": 1e3}
SAMPLE_MONTHS = (2, 5, 8, 11)
EXTRA_DAYS = (date(2024, 7, 2), date(2025, 7, 2))
LAST_YEAR = 2025
REQUESTS_PER_SECOND = 4
RECORD = struct.Struct(">5if")


class LockboxError(RuntimeError):
    """A request would fetch data from the lockbox period."""


def first_full_week(year: int, month: int) -> list[date]:
    d = date(year, month, 1)
    while d.weekday() != 0:  # Monday
        d += timedelta(days=1)
    return [d + timedelta(days=k) for k in range(5)]


def sample_days(first_year: int) -> list[date]:
    days = [
        d
        for y in range(first_year, LAST_YEAR + 1)
        for m in SAMPLE_MONTHS
        for d in first_full_week(y, m)
    ]
    days += [d for d in EXTRA_DAYS if d.year >= first_year]
    return sorted(set(days))


def url(symbol: str, day: date, side: str = "BID") -> str:
    if day >= splits().lockbox_start:
        raise LockboxError(f"{day} is in the lockbox period; it is never downloaded")
    return URL.format(symbol=symbol, y=day.year, m=day.month - 1, d=day.day, side=side)


def decode(raw: bytes, symbol: str, day: date) -> pd.DataFrame:
    """One day's M1 bid bars (UTC open time) from a .bi5 file; empty for a day without data."""
    cols = ["ts_utc", "open", "high", "low", "close", "volume"]
    if not raw:
        return pd.DataFrame({c: [] for c in cols})
    data = lzma.decompress(raw)
    if len(data) % RECORD.size:
        raise ValueError(f"{symbol} {day}: {len(data)} bytes is not a whole number of records")
    rec = np.array(list(RECORD.iter_unpack(data)), dtype="float64").reshape(-1, 6)
    scale = PRICE_SCALE.get(symbol, 1e5)
    start = pd.Timestamp(day, tz="UTC")
    return pd.DataFrame(
        {
            "ts_utc": (start + pd.to_timedelta(rec[:, 0], unit="s")).as_unit("ns"),
            "open": rec[:, 1] / scale,
            "close": rec[:, 2] / scale,
            "low": rec[:, 3] / scale,
            "high": rec[:, 4] / scale,
            "volume": rec[:, 5],
        }
    )[cols]


class _Client:
    """One kept-alive HTTPS connection: the TLS handshake can take ~20 s on some networks, a
    request on an open connection well under a second. Reconnects after any error."""

    def __init__(self) -> None:
        self.conn: http.client.HTTPSConnection | None = None

    def get(self, address: str, attempts: int = 6) -> bytes:
        parts = urllib.parse.urlsplit(address)
        for k in range(attempts):
            try:
                if self.conn is None:
                    self.conn = http.client.HTTPSConnection(parts.netloc, timeout=60)
                self.conn.request(
                    "GET", parts.path, headers={"User-Agent": "ai-service-research/1"}
                )
                resp = self.conn.getresponse()
                body = resp.read()
                if resp.status == 404:
                    return b""
                if resp.status == 200:
                    return body
                raise OSError(f"HTTP {resp.status} for {address}")
            except (OSError, http.client.HTTPException):
                if self.conn is not None:
                    self.conn.close()
                self.conn = None
                if k == attempts - 1:
                    raise
                time.sleep(2 * (k + 1))
        return b""


_client = _Client()


def _get(address: str) -> bytes:
    return _client.get(address)


def path(symbol: str, day: date, cache: Path = CACHE, side: str = "BID") -> Path:
    suffix = "" if side == "BID" else f".{side.lower()}"
    return cache / symbol / f"{day.isoformat()}{suffix}.bi5"


def _bar(symbol: str, done: int, total: int, width: int = 30) -> str:
    filled = width * done // total if total else width
    return f"{symbol}  [{'#' * filled}{'.' * (width - filled)}] {done:4d}/{total}"


def download(symbol: str, days: list[date], cache: Path = CACHE, side: str = "BID") -> dict:
    fetched = cached = 0
    for n, day in enumerate(days, 1):
        target = path(symbol, day, cache, side)
        if target.exists():
            cached += 1
        else:
            raw = _get(url(symbol, day, side))
            decode(raw, symbol, day)  # refuse a file that does not decode before keeping it
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(raw)
            tmp.replace(target)
            fetched += 1
            time.sleep(1 / REQUESTS_PER_SECOND)
        if n % 20 == 0 or n == len(days):
            print(_bar(symbol, n, len(days)), flush=True)
    return {"days": len(days), "fetched": fetched, "cached": cached}


def load(symbol: str, days: list[date], cache: Path = CACHE) -> pd.DataFrame:
    frames = [
        decode(path(symbol, d, cache).read_bytes(), symbol, d)
        for d in days
        if path(symbol, d, cache).exists()
    ]
    return pd.concat(frames, ignore_index=True) if frames else decode(b"", symbol, days[0])


def all_days(first_year: int) -> list[date]:
    """Every calendar day from 1 January of ``first_year`` to the day before the lockbox start."""
    d, end = date(first_year, 1, 1), splits().lockbox_start
    return [d + timedelta(days=k) for k in range((end - d).days)]


def mt5_frame(bid: pd.DataFrame, ask: pd.DataFrame, point: float, decimals: int) -> pd.DataFrame:
    """Bid M1 bars as MT5 "Export Bars" columns on the server clock, spread in points from the ask
    close. Minutes without volume and bars whose server date is in the lockbox are dropped."""
    bars = bid[bid["volume"] > 0].merge(
        ask[["ts_utc", "close"]].rename(columns={"close": "ask_close"}), on="ts_utc", how="left"
    )
    server = bars["ts_utc"].dt.tz_convert(SERVER_TZ).dt.tz_localize(None)
    keep = server.dt.date < splits().lockbox_start
    bars, server = bars[keep], server[keep]
    spread = ((bars["ask_close"] - bars["close"]) / point).round()
    return pd.DataFrame(
        {
            "<DATE>": server.dt.strftime("%Y.%m.%d"),
            "<TIME>": server.dt.strftime("%H:%M:%S"),
            "<OPEN>": bars["open"].round(decimals),
            "<HIGH>": bars["high"].round(decimals),
            "<LOW>": bars["low"].round(decimals),
            "<CLOSE>": bars["close"].round(decimals),
            "<TICKVOL>": 0,
            "<VOL>": 0,
            "<SPREAD>": spread.fillna(0).clip(lower=0).astype("int64"),
        }
    )


def export(symbol: str, first_year: int, cache: Path = CACHE, out: Path = EXPORT_DIR) -> Path:
    """Download bid and ask for every day, then write one MT5-style M1 export and a manifest with
    the SHA-256 of every downloaded file."""
    import hashlib
    import json

    spec = instruments()[symbol]
    days = all_days(first_year)
    for side in ("BID", "ASK"):
        print(f"{symbol} {side}: {download(symbol, days, cache, side)}", flush=True)
    frames = []
    for d in days:
        b, a = path(symbol, d, cache, "BID"), path(symbol, d, cache, "ASK")
        if b.exists() and a.exists():
            frames.append(
                mt5_frame(
                    decode(b.read_bytes(), symbol, d),
                    decode(a.read_bytes(), symbol, d),
                    spec.point,
                    spec.price_decimals,
                )
            )
    df = pd.concat(frames, ignore_index=True)
    first = pd.Timestamp(f"{df['<DATE>'].iloc[0]} {df['<TIME>'].iloc[0]}")
    last = pd.Timestamp(f"{df['<DATE>'].iloc[-1]} {df['<TIME>'].iloc[-1]}")
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{symbol}_M1_{first:%Y%m%d%H%M}_{last:%Y%m%d%H%M}.csv"
    df.to_csv(target, sep="\t", index=False, lineterminator="\n")
    files = [
        p for d in days for side in ("BID", "ASK") if (p := path(symbol, d, cache, side)).exists()
    ]
    manifest = {
        "symbol": symbol,
        "source": "Dukascopy public datafeed, BID and ASK M1 candles",
        "days": [str(days[0]), str(days[-1])],
        "bars": len(df),
        "export": target.name,
        "export_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (out / f"{symbol}_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return target


def store_first_year(symbol: str, store: Path = STORE) -> int:
    ts = pd.read_parquet(store / symbol / "m1.parquet", columns=["ts_utc"])["ts_utc"]
    return int(ts.iloc[0].year)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="command", required=True)
    d = sub.add_parser("download", help="fetch the cross-check sample")
    d.add_argument("--symbol", action="append")
    d.add_argument("--store", type=Path, default=STORE)
    d.add_argument("--cache", type=Path, default=CACHE)
    e = sub.add_parser("export", help="full history as an MT5-style export (paper 1 replication)")
    e.add_argument("--symbol", action="append")
    e.add_argument("--cache", type=Path, default=CACHE)
    e.add_argument("--out", type=Path, default=EXPORT_DIR)
    c = sub.add_parser("compare", help="FxPro vs Dukascopy report")
    c.add_argument("--symbol", action="append")
    c.add_argument("--store", type=Path, default=STORE)
    c.add_argument("--cache", type=Path, default=CACHE)
    args = ap.parse_args(argv)
    if args.command == "export":
        for symbol in args.symbol or sorted(FIRST_YEAR):
            print(export(symbol, FIRST_YEAR[symbol], args.cache, args.out), flush=True)
        return 0
    symbols = args.symbol or sorted(
        p.parent.name for p in args.store.glob("*/import.json") if p.parent.name in instruments()
    )
    if args.command == "download":
        for symbol in symbols:
            r = download(symbol, sample_days(store_first_year(symbol, args.store)), args.cache)
            print(f"{symbol}: {r}", flush=True)
        return 0
    from app.data.crosscheck import main as compare

    return compare(symbols, args.store, args.cache)


if __name__ == "__main__":
    sys.exit(main())
