"""MT5 economic calendar: ingest the terminal export, keep UTC times, split at the lockbox.

MT5 shows calendar history shifted by the server's CURRENT offset (not the offset in force on
each date). The export's `time_utc` = time_server − offset-at-export, which is therefore the true
UTC. Verified: Nonfarm Payrolls lands at 08:30 New York on both sides of DST.
"""
from __future__ import annotations

import pandas as pd

from . import config


def ingest(raw_csv) -> pd.DataFrame:
    df = pd.read_csv(raw_csv, encoding="cp1252")  # MQL5 FILE_ANSI output
    df.insert(0, "ts", pd.to_datetime(df["time_utc"], format="%Y.%m.%d %H:%M:%S").dt.tz_localize("UTC"))
    df = df.drop(columns=["time_server", "time_utc"])
    df = df.drop_duplicates("value_id").sort_values("ts").reset_index(drop=True)
    df["surprise"] = df["actual"] - df["forecast"]
    return df


def build(raw_csv) -> dict:
    df = ingest(raw_csv)
    nfp = df[df.event.str.fullmatch("Nonfarm Payrolls", case=False)]
    ny = nfp.ts.dt.tz_convert("America/New_York").dt.strftime("%H:%M")
    if (ny != "08:30").mean() > 0.02:
        raise ValueError(f"calendar time check failed: NFP New York times {ny.value_counts().to_dict()}")
    cut = pd.Timestamp(config.LOCKBOX_START)
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    config.LOCKBOX_DIR.mkdir(parents=True, exist_ok=True)
    df[df.ts < cut].to_parquet(config.PROCESSED / "calendar.parquet")
    df[df.ts >= cut].to_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")
    return {"rows": len(df), "dev": int((df.ts < cut).sum()), "lockbox": int((df.ts >= cut).sum()),
            "nfp_ny_times": ny.value_counts().to_dict()}


def load() -> pd.DataFrame:
    """Development calendar (before the lockbox) — for research."""
    return pd.read_parquet(config.PROCESSED / "calendar.parquet")


def load_all() -> pd.DataFrame:
    """Full calendar including the lockbox part and scheduled future releases — for the LIVE service only
    (news exits and the daily brief need upcoming events)."""
    parts = [load()]
    lb = config.LOCKBOX_DIR / "calendar_lockbox.parquet"
    if lb.exists():
        parts.append(pd.read_parquet(lb))
    return pd.concat(parts, ignore_index=True).drop_duplicates("value_id").sort_values("ts").reset_index(drop=True)
