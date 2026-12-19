import numpy as np
import pandas as pd

from tsr.levels import build_levels, day_end_utc, htf_atr, session_info


def synth(start="2024-03-04 23:00", minutes=3 * 1440, seed=0):
    idx = pd.date_range(start, periods=minutes, freq="1min", tz="UTC")
    rng = np.random.default_rng(seed)
    c = 2000 + np.cumsum(rng.normal(0, 0.3, len(idx)))
    df = pd.DataFrame({"open": c, "high": c + 0.2, "low": c - 0.2, "close": c, "spread": 0.1}, index=idx)
    ny = idx.tz_convert("America/New_York")
    return df[ny.hour != 17]  # mimic the daily break


def test_session_day_starts_at_18_ny():
    idx = pd.DatetimeIndex(["2024-03-04 22:59", "2024-03-04 23:00"], tz="UTC")  # EST: 17:59 / 18:00 NY
    s = session_info(idx)
    assert s["day"].iloc[0] == pd.Timestamp("2024-03-04") and s["day"].iloc[1] == pd.Timestamp("2024-03-05")
    assert s["mins"].iloc[1] == 0


def test_day_end_handles_dst():
    assert day_end_utc(pd.DatetimeIndex(["2024-01-10"]))[0] == pd.Timestamp("2024-01-10 21:55", tz="UTC")
    assert day_end_utc(pd.DatetimeIndex(["2024-07-10"]))[0] == pd.Timestamp("2024-07-10 20:55", tz="UTC")


def test_levels_do_not_change_when_future_bars_change():
    """Altering bars after time t must not change any level value at or before t."""
    a = synth()
    b = a.copy()
    cut = a.index[len(a) // 2]
    b.loc[b.index > cut, ["high", "close", "open"]] += 50
    b.loc[b.index > cut, "low"] -= 50
    la, lb = build_levels(a), build_levels(b)
    cols = ["pdh", "pdl", "pwh", "pwl", "ash", "asl", "h4h", "h4l", "rnd_up", "rnd_dn"]
    pd.testing.assert_frame_equal(la.loc[:cut, cols], lb.loc[:cut, cols])
    pd.testing.assert_series_equal(htf_atr(a, n=3).loc[:cut], htf_atr(b, n=3).loc[:cut])


def test_previous_day_high_matches_prior_session():
    a = synth()
    lv = build_levels(a)
    days = lv["day"].unique()
    d1 = a[lv["day"] == days[0]]
    assert np.allclose(lv.loc[lv["day"] == days[1], "pdh"], d1["high"].max())
