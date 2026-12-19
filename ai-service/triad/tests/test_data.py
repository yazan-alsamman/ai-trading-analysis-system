import pandas as pd
import pytest

from tsr import config
from tsr.data import load_bars, normalize, server_to_utc


def test_server_time_to_utc_winter_and_summer():
    ts = pd.Series(pd.to_datetime(["2024-01-15 01:00", "2024-07-15 01:00"]))
    utc = server_to_utc(ts)
    # Athens is UTC+2 in winter, UTC+3 in summer; both are 18:00 New York (daily reopen)
    assert list(utc.dt.strftime("%Y-%m-%d %H:%M")) == ["2024-01-14 23:00", "2024-07-14 22:00"]


def test_normalize_drops_ny_17_bar_and_fills_zero_spread():
    raw = pd.DataFrame({
        "ts_server": pd.to_datetime(["2024-01-15 23:59", "2024-01-16 00:00", "2024-01-16 01:00", "2024-01-16 01:01"]),
        "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "tick_volume": 1, "volume": 0,
        "spread_pts": [30, 0, 0, 25],
    })
    df = normalize(raw, "XAUUSD")
    assert len(df) == 3  # 00:00 server = 17:00 New York is dropped
    assert df.spread.tolist() == [0.30, 0.30, 0.25]


def test_load_bars_refuses_lockbox_period():
    with pytest.raises(PermissionError):
        load_bars("XAUUSD", end="2026-03-01")


def test_dev_file_ends_before_lockbox():
    df = load_bars("XAUUSD", start="2025-12-01")
    assert df.index.max() < pd.Timestamp(config.LOCKBOX_START)
