"""Compare two FxPro GOLD M1 exports bar by bar (step E8a PART A, the procedure of step E2b PART
1). Prints and returns counts only, never a price: SHA-256, first and last bar time, rows, and per
year the bars identical in every column (OHLC, tick volume, real volume, spread), differing, only
in the old file and only in the new one, plus the server times of differing bars.

    python -m tools.trader_synth.price_compare <old.csv> <new.csv>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from app.trader.market.fxpro_csv import file_sha256

COLUMNS = ["date", "time", "open", "high", "low", "close", "tickvol", "vol", "spread"]


def read(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, sep="\t", header=0, names=COLUMNS, dtype=str)
    df.index = df["date"] + " " + df["time"]
    return df.drop(columns=["date", "time"])


def describe(path: Path, df: pd.DataFrame) -> dict:
    return {"file": path.name, "sha256": file_sha256(path), "first_bar": df.index[0],
            "last_bar": df.index[-1], "rows": len(df)}  # fmt: skip


def compare(old: pd.DataFrame, new: pd.DataFrame) -> tuple[list[dict], list[str]]:
    both = old.index.intersection(new.index)
    differ = (old.loc[both] != new.loc[both]).any(axis=1)
    rows = []
    years = sorted({k[:4] for k in old.index} | {k[:4] for k in new.index})
    only_old = old.index.difference(new.index)
    only_new = new.index.difference(old.index)
    for y in years:
        mask = both.str.startswith(y)
        rows.append({"year": y, "identical": int((~differ[mask]).sum()),
                     "differing": int(differ[mask].sum()),
                     "only_old": int(only_old.str.startswith(y).sum()),
                     "only_new": int(only_new.str.startswith(y).sum())})  # fmt: skip
    return rows, list(differ[differ].index)


def main(argv: list[str]) -> int:
    old_path, new_path = Path(argv[0]), Path(argv[1])
    old, new = read(old_path), read(new_path)
    rows, differing = compare(old, new)
    out = {"old": describe(old_path, old), "new": describe(new_path, new), "by_year": rows,
           "differing_bar_times": differing[:20], "differing_total": len(differing),
           "old_final_bar": old.index[-1]}  # fmt: skip
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
