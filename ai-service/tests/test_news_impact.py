import numpy as np
import pandas as pd
import pytest

from app.research import news_impact as ni

T0 = pd.Timestamp("2015-03-06 13:30", tz="UTC")  # NFP, 08:30 New York (EST)


def bars(start, n, price=1200.0, step=0.0, spread=0.3, rng=0.5):
    idx = pd.date_range(start, periods=n, freq="1min", tz="UTC")
    close = price + step * np.arange(n)
    return pd.DataFrame(
        {
            "open": close,
            "high": close + rng,
            "low": close - rng,
            "close": close,
            "spread": spread,
            "tick_volume": 50,
        },
        index=pd.DatetimeIndex(idx, name="ts_utc"),
    )


def cal(rows):
    df = pd.DataFrame(
        rows, columns=["ts_utc", "currency", "event", "importance", "actual", "forecast"]
    )
    df["ts_utc"] = pd.to_datetime(df.ts_utc, utc=True)
    return df


def all_leads(ts="2014-01-01 00:00"):
    return [[ts, "USD", n, 3, np.nan, np.nan] for n in ni.LEAD_PRIORITY]


def test_cluster_lead_overlap_and_non_usd():
    c = cal(
        all_leads()
        + [
            [T0, "USD", "Unemployment Rate", 3, 5.5, 5.6],
            [T0, "USD", "Nonfarm Payrolls", 3, 295, 240],
            [T0 + pd.Timedelta(minutes=30), "USD", "ISM Manufacturing PMI", 3, 1, 1],
            [T0 + pd.Timedelta(minutes=20), "EUR", "ECB Press Conference", 3, np.nan, np.nan],
        ]
    )
    rows = ni.clusters(c).set_index("t0")
    r = rows.loc[T0]
    assert r.lead == "Nonfarm Payrolls" and r.n_releases == 2 and r.n_high == 2
    assert bool(r.overlap_60) and bool(r.non_usd) and not bool(r.fomc)
    assert not bool(rows.loc[T0 + pd.Timedelta(minutes=30)].overlap_60)


def test_fomc_is_not_an_overlap_and_sep_months():
    t = pd.Timestamp("2015-06-17 18:00", tz="UTC")
    c = cal(
        [[t, "USD", ni.FOMC, 3, 0.25, 0.25], [t + pd.Timedelta(minutes=30), "USD", "X", 3, 1, 1]]
    )
    r = ni.clusters(c).set_index("t0").loc[t]
    assert bool(r.fomc) and bool(r.fomc_sep) and not bool(r.overlap_60)


def test_missing_configured_name_fails():
    c = cal(all_leads()[:-1])
    with pytest.raises(ni.EventNameError, match="Initial Jobless Claims"):
        ni.check_names(c)
    ni.check_names(cal(all_leads()))


def test_g3_rules():
    m = bars(T0 - pd.Timedelta(minutes=60), 120)
    assert ni.g3(m, T0)["ok"]
    one_out = m.drop(T0 - pd.Timedelta(minutes=40))
    assert ni.g3(one_out, T0)["ok"]
    central = m.drop(T0 + pd.Timedelta(minutes=1))
    g = ni.g3(central, T0)
    assert not g["ok"] and g["ok_original"] and g["ok_release_bar"]
    two_out = m.drop([T0 - pd.Timedelta(minutes=40), T0 + pd.Timedelta(minutes=40)])
    assert not ni.g3(two_out, T0)["ok_original"]


def test_g1_peak_offset_tie_incomplete():
    m = bars(T0 - pd.Timedelta(minutes=10), 21)
    m.loc[T0 + pd.Timedelta(minutes=1), "high"] += 5
    assert ni.g1_peak(m, T0) == {"offset": 1, "reason": ""}
    m.loc[T0, "high"] += 5
    assert ni.g1_peak(m, T0)["reason"] == "tie"
    assert ni.g1_peak(m.drop(T0), T0)["reason"] == "incomplete"


