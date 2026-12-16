"""Candles for the training images, and the date rules they must keep.

Sources (neither is in git; the repository is public):

- the ai-service research store, ``data/processed/<SYMBOL>/<tf>.parquet``, written by
  ``python -m app import`` through ``HistoryExport``, so it already stops before the lockbox;
- any CSV with ``ts_utc,open,high,low,close`` (UTC open times), e.g. the public Dukascopy
  candles of ``chartvision.dukascopy``.

Whatever the source, no bar on or after ``LOCKBOX_UTC`` is ever used (the lockbox, D23, starts
2026-01-10 on the Europe/Athens server clock, which is 2026-01-09 22:00 UTC). ``load`` refuses
such a file outright instead of cutting it, so a wrong file is noticed and not silently trimmed.

Splits are by the date of a window's last bar. ``test`` is built only when asked for by name:
it is read once, after a registration says how (Fadi's rule).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

LOCKBOX_UTC = datetime(2026, 1, 9, 22, 0, tzinfo=UTC)
SPLITS = {
    "train": (datetime(2012, 1, 1, tzinfo=UTC), datetime(2022, 1, 1, tzinfo=UTC)),
    "val": (datetime(2022, 1, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)),
    "test": (datetime(2024, 1, 1, tzinfo=UTC), LOCKBOX_UTC),
}
TIMEFRAMES = ("5m", "15m", "1h", "4h", "D1")
TF_LABEL = {"5m": "5", "15m": "15", "1h": "1H", "4h": "4H", "D1": "1D"}  # as chart titles show it


MAX_GAP_NS = 5 * 86400 * 10**9  # longer than a weekend plus a holiday


class LockboxError(RuntimeError):
    """The input reaches the sealed lockbox."""


@dataclass
class Candles:
    symbol: str
    timeframe: str
    ts: np.ndarray  # int64 ns, UTC open time
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray

    def __len__(self) -> int:
        return len(self.ts)

    def window(self, end: int, length: int) -> Candles:
        s = slice(end - length, end)
        return Candles(
            self.symbol,
            self.timeframe,
            self.ts[s],
            self.open[s],
            self.high[s],
            self.low[s],
            self.close[s],
        )

    def end_time(self) -> datetime:
        return datetime.fromtimestamp(int(self.ts[-1]) / 1e9, tz=UTC)


def check_lockbox(ts_ns: np.ndarray, name: str) -> None:
    if len(ts_ns) and int(ts_ns.max()) >= int(LOCKBOX_UTC.timestamp() * 1e9):
        raise LockboxError(f"{name} has bars on or after {LOCKBOX_UTC:%Y-%m-%d %H:%M} UTC")


def from_frame(df, symbol: str, timeframe: str, name: str = "frame") -> Candles:
    """A pandas frame with ts_utc, open, high, low, close."""
    import pandas as pd

    ts = pd.to_datetime(df["ts_utc"], utc=True).dt.as_unit("ns").astype("int64").to_numpy()
    check_lockbox(ts, name)
    order = np.argsort(ts, kind="stable")
    cols = {c: df[c].to_numpy(dtype="float64")[order] for c in ("open", "high", "low", "close")}
    return Candles(symbol, timeframe, ts[order], **cols)


def load(path: Path, symbol: str, timeframe: str) -> Candles:
    import pandas as pd

    path = Path(path)
    if path.suffix == ".parquet":
        df = pd.read_parquet(path, columns=["ts_utc", "open", "high", "low", "close"])
    else:
        df = pd.read_csv(path, usecols=["ts_utc", "open", "high", "low", "close"])
    return from_frame(df, symbol, timeframe, path.name)


def split_of(end: datetime) -> str | None:
    for name, (a, b) in SPLITS.items():
        if a <= end < b:
            return name
    return None


def clean(w: Candles, atr_value: float) -> bool:
    """False for windows a chart would not show: flat bars (closed market), a gap of more than five
    days (a hole between downloaded weeks), or a bar whose range is 12 ATR or more (FxPro's
    summary bars of 2017-2022, docs/data_quality/FXPRO_SUMMARY_BARS.md)."""
    if atr_value <= 0:
        return False
    if len(w.ts) > 1 and int(np.diff(w.ts).max()) > MAX_GAP_NS:  # spans a hole in the data
        return False
    rng = w.high - w.low
    if (rng > 12 * atr_value).any():
        return False
    return float((rng == 0).mean()) < 0.2
