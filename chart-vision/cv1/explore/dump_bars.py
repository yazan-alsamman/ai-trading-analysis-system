"""Exploration only (CV1's 90 shots are no longer a test set, Fadi 2026-12-10).

Dumps the last 150 archive bars (high, low, close) of every CV1 shot, so detector changes can be
measured offline where the Binance archive is not reachable.

    python cv1/explore/dump_bars.py OUTDIR   -> OUTDIR/bars150.json.gz
"""

from __future__ import annotations

import gzip
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

from cv1.run_score import HERE as CV1, archive, rows  # noqa: E402


def main() -> None:
    out = Path(sys.argv[1])
    cache = out / "archive"
    cache.mkdir(parents=True, exist_ok=True)
    data = {}
    for item in rows(CV1 / "t1_list.csv") + rows(CV1 / "t1b_list.csv"):
        b = archive(cache, item["symbol"], item["timeframe"], datetime.fromisoformat(item["last_bar_utc"]))
        data[item["id"]] = [[r[2], r[3], r[4]] for r in b[-150:]]
    raw = json.dumps(data, separators=(",", ":")).encode()
    (out / "bars150.json.gz").write_bytes(gzip.compress(raw, 9))
    print(len(data), "shots", len(raw), "bytes raw")


if __name__ == "__main__":
    main()
