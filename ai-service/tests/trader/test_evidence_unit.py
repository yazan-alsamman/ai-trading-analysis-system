"""The unit of evidence: trading days, not single trades, where observations are not independent."""

from datetime import date
from random import Random

import pytest

from app.trader.blocks import Blocks
from app.trader.profile import stats
from app.trader.rules.disposition import ratio_interval
from tests.trader.synthetic import CONFIG, T
from tests.trader.test_profile_cases import DAY, part, profile

SETTINGS = CONFIG.profile


def clustered():
    """Ten days with ten trades each; a day's trades are alike, days differ a lot."""
    values, days = [], []
    for d in range(10):
        centre = 10.0 * (d % 5 + 1)
        for k in range(10):
            values.append(centre + 0.1 * k)
            days.append(date(2026, 1, d + 1))
    return values, days


def test_a_day_block_bootstrap_is_wider_than_a_per_trade_one_on_clustered_data():
    values, days = clustered()
    by_trade = stats.median_interval(values, SETTINGS)
    by_day = stats.median_interval(values, SETTINGS, days)
    assert by_day[1] - by_day[0] > 2 * (by_trade[1] - by_trade[0])


def test_the_bootstrap_resamples_whole_days_and_is_repeatable():
    values, days = clustered()
    blocks = Blocks(values, days)
    draw = blocks.sample(Random(1))
    assert len(draw) == 100 and blocks.days == 10 and blocks.by_day
    # every drawn day comes whole: its ten values are together, in order
    for start in range(0, 100, 10):
        chunk = draw[start : start + 10]
        assert chunk == sorted(chunk) and chunk[-1] - chunk[0] == pytest.approx(0.9)
    assert stats.median_interval(values, SETTINGS, days) == stats.median_interval(
        values, SETTINGS, days
    )


def test_without_days_each_value_is_its_own_block_as_before():
    values = [float(i) for i in range(30)]
    assert Blocks(values).days == 30
    assert stats.median_interval(values, SETTINGS) == stats.median_interval(
        values, SETTINGS, list(range(30))
    )


def test_one_day_cannot_be_resampled_and_falls_back_to_single_observations():
    values = [float(i) for i in range(20)]
    blocks = Blocks(values, [date(2026, 1, 1)] * 20)
    assert not blocks.by_day
    low, high = stats.median_interval(values, SETTINGS, [date(2026, 1, 1)] * 20)
    assert low < high


def test_the_difference_and_the_ratio_intervals_resample_days_too():
    values, days = clustered()
    other = [v + 5 for v in values]
    per_trade = stats.difference_interval(values, other, SETTINGS)
    by_day = stats.difference_interval(values, other, SETTINGS, days, days)
    assert by_day[1] - by_day[0] > per_trade[1] - per_trade[0]
    rules = CONFIG.rules
    wide = ratio_interval(values, other, rules, days, days)
    narrow = ratio_interval(values, other, rules)
    assert wide[1] - wide[0] > narrow[1] - narrow[0]


def test_metrics_report_distinct_days_next_to_n_and_name_their_unit():
    """Two trades a day for 25 days: 50 trades but 25 days."""
    trades = []
    for d in range(25):
        trades += [T(d * DAY, d * DAY + 30, pnl=2.0), T(d * DAY + 60, d * DAY + 90, pnl=-1.5)]
    overall = profile(trades).overall
    holding = part(overall.style, "median holding")
    assert (holding.n, holding.n_effective, holding.unit_basis) == (50, 25, "trade")
    flagged = part(overall.labels["overtrading"], "share of days")
    assert (flagged.n, flagged.n_effective, flagged.unit_basis) == (25, 25, "day")
    for label in overall.labels.values():
        for metric in label.metrics:
            assert metric.unit_basis in ("trade", "day", "episode")
            if metric.n_effective is not None:
                assert metric.n_effective <= max(metric.n + metric.excluded, 25)


def test_the_unit_of_each_metric_is_listed_in_the_profile_section():
    from datetime import datetime

    from app.trader.analysis import Sources, analyse_report
    from tests.trader.synthetic import report

    result = analyse_report(report([T(0, 30)]), Sources(None), CONFIG, datetime(2026, 12, 18))
    units = result["profile"]["evidence_units"]
    assert units["overtrading: share of days flagged by M06"] == "day"
    assert units["style: median holding minutes"] == "trade"
    assert units["escalation_after_losses: seconds to the next entry"] == "episode"
