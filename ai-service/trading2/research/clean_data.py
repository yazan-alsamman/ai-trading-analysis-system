"""Build the clean M1 dataset from the raw MT5 export.

Usage: python research/clean_data.py <raw csv> [out parquet]
Rules (see research/DATA_NOTES.md):
  1. Drop everything before the first real M1 day (2015 is H1/D1 only).
  2. Drop the fake isolated 00:00 bars of 2017-2022: a single bar at 00:00,
     spread 0, next bar >= 30 min later, range equal to the whole day's range.
Times stay in broker server time (EET with EU DST, see notes).
"""
import sys
from pathlib import Path

import pandas as pd


def main(raw: str, out: str) -> None:
    df = pd.read_csv(raw, sep="\t")
    df.columns = [c.strip("<>").lower() for c in df.columns]
    df["time"] = pd.to_datetime(df["date"] + " " + df["time"], format="%Y.%m.%d %H:%M:%S")
    df = df.drop(columns=["date"]).set_index("time").rename(columns={"tickvol": "tick_volume", "vol": "real_volume"})

    per_day = df.groupby(df.index.normalize()).size()
    m1_start = per_day[per_day > 500].index[0]
    before = len(df)
    df = df[df.index >= m1_start]
    print(f"dropped {before - len(df):,} pre-M1 rows (before {m1_start.date()})")

    t = df.index.to_series()
    next_gap = t.shift(-1) - t
    fake = (df.index.hour == 0) & (df.index.minute == 0) & (df["spread"] == 0) & (next_gap > pd.Timedelta(minutes=30))
    print(f"dropped {int(fake.sum()):,} fake 00:00 daily-summary bars")
    df = df[~fake]

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out)
    print(f"wrote {len(df):,} rows {df.index[0]} .. {df.index[-1]} -> {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "data/processed/gold_m1.parquet")