def test_g2_flags_and_sparse_days():
    m = bars("2012-03-05 00:00", 3)
    hourly = pd.DataFrame(
        {"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "spread": 0.0, "tick_volume": 3000},
        index=pd.DatetimeIndex(
            pd.date_range("2012-03-06 00:00", periods=24, freq="1h", tz="UTC"), name="ts_utc"
        ),
    )
    both = pd.concat([m, hourly])
    flags = ni.g2_flags(both)
    assert flags.sum() == 23 and not flags.loc[m.index].any()
    assert list(ni.sparse_days(both)) == [pd.Timestamp("2012-03-06", tz="UTC")]


def test_targets_values():
    m = bars(T0 - pd.Timedelta(minutes=60), 180)
    p = 1200.0
    m.loc[T0 + pd.Timedelta(minutes=3), "high"] = p + 6
    m.loc[T0 + pd.Timedelta(minutes=14), "close"] = p - 2
    t = ni.targets(m, T0)
    assert t["P"] == p
    assert t["y15"] == pytest.approx(np.log((6 + 0.5) / p))
    assert t["y15_close"] == pytest.approx(np.log(2 / p))
    assert t["ret15"] == pytest.approx(np.log((p - 2) / p))
    assert t["y_e4"] == pytest.approx(np.log(1.0 / p))  # bar t0+14 range 1.0 after edit
    assert np.isnan(ni.targets(m.drop(T0 - pd.Timedelta(minutes=1)), T0)["y60"])


def test_stage_c_uses_first_five_bars_only():
    m = bars(T0 - pd.Timedelta(minutes=5), 30)
    base = ni.stage_c(m, T0)
    later = m.copy()
    later.loc[T0 + pd.Timedelta(minutes=5), "high"] += 50
    assert ni.stage_c(later, T0) == base
    assert not ni.stage_c(m.drop(T0 + pd.Timedelta(minutes=2)), T0)["c_available"]


def _rows(t):
    return pd.DataFrame(
        [
            {
                "t0": t,
                "lead": "Nonfarm Payrolls",
                "n_releases": 1,
                "n_high": 1,
                "fomc": False,
                "fomc_sep": False,
                "non_usd": False,
                "events": ("Nonfarm Payrolls",),
            }
        ]
    )


def test_stage_a_has_no_look_ahead():
    m = bars(T0 - pd.Timedelta(days=3), 3 * 1440, step=0.001)
    hist = pd.DataFrame(
        {
            "lead": "Nonfarm Payrolls",
            "t0": T0 - pd.Timedelta(days=30) * np.arange(1, 10),
            "y60": np.arange(9.0),
        }
    )
    a = ni.stage_a(m, _rows(T0), hist)
    future = pd.concat([m, bars(T0, 600, price=1500, rng=40)[lambda d: ~d.index.isin(m.index)]])
    future = future.sort_index()
    hist_future = pd.concat(
        [
            hist,
            pd.DataFrame(
                {"lead": ["Nonfarm Payrolls"], "t0": [T0 - pd.Timedelta(minutes=30)], "y60": [99.0]}
            ),
        ]
    )
    b = ni.stage_a(future, _rows(T0), hist_future)
    pd.testing.assert_frame_equal(a, b)
    assert a.past_median_y60.iloc[0] == 4.0 and not a.no_history.iloc[0]
    assert a.hour_ny.iloc[0] == 8.5 and a.weekday.iloc[0] == 4


def test_stage_a_needs_eight_past_outcomes():
    m = bars(T0 - pd.Timedelta(days=2), 2 * 1440)
    hist = pd.DataFrame(
        {"lead": "Nonfarm Payrolls", "t0": T0 - pd.Timedelta(days=30) * np.arange(1, 8), "y60": 1.0}
    )
    a = ni.stage_a(m, _rows(T0), hist)
    assert a.no_history.iloc[0] and np.isnan(a.past_median_y60.iloc[0])


def test_surprise_z_past_only_and_net_sign():
    times = pd.date_range("2014-01-03 13:30", periods=10, freq="28D", tz="UTC")
    surprises = [1, -1, 2, -2, 1, -1, 2, -2, 3, 100]
    rows = []
    for t, s in zip(times, surprises, strict=True):
        rows.append([t, "USD", "Nonfarm Payrolls", 3, 200 + s, 200])
        rows.append([t, "USD", "Unemployment Rate", 3, 5 + s / 10, 5])
    z = ni.surprise_z(cal(rows))
    nfp = z[z.event.eq("Nonfarm Payrolls")].reset_index(drop=True)
    assert nfp.z.iloc[:8].isna().all()
    sd8 = np.std([1, -1, 2, -2, 1, -1, 2, -2], ddof=1)
    assert nfp.z.iloc[8] == pytest.approx(3 / sd8)
    r = pd.DataFrame(
        [
            {
                "t0": times[8],
                "lead": "Nonfarm Payrolls",
                "events": ("Nonfarm Payrolls", "Unemployment Rate"),
            }
        ]
    )
    b = ni.stage_b(r, z).iloc[0]
    assert b.z_net_usd == pytest.approx(0.0)  # +1*z + (-1)*z with equal z
    assert b.z_lead == pytest.approx(3 / sd8)


def test_placebo_same_ny_clock_across_dst():
    t = pd.Timestamp("2015-03-13 12:30", tz="UTC")  # 08:30 EDT, a week after the DST change
    c = cal([[t - pd.Timedelta(weeks=2) + pd.Timedelta(hours=1, minutes=10), "USD", "X", 2, 1, 1]])
    p = ni.placebo_times(_rows(t), c).set_index("weeks")
    assert p.loc[1, "t0"] == pd.Timestamp("2015-03-06 13:30", tz="UTC")  # 08:30 EST
    assert p.loc[1, "clean"] and not p.loc[2, "clean"]


def test_walk_forward_has_thirteen_windows_and_embargo():
    folds = ni.walk_forward("2018-01-01", "2024-07-01")
    assert len(folds) == 13 and folds[-1].test_end == pd.Timestamp("2024-07-01", tz="UTC")
    f = folds[0]
    t0 = pd.Series(pd.to_datetime(["2017-12-30 22:00", "2017-12-30 23:30"], utc=True))
    assert ni.in_train(t0, f).tolist() == [True, False]


def test_build_end_to_end_on_synthetic_data():
    days = pd.date_range("2015-01-02 13:30", periods=12, freq="7D", tz="UTC")
    m = pd.concat([bars(d - pd.Timedelta(days=1, hours=2), 1440 + 240) for d in days])
    m = m[~m.index.duplicated()].sort_index()
    c = cal(all_leads() + [[d, "USD", "Initial Jobless Claims", 3, 300, 290] for d in days])
    frame, counts = ni.build(m, c, "2015-01-01", "2015-04-01")
    assert len(frame) == 12 and frame.ok.all()
    assert {"y15", "y60", "log_rv_hour", "z_net_usd", "c_log_range5"} <= set(frame.columns)
    assert sum(counts["clusters"].values()) == 12


def test_count_uses_timestamps_only_and_matches_build():
    days = pd.date_range("2015-01-02 13:30", periods=12, freq="7D", tz="UTC")
    m = pd.concat([bars(d - pd.Timedelta(days=1, hours=2), 1440 + 240) for d in days])
    m = m[~m.index.duplicated()].sort_index()
    c = cal(all_leads() + [[d, "USD", "Initial Jobless Claims", 3, 300, 290] for d in days])
    m = m.drop(index=days[0] + pd.Timedelta(minutes=1))  # one release loses its +1 minute bar
    stamps = pd.DataFrame(index=m.index)  # no prices at all
    counts = ni.count(stamps, c, "2015-01-01", "2015-04-01")
    frame, _ = ni.build(m, c, "2015-01-01", "2015-04-01")
    assert sum(counts["clusters"].values()) == 12
    assert sum(counts["pass_g3"].values()) == int(frame.ok.sum()) == 11
    assert counts["usable_y60"] == 11
