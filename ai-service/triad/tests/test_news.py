import numpy as np
import pandas as pd

from tsr.features import news_features, next_news_utc

CAL = pd.DataFrame({
    "ts": pd.to_datetime(["2024-05-03 12:30", "2024-05-03 18:00"], utc=True),
    "currency": "USD", "importance": 3, "impact": [1, 2],
})


def test_news_timing_and_impact_are_causal():
    sig = pd.DatetimeIndex(["2024-05-03 12:00", "2024-05-03 12:29", "2024-05-03 12:45"], tz="UTC")
    f = news_features(CAL, sig, np.array([1, 1, 1]))
    assert f.news_mins_to.tolist() == [29, 0, 314]   # bar 12:29 closes at 12:30 = release minute
    # the 12:30 number (impact 1 = USD-positive) is not usable at 12:30:00, only from the next bar
    assert f.news_favours.tolist() == [0, 0, -1]


def test_next_news_after_entry():
    n = next_news_utc(CAL, pd.DatetimeIndex(["2024-05-03 13:00", "2024-05-03 19:00"], tz="UTC"))
    assert n[0] == pd.Timestamp("2024-05-03 18:00", tz="UTC") and pd.isna(n[1])
