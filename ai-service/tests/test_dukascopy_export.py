"""The Dukascopy export for paper 1: MT5 columns, server clock, spread, closed minutes, lockbox."""

import lzma
import struct
from datetime import date

import pandas as pd
import pytest

from app.config import splits
from app.data import dukascopy as dk


def _bi5(rows):
    return lzma.compress(b"".join(struct.pack(">5if", *r) for r in rows))


def test_mt5_frame_server_clock_spread_and_closed_minutes():
    day = date(2020, 1, 6)  # winter: Athens = UTC+2
    bid = dk.decode(
        _bi5(
            [
                (0, 1500000, 1501000, 1499000, 1502000, 1.0),
                (60, 1501000, 1501000, 1501000, 1501000, 0.0),
            ]
        ),
        "XAUUSD",
        day,
    )
    ask = dk.decode(
        _bi5(
            [
                (0, 1500300, 1501350, 1499300, 1502300, 1.0),
                (60, 1501300, 1501300, 1501300, 1501300, 0.0),
            ]
        ),
        "XAUUSD",
        day,
    )
    out = dk.mt5_frame(bid, ask, point=0.01, decimals=2)
    assert len(out) == 1  # the zero-volume minute is dropped
    row = out.iloc[0]
    assert (row["<DATE>"], row["<TIME>"]) == ("2020.01.06", "02:00:00")
    assert (row["<OPEN>"], row["<HIGH>"], row["<LOW>"], row["<CLOSE>"]) == (
        1500.0,
        1502.0,
        1499.0,
        1501.0,
    )
    assert row["<SPREAD>"] == 35


def test_mt5_frame_drops_bars_on_the_lockbox_server_date():
    last = splits().lockbox_start - pd.Timedelta(days=1)
    bid = dk.decode(_bi5([(23 * 3600, 1500000, 1500000, 1500000, 1500000, 1.0)]), "XAUUSD", last)
    out = dk.mt5_frame(bid, bid, point=0.01, decimals=2)
    assert out.empty  # 23:00 UTC is already the next (lockbox) day in Athens


def test_all_days_stop_before_the_lockbox_and_urls_refuse_it():
    days = dk.all_days(2025)
    assert days[0] == date(2025, 1, 1) and days[-1] < splits().lockbox_start
    with pytest.raises(dk.LockboxError):
        dk.url("XAUUSD", splits().lockbox_start, "ASK")
    assert dk.url("XAUUSD", date(2020, 1, 6), "ASK").endswith("/2020/00/06/ASK_candles_min_1.bi5")
