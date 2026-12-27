"""Clean the economic calendar export.

Usage: python research/clean_news.py <calendar_history.csv> [out parquet]
- File is Windows-1252 encoded.
- `time_utc` is correct. `time_server` is a FIXED UTC+2 (wrong by 1h during
  summer, when the real server clock is UTC+3), so it is dropped.
- Adds tier for USD events: 1 = top movers (NFP, CPI, FOMC, PCE, GDP...),
  2 = other high-importance USD, 0 = everything else. Tiers are a starting
  point; the event-impact study will confirm or change them.
"""
import sys

import pandas as pd

TIER1 = [
    "Nonfarm Payrolls", "Unemployment Rate", "Average Hourly Earnings m/m",
    "CPI m/m", "CPI y/y", "Core CPI m/m", "CPI",
    "Fed Interest Rate Decision", "FOMC Press Conference", "FOMC Statement", "FOMC Minutes",
    "Fed Chair Powell Testimony", "Fed Chair Yellen Testimony",
    "Core PCE Price Index m/m", "Core PCE Price Index y/y", "GDP q/q", "PPI m/m",
    "Core Retail Sales m/m", "Retail Sales m/m", "ISM Manufacturing PMI", "ISM Non-Manufacturing PMI",
    "JOLTS Job Openings", "ADP Nonfarm Employment Change", "Initial Jobless Claims",
]


def main(src: str, out: str) -> None:
    c = pd.read_csv(src, encoding="cp1252")
    c["time"] = pd.to_datetime(c["time_utc"], format="%Y.%m.%d %H:%M:%S").dt.tz_localize("UTC")
    c = c.drop(columns=["time_server", "time_utc"])
    usd_high = (c["currency"] == "USD") & (c["importance"] == 3)
    c["tier"] = 0
    c.loc[usd_high, "tier"] = 2
    c.loc[usd_high & c["event"].isin(TIER1), "tier"] = 1
    c = c.sort_values("time").reset_index(drop=True)
    c.to_parquet(out)
    print(f"wrote {len(c):,} events {c['time'].min()} .. {c['time'].max()} -> {out}")
    print("USD tier counts:", c[c["currency"] == "USD"]["tier"].value_counts().sort_index().to_dict())


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "data/processed/news.parquet")
