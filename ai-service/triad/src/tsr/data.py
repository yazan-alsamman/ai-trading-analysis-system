"""Bar data: MT5 CSV ingestion, UTC conversion, lockbox split and guarded loading."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from . import config

COLUMNS = ["open", "high", "low", "close", "tick_volume", "volume", "spread_pts"]


def read_mt5_csv(path: str | Path) -> pd.DataFrame:
    """Read an MT5 'Export bars' tab-separated file. Timestamps stay in server time (naive)."""
    df = pd.read_csv(path, sep="\t")
    df.columns = [c.strip("<>").lower() for c in df.columns]
    df = df.rename(columns={"tickvol": "tick_volume", "vol": "volume", "spread": "spread_pts"})
    df.insert(0, "ts_server", pd.to_datetime(df.pop("date") + " " + df.pop("time"), format="%Y.%m.%d %H:%M:%S"))
    return df[["ts_server", *COLUMNS]]


def server_to_utc(ts: pd.Series, tz: str = config.SERVER_TZ) -> pd.Series:
    """Server wall-clock -> UTC. Raises on DST-ambiguous/nonexistent times (markets are shut then)."""
    return ts.dt.tz_localize(tz, ambiguous="raise", nonexistent="raise").dt.tz_convert("UTC")


def normalize(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    spec = config.SYMBOLS[symbol]
    df = raw[raw.ts_server >= spec["m1_start"]].copy()  # drop the pre-M1 daily/H1 history
    df.insert(0, "ts", server_to_utc(df.pop("ts_server")))
    df["spread"] = df.pop("spread_pts") * spec["point"]  # spread in price units ($ for gold)
    return clean(df.set_index("ts"), symbol)


def clean(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Shared cleaning for UTC-indexed bars with `spread` already in price units."""
    spec = config.SYMBOLS[symbol]
    df = df.sort_index()
    if spec.get("zero_spread_pct"):
        # the feed did not record spreads in some years: use a price-relative estimate instead of carrying
        # a later absolute spread back to a much lower price
        z = df["spread"] <= 0
        df.loc[z, "spread"] = df.loc[z, "close"] * spec["zero_spread_pct"]
    df = df[~df.index.duplicated(keep="last")]
    if spec.get("drop_ny_17"):
        # One junk bar is printed at 17:00 New York inside the daily maintenance break
        # (zero spread, off-market prices). The market is closed then, so drop it.
        df = df[df.index.tz_convert("America/New_York").hour != 17]
    # Zero spread is not a real quote (early-2016 feed and session reopens): carry the last real one.
    df["spread"] = df["spread"].where(df["spread"] > 0).ffill().bfill()
    df[["open", "high", "low", "close", "spread"]] = df[["open", "high", "low", "close", "spread"]].astype("float64")
    for col in ("tick_volume", "volume"):
        if col in df:
            df[col] = df[col].astype("int64")
    return df


def build_from_driver(symbol: str, driver_name: str) -> dict:
    """Make tradable dev/lockbox bar files for `symbol` from the MT5 API pull of `driver_name`."""
    import os
    import stat
    safe = driver_name.replace("#", "")
    dev = clean(pd.read_parquet(config.PROCESSED / "drivers" / f"{safe}_M1.parquet"), symbol)
    lock = clean(pd.read_parquet(config.LOCKBOX_DIR / "drivers" / f"{safe}_M1.parquet"), symbol)
    dev = dev[dev.index >= pd.Timestamp(config.SYMBOLS[symbol]["m1_start"], tz="UTC")]
    dev.to_parquet(dev_path(symbol))
    lp = lockbox_path(symbol)
    if lp.exists():
        os.chmod(lp, stat.S_IWRITE)
    lock.to_parquet(lp)
    os.chmod(lp, stat.S_IREAD)  # read-only, like the gold lockbox
    return {"symbol": symbol, "dev_rows": len(dev), "dev": [str(dev.index[0]), str(dev.index[-1])],
            "lockbox_rows": len(lock)}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def dev_path(symbol: str) -> Path:
    return config.PROCESSED / f"{symbol}_M1.parquet"


def lockbox_path(symbol: str) -> Path:
    return config.LOCKBOX_DIR / f"{symbol}_M1_lockbox.parquet"


def build(symbol: str, raw_csv: str | Path) -> dict:
    """Ingest a raw CSV and write the dev and lockbox parquet files plus a hash manifest."""
    df = normalize(read_mt5_csv(raw_csv), symbol)
    cut = pd.Timestamp(config.LOCKBOX_START)
    dev, lock = df[df.index < cut], df[df.index >= cut]
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    config.LOCKBOX_DIR.mkdir(parents=True, exist_ok=True)
    dev.to_parquet(dev_path(symbol))
    lock.to_parquet(lockbox_path(symbol))
    manifest = {
        "symbol": symbol,
        "raw_csv": str(raw_csv),
        "raw_sha256": _sha256(Path(raw_csv)),
        "server_tz": config.SERVER_TZ,
        "lockbox_start_utc": config.LOCKBOX_START,
        "dev": {"rows": len(dev), "first": str(dev.index[0]), "last": str(dev.index[-1]),
                "sha256": _sha256(dev_path(symbol))},
        "lockbox": {"rows": len(lock), "first": str(lock.index[0]) if len(lock) else None,
                    "last": str(lock.index[-1]) if len(lock) else None,
                    "sha256": _sha256(lockbox_path(symbol))},
    }
    (config.DATA / f"{symbol}_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def load_bars(symbol: str, start: str | None = None, end: str | None = None,
              *, allow_lockbox: bool = False) -> pd.DataFrame:
    """Load UTC M1 bars. Research code must never pass allow_lockbox=True."""
    df = pd.read_parquet(dev_path(symbol))
    if allow_lockbox:
        df = pd.concat([df, pd.read_parquet(lockbox_path(symbol))])
    cut = pd.Timestamp(config.LOCKBOX_START)
    if not allow_lockbox and end is not None and pd.Timestamp(end, tz="UTC") > cut:
        raise PermissionError(f"Requested data after lockbox start {cut}; that period is reserved.")
    if start is not None:
        df = df[df.index >= pd.Timestamp(start, tz="UTC")]
    if end is not None:
        df = df[df.index < pd.Timestamp(end, tz="UTC")]
    return df
