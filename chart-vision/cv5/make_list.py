"""Writes cv5/t1_list.csv: the fresh T1 of PREREG_CV5 section 4, fixed before any is taken.

    python cv5/make_list.py      # T5-01..96, seed 20261214

8 Binance symbols not used in CV1 x {4h, D1} x 6. Each row is a symbol, a timeframe and the open time (UTC) of the
last bar the screenshot shows, drawn uniformly from the timeframe's start date to 2025-12-31 and
rounded down to the timeframe, as in CV1. As in CV1, windows of the same
symbol and timeframe may overlap (the block bootstrap by cell covers that). A draw whose window
overlaps a CV1 shot of the same symbol and timeframe would be rejected; with these symbols none can.
"""

from __future__ import annotations

import csv
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SEED = 20261214
# None of these was in a CV1 screenshot: no chart the reader was developed on is reused.
SYMBOLS = (
    "BNBUSDT",
    "DOGEUSDT",
    "LINKUSDT",
    "LTCUSDT",
    "AVAXUSDT",
    "DOTUSDT",
    "TRXUSDT",
    "BCHUSDT",
)
TIMEFRAMES = {"4h": 240, "D1": 1440}
PER_CELL = 6
WINDOW = 150
START = {"4h": datetime(2024, 10, 15, tzinfo=UTC), "D1": datetime(2024, 1, 1, tzinfo=UTC)}
END = datetime(2025, 12, 31, tzinfo=UTC)


def when(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)


def cv1_shots() -> list[tuple[str, str, datetime]]:
    out = []
    for name in ("t1_list.csv", "t1b_list.csv"):
        for r in csv.DictReader((HERE.parent / "cv1" / name).open()):
            out.append((r["symbol"], r["timeframe"], when(r["last_bar_utc"])))
    return out


def rows(seed: int = SEED) -> list[dict]:
    rng = np.random.default_rng(seed)
    taken = cv1_shots()  # none share a symbol with SYMBOLS; kept as a guard
    out: list[dict] = []
    for sym in SYMBOLS:
        for tf, minutes in TIMEFRAMES.items():
            span = int((END - START[tf]).total_seconds() // 60)
            gap = timedelta(minutes=minutes * WINDOW)
            n = tries = 0
            while n < PER_CELL:
                tries += 1
                if tries > 10_000:
                    raise SystemExit(f"no room for {PER_CELL} windows: {sym} {tf}")
                m = int(rng.integers(0, span))
                t = START[tf] + timedelta(minutes=m - m % minutes)
                if any(s == sym and f == tf and abs(t - u) < gap for s, f, u in taken):
                    continue
                out.append(
                    {
                        "id": f"T5-{len(out) + 1:02d}",
                        "symbol": sym,
                        "timeframe": tf,
                        "last_bar_utc": f"{t:%Y-%m-%dT%H:%MZ}",
                    }
                )
                n += 1
    return out


if __name__ == "__main__":
    path = HERE / "t1_list.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, ["id", "symbol", "timeframe", "last_bar_utc"])
        w.writeheader()
        w.writerows(rows())
    print(path, file=sys.stderr)
