import numpy as np
import pandas as pd
import pytest

from app.research import news_models as nm

LEADS = ["Non-Farm Employment Change", "CPI m/m", "Retail Sales m/m"]


def clusters(start="2012-01-03", end="2016-01-01", seed=0):
    """A synthetic ``news-impact build`` table: y60 depends on the hour's realised volatility."""
    rng = np.random.default_rng(seed)
    t0 = pd.date_range(start, end, freq="2D", tz="UTC") + pd.Timedelta(hours=13, minutes=30)
    n = len(t0)
    rv = rng.normal(-7.0, 0.4, n)
    y = 0.8 * rv + 6.0 + rng.normal(0, 0.3, n)
    lead = rng.choice(LEADS, n)
    f = pd.DataFrame(
        {
            "t0": t0,
            "lead": lead,
            "ok": rng.random(n) > 0.02,
            "overlap_60": rng.random(n) < 0.02,
            "y60": y,
            "n_releases": rng.integers(1, 4, n),
            "n_high": rng.integers(1, 3, n),
            "fomc": False,
            "fomc_sep": False,
            "log_rv_hour": rv,
            "log_rv_prev_day": rv + rng.normal(0, 0.2, n),
            "log_atr_p": rv + rng.normal(0, 0.2, n),
            "spread_p": rng.random(n) * 1e-4,
            "hour_ny": 8.5,
            "weekday": t0.day_of_week,
            "non_usd": False,
        }
    )
    past = f.groupby("lead").y60.transform(lambda s: s.expanding().median().shift(1))
    count = f.groupby("lead").cumcount()
    f["past_median_y60"] = past.where(count >= 8)
    f["no_history"] = f.past_median_y60.isna()
    return f


def test_pinball_is_zero_at_the_truth_and_positive_otherwise():
    y = np.array([1.0, 2.0])
    assert np.allclose(nm.pinball(y, np.tile(y[:, None], 3)), 0)
    assert (nm.pinball(y, np.zeros((2, 3))) > 0).all()


def test_power_refuses_2024_data():
    f = clusters("2023-06-01", "2024-01-03")
    with pytest.raises(ValueError, match="development years only"):
        nm.development_losses(f)


def test_models_learn_and_power_reports_an_mde():
    f = clusters()
    losses = nm.development_losses(f, start="2015-01-01")
    assert losses.t0.min() >= pd.Timestamp("2015-01-01", tz="UTC")
    assert set(nm.MODELS) <= set(losses.columns) and losses[list(nm.MODELS)].notna().all().all()
    mean = losses[list(nm.MODELS)].mean()
    assert mean["B3"] < mean["B1"]  # volatility carries the signal here
    out = nm.power(losses, nm.Power(551, 27))
    assert out["candidate"] in ("QL", "QG") and out["best_baseline"] in ("B1", "B2", "B3")
    assert out["mde_absolute"] > 0 and out["e1_blocks"] == 27


def test_cqr_coverage_near_sixty_percent():
    f = nm.usable(clusters())
    train, test = f[f.t0 < "2015-01-01"], f[f.t0 >= "2015-01-02"]
    q = nm.predict("QG", train, test, sorted(f.lead.unique()))
    y = test.y60.to_numpy()
    assert (np.diff(q, axis=1) >= 0).all()
    assert 0.45 < ((y >= q[:, 0]) & (y <= q[:, 2])).mean() < 0.75
