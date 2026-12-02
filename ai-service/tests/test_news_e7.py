import numpy as np
import pandas as pd

from app.research import news_e7 as e7
from app.research import news_models as nm


def _series(start, n, f):
    idx = pd.bdate_range(start, periods=n)
    return pd.Series([f(i) for i in range(n)], index=idx, dtype=float)


def _t0(*ts):
    return pd.Series(pd.to_datetime(list(ts), utc=True))


def test_read_fred_drops_dots(tmp_path):
    p = tmp_path / "g.csv"
    p.write_text("observation_date,GVZCLS\n2024-01-02,15.1\n2024-01-03,.\n2024-01-04,16\n")
    s = e7.read_fred(p)
    assert list(s.values) == [15.1, 16.0]


def test_previous_ny_day_is_used():
    gvz = _series("2024-01-01", 40, lambda i: 10.0 + i)
    dgs2 = _series("2024-01-01", 40, lambda i: 4.0 + 0.01 * i * (-1) ** i)
    table = e7.daily_table(gvz, dgs2)
    # 2024-02-07 13:30 UTC = 08:30 New York: the value of 2024-02-06, not 02-07
    out = e7.market_features(_t0("2024-02-07 13:30"), table)
    assert np.isclose(out.gvz_log.iloc[0], np.log(gvz.loc["2024-02-06"]))
    assert np.isclose(out.gvz_chg5.iloc[0], np.log(gvz.loc["2024-02-06"] / gvz.loc["2024-01-30"]))
    assert out.gvz_missing.iloc[0] == 0 and out.ust2y_missing.iloc[0] == 0


def test_monday_uses_friday():
    gvz = _series("2024-01-01", 40, lambda i: 10.0 + i)
    table = e7.daily_table(gvz, gvz)
    out = e7.market_features(_t0("2024-02-05 15:00"), table)  # Monday
    assert np.isclose(out.gvz_log.iloc[0], np.log(gvz.loc["2024-02-02"]))


def test_no_look_ahead_when_future_rows_are_appended():
    gvz = _series("2024-01-01", 60, lambda i: 12.0 + np.sin(i))
    dgs2 = _series("2024-01-01", 60, lambda i: 4.0 + 0.05 * np.cos(i))
    t0 = _t0("2024-02-20 13:30", "2024-03-01 19:00")
    before = e7.market_features(t0, e7.daily_table(gvz.loc[:"2024-02-29"], dgs2.loc[:"2024-02-29"]))
    after = e7.market_features(t0, e7.daily_table(gvz, dgs2))
    pd.testing.assert_frame_equal(before, after)


def test_stale_value_is_missing():
    gvz = _series("2024-01-01", 30, lambda i: 10.0 + i)
    table = e7.daily_table(gvz, gvz)
    last = gvz.index[-1]
    ok = e7.market_features(_t0(last + pd.offsets.BDay(4) + pd.Timedelta(hours=14)), table)
    stale = e7.market_features(_t0(last + pd.offsets.BDay(8) + pd.Timedelta(hours=14)), table)
    assert ok.gvz_missing.iloc[0] == 0
    assert stale.gvz_missing.iloc[0] == 1 and np.isnan(stale.gvz_log.iloc[0])


def test_lead_absz_uses_only_earlier_releases():
    ts = pd.to_datetime(["2024-01-05", "2024-02-02", "2024-03-08", "2024-04-05"], utc=True)
    ts = ts + pd.Timedelta(hours=13, minutes=30)
    z = pd.DataFrame({"ts_utc": ts, "event": "Nonfarm Payrolls", "z": [1.0, -2.0, 3.0, 10.0]})
    rows = pd.DataFrame({"t0": [ts[3], ts[2]], "lead": ["Nonfarm Payrolls"] * 2})
    out = e7.lead_absz(rows, z)
    assert np.isclose(out.lead_absz_3.iloc[0], 2.0)  # 1, 2, 3; not the release at t0
    assert out.lead_absz_missing.iloc[1] == 1  # only two earlier


def test_stage_e7_columns_extend_stage_a():
    a = nm.columns(pd.DataFrame(columns=["m3"]), "A")
    b = nm.columns(pd.DataFrame(columns=["m3"]), "E7")
    assert b[: len(a)] == a and b[len(a) :] == nm.E7_COLS


def test_e7_runs_on_synthetic_clusters():
    rng = np.random.default_rng(0)
    t0 = pd.Series(pd.date_range("2020-01-02 13:30", "2026-01-08 13:30", freq="5D", tz="UTC"))
    n = len(t0)
    data = pd.DataFrame({c: rng.normal(size=n) for c in nm.NUMERIC + nm.E7_COLS})
    for c in ("gvz_missing", "ust2y_missing", "lead_absz_missing", "no_history"):
        data[c] = 0.0
    data["t0"] = t0
    data["lead"] = rng.choice(["Nonfarm Payrolls", "CPI m/m"], size=n)
    data["y60"] = data.gvz_log * 0.5 + rng.normal(scale=0.3, size=n)
    out = e7.e7(data, None, "QL", ["Nonfarm Payrolls", "CPI m/m"])
    assert out["clusters"] > 0 and 0 < out["p_one_sided"] <= 1
    assert out["mean_loss"]["stage_A_E7"] < out["mean_loss"]["stage_A"]
