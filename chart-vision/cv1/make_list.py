"""Writes cv1/t1_list.csv: the 60 screenshots of PREREG_CV1 section 4 (T1), fixed before any is taken.

    python cv1/make_list.py          # t1_list.csv, T1-01..60, seed 20261207
    python cv1/make_list.py --b      # t1b_list.csv, T1-61..90, seed 20261212

Seed 20261207 for the first 60. Each row is a symbol, a timeframe and the open time (UTC) of the last bar the
screenshot shows, drawn uniformly from the timeframe's start date to 2025-12-31 and rounded down to
the timeframe.

Only D1 and 4h (Yazan, 2026-12-09): the TradingView Basic plan loads at most 5,000 bars back from
today and charges for intraday Replay, so 15m and 1h cannot reach 2024-2025. 4h starts 2024-10-15,
inside the 5,000-bar reach with room for the visible window.

The 30 added after Fadi's review (2026-12-09, N = 90): SOLUSDT, XRPUSDT, ADAUSDT, 5 per symbol and
timeframe, new seed, same dates; committed before any of them is taken, taken after approval.
"""

import csv
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np

SEED = 20261207
SYMBOLS = ("PAXGUSDT", "BTCUSDT", "ETHUSDT")
TIMEFRAMES = {"4h": 240, "D1": 1440}
PER_CELL = 10
SEED_B = 20261212
SYMBOLS_B = ("SOLUSDT", "XRPUSDT", "ADAUSDT")
PER_CELL_B = 5
START = {"4h": datetime(2024, 10, 15, tzinfo=UTC), "D1": datetime(2024, 1, 1, tzinfo=UTC)}
END = datetime(2025, 12, 31, tzinfo=UTC)


def rows(seed=SEED, symbols=SYMBOLS, per_cell=PER_CELL, first=1) -> list[dict]:
    rng = np.random.default_rng(seed)
    out = []
    for sym in symbols:
        for tf, minutes in TIMEFRAMES.items():
            span = int((END - START[tf]).total_seconds() // 60)
            for _ in range(per_cell):
                m = int(rng.integers(0, span))
                t = START[tf] + timedelta(minutes=m - m % minutes)
                out.append(
                    {
                        "id": f"T1-{len(out) + first:02d}",
                        "symbol": sym,
                        "timeframe": tf,
                        "last_bar_utc": f"{t:%Y-%m-%dT%H:%MZ}",
                    }
                )
    return out


if __name__ == "__main__":
    b = "--b" in sys.argv
    path = Path(__file__).with_name("t1b_list.csv" if b else "t1_list.csv")
    data = rows(SEED_B, SYMBOLS_B, PER_CELL_B, 61) if b else rows()
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, ["id", "symbol", "timeframe", "last_bar_utc"])
        w.writeheader()
        w.writerows(data)
    print(path)
