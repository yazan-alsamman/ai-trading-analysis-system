"""Writes cv1/t1_list.csv: the 60 screenshots of PREREG_CV1 section 4 (T1), fixed before any is taken.

    python cv1/make_list.py

Seed 20261207. Each row is a symbol, a timeframe and the open time (UTC) of the last bar the
screenshot shows, drawn uniformly from 2024-01-01 to 2025-12-31 and rounded down to the timeframe.
"""

import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

SEED = 20261207
SYMBOLS = ("PAXGUSDT", "BTCUSDT", "ETHUSDT")
TIMEFRAMES = {"15m": 15, "1h": 60, "4h": 240, "D1": 1440}
PER_CELL = 5
START, END = datetime(2024, 1, 1, tzinfo=UTC), datetime(2025, 12, 31, tzinfo=UTC)


def rows() -> list[dict]:
    rng = np.random.default_rng(SEED)
    span = int((END - START).total_seconds() // 60)
    out = []
    for sym in SYMBOLS:
        for tf, minutes in TIMEFRAMES.items():
            for _ in range(PER_CELL):
                m = int(rng.integers(0, span))
                t = START + timedelta(minutes=m - m % minutes)
                out.append(
                    {
                        "id": f"T1-{len(out) + 1:02d}",
                        "symbol": sym,
                        "timeframe": tf,
                        "last_bar_utc": f"{t:%Y-%m-%dT%H:%MZ}",
                    }
                )
    return out


if __name__ == "__main__":
    path = Path(__file__).with_name("t1_list.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, ["id", "symbol", "timeframe", "last_bar_utc"])
        w.writeheader()
        w.writerows(rows())
    print(path)
