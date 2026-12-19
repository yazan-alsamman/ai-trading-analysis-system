"""Read-only market data from the local FxPro MT5 terminal (MetaTrader5 Python API).

Bar times from MT5 are trade-server wall-clock (Europe/Athens) encoded as epoch seconds;
they are converted to UTC here. Nothing in this module sends orders.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from . import config
from .data import server_to_utc

TERMINAL = r"C:\Program Files\FxPro Markets MT5\terminal64.exe"
DXY_WEIGHTS = {"EURUSD": -0.576, "USDJPY": 0.136, "GBPUSD": -0.119, "USDCAD": 0.091, "USDSEK": 0.042, "USDCHF": 0.036}
DXY_CONST = 50.14348112
DRIVERS = list(DXY_WEIGHTS) + ["SILVER", "#USSPX500"]


def connect():
    import MetaTrader5 as mt5
    if not mt5.initialize(path=TERMINAL):
        raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
    return mt5


def fetch_m1(mt5, symbol: str, start: str, end: str) -> pd.DataFrame:
    """M1 bars between two UTC-ish dates, fetched month by month. Returns UTC-indexed OHLC + spread (price units)."""
    mt5.symbol_select(symbol, True)
    info = mt5.symbol_info(symbol)
    parts = []
    for a, b in zip(pd.date_range(start, end, freq="MS"), pd.date_range(start, end, freq="MS")[1:].append(pd.DatetimeIndex([pd.Timestamp(end)]))):
        r = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_M1, a.to_pydatetime().replace(tzinfo=timezone.utc),
                                 b.to_pydatetime().replace(tzinfo=timezone.utc))
        if r is not None and len(r):
            parts.append(pd.DataFrame(r))
    if not parts:
        return pd.DataFrame()
    df = pd.concat(parts).drop_duplicates("time")
    try:
        ts = server_to_utc(pd.Series(pd.to_datetime(df["time"], unit="s")))
    except ValueError:  # 24/7 symbols print bars inside the DST switch hour; drop those few minutes
        local = pd.Series(pd.to_datetime(df["time"], unit="s").to_numpy())
        ts = local.dt.tz_localize(config.SERVER_TZ, ambiguous="NaT", nonexistent="NaT").dt.tz_convert("UTC")
        keep = ts.notna().to_numpy()
        df, ts = df[keep], ts[keep]
    out = pd.DataFrame({"open": df["open"].to_numpy(), "high": df["high"].to_numpy(), "low": df["low"].to_numpy(),
                        "close": df["close"].to_numpy(), "tick_volume": df["tick_volume"].to_numpy(),
                        "spread": df["spread"].to_numpy() * info.point}, index=pd.DatetimeIndex(ts, name="ts"))
    return out.sort_index()


def save_split(name: str, df: pd.DataFrame) -> dict:
    """Write dev and lockbox parts of a driver series with the same cut as gold."""
    cut = pd.Timestamp(config.LOCKBOX_START)
    safe = name.replace("#", "")
    dev_dir, lock_dir = config.PROCESSED / "drivers", config.LOCKBOX_DIR / "drivers"
    dev_dir.mkdir(parents=True, exist_ok=True)
    lock_dir.mkdir(parents=True, exist_ok=True)
    df[df.index < cut].to_parquet(dev_dir / f"{safe}_M1.parquet")
    df[df.index >= cut].to_parquet(lock_dir / f"{safe}_M1.parquet")
    return {"name": name, "rows": len(df), "first": str(df.index.min()), "last": str(df.index.max())}


def load_driver(name: str) -> pd.DataFrame:
    return pd.read_parquet(config.PROCESSED / "drivers" / f"{name.replace('#', '')}_M1.parquet")


def synthetic_dxy(closes: dict[str, pd.Series]) -> pd.Series:
    """ICE DXY formula on M1 closes; each leg forward-filled at most 5 minutes."""
    df = pd.DataFrame(closes).sort_index().ffill(limit=5).dropna()
    dxy = DXY_CONST
    for sym, w in DXY_WEIGHTS.items():
        dxy = dxy * df[sym] ** w
    return dxy.rename("DXY")
