import numpy as np
import pandas as pd
import pytest

from app.research import news_run as nr
from app.scoring import volatility as vs


def test_holm_is_monotone_and_capped():
    adj = nr.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})
    assert nr.holm({"a": 0.9, "b": 0.8})["a"] == 1.0


def test_permute_z_shuffles_within_lead_only():
    f = pd.DataFrame(
        {
            "lead": ["A"] * 4 + ["B"] * 3,
            "z_lead": [1.0, 2, 3, 4, 10, 20, 30],
            "z_max_abs": [1.0, 2, 3, 4, 10, 20, 30],
            "z_net_usd": [1.0, 2, 3, 4, 10, 20, 30],
            "z_net_usd_abs": [1.0, 2, 3, 4, 10, 20, 30],
            "z_missing": [False] * 6 + [True],
        }
    )
    d = nr.permute_z(f, np.random.default_rng(0))
    assert sorted(d.z_lead[:4]) == [1, 2, 3, 4]
    assert sorted(d.z_lead[4:6]) == [10, 20] and d.z_lead[6] == 30
    assert (d.z_lead == d.z_net_usd).all()  # one draw moves a cluster's z features together


def test_m3_uses_only_days_before_the_cut_and_is_missing_before_two_am():
    days = pd.date_range("2020-01-01", "2020-03-31", freq="D")
    rng = np.random.default_rng(1)
    u = pd.DataFrame(rng.normal(size=(len(days), len(vs.M3))), index=days, columns=vs.M3)
    u["y"] = u[vs.M3[0]]
    cut = pd.Timestamp("2020-02-01", tz="UTC")
    t0 = pd.to_datetime(["2020-03-10 13:30", "2020-03-10 05:00"], utc=True)  # 08:30 / 00:00 NY
    frame = pd.DataFrame({"t0": t0})
    a = nr.with_m3(frame, u, cut)
    u2 = u.copy()
    u2.loc[u2.index >= "2020-01-31", "y"] = 1e6  # later outcomes must not move the fit
    b = nr.with_m3(frame, u2, cut)
    assert np.isfinite(a.m3[0]) and a.m3[0] == pytest.approx(b.m3[0])
    assert np.isnan(a.m3[1])


def test_run_refuses_the_lockbox(tmp_path):
    frame = pd.DataFrame({"t0": pd.to_datetime(["2026-01-12 13:30"], utc=True)})
    with pytest.raises(ValueError, match="lockbox"):
        nr.run(frame, None, None, None, tmp_path, 1, 1)
    (tmp_path / "run_result.json").write_text("{}")
    with pytest.raises(RuntimeError, match="read once"):
        nr.run(frame, None, None, None, tmp_path, 1, 1)
