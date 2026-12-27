"""Score configuration v2 (step E2c): each change from v1 has a test here (A1-A4, B1-B7); the
detector structure (C1, C2) is tested in test_engine_detectors.py. score_v2.toml is kept as the
record since step E3b (the engine uses score_v3, tested in test_score_v3.py)."""

import os
import random
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import pytest

from app.trader.engine import evaluate
from app.trader.engine import features as f
from app.trader.engine.config import (
    V1_PATH,
    V2_PATH,
    default_engine_config,
    file_hash,
    load_engine_config,
)
from app.trader.engine.report import ENGINE_VERSION
from app.trader.engine.score import points, rule_score
from app.trader.engine.stats import quantile
from app.trader.market import spread_stats as ss
from app.trader.news import load_calendar
from tests.trader.engine_support import history, inputs, shipped_settings, trade

CONFIG = load_engine_config(V2_PATH)
SPECS = CONFIG.score["features"]
DOCS = Path(__file__).resolve().parents[2] / "docs" / "trader"
V1_SHA256 = "5caadde64ddb37c4acc415802dbf52932ed28d77c456f4f9278778aa277136b1"
V2_SHA256 = "1f1828380880525641d07ea5f3106e790b15456152d585a969f2a3554366dfcf"
PRIVATE = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")


# --- the files ---------------------------------------------------------------------------------


def test_v1_and_v2_are_kept_unchanged():
    assert file_hash(V1_PATH.read_bytes()) == V1_SHA256
    assert load_engine_config(V1_PATH).version == "score_v1"
    assert CONFIG.version == "score_v2" and CONFIG.sha256 == V2_SHA256
    assert default_engine_config().version == "score_v3"
    assert ENGINE_VERSION == "trader-eval/0.4"


def test_the_docs_record_the_v2_hash():
    assert CONFIG.sha256 in (DOCS / "features.md").read_text(encoding="utf-8")


def test_detector_values_are_marked_provisional():
    text = (V1_PATH.parent / "score_v2.toml").read_text(encoding="utf-8")
    for key in (
        "martingale_volume_multiple",
        "martingale_min_steps",
        "martingale_min_episodes",
        "martingale_min_escalation",
        "grid_min_groups",
        "revenge_risk_multiple",
        "burst_multiple",
        "tilt_daily_loss",
        "no_stop_strength_scale",
        "stop_moved_strength_share",
    ):
        line = next(x for x in text.splitlines() if x.startswith(key))
        assert "provisional, calibrated in E3" in line, key
    d = CONFIG.detectors
    assert (d["martingale_volume_multiple"], d["martingale_min_steps"]) == (1.5, 2)
    assert (d["martingale_min_episodes"], d["martingale_min_escalation"]) == (3, 0.25)
    assert (d["grid_min_unprotected"], d["grid_risk_multiple"], d["grid_min_groups"]) == (2, 2.0, 2)
    assert CONFIG.score["caps"]["martingale"] == 40


# --- A1, A2: the spread -------------------------------------------------------------------------


def test_quantiles_from_counts_match_the_engine_quantile():
    rng = random.Random(7)
    values = [rng.randint(5, 60) for _ in range(501)]
    counts = Counter(values)
    for q in (0.0, 0.1, 0.5, 0.9, 1.0):
        assert ss.quantile_from_counts(counts, q) == pytest.approx(quantile(values, q))
    assert ss.quantile_from_counts(Counter([3, 5]), 0.5) == 4


def minutes(day: date, hour: int = 12) -> float:
    return (datetime(day.year, day.month, day.day, hour) - ss.EPOCH).total_seconds() / 60


def test_aggregates_by_year_and_month_and_the_break():
    days = [date(2022, 12, 30)] * 3 + [date(2023, 1, 2)] * 2
    spreads = [0.30, 0.25, 0.25, 0.10, 0.12]
    rows = {r.period: r for r in ss.rows(ss.counts_by(map(minutes, days), spreads, 0.01), 0.01)}
    assert set(rows) == {"2022", "2022-12", "2023", "2023-01"}
    assert (rows["2022-12"].bars, rows["2022-12"].median) == (3, 0.25)
    assert rows["2022-12"].p90 == pytest.approx(0.29)  # .25 .25 .30: position 1.8
    assert rows["2023"].median == pytest.approx(0.11)
    assert ss.change_point([0.3, 0.31, 0.29, 0.3, 0.12, 0.1, 0.11]) == 4


def test_the_reference_spread_comes_from_the_training_period_only():
    # bars after 2022 (or before the start) with huge spreads change nothing
    inside = [(date(2016, 1, 19), 0.26), (date(2019, 6, 1), 0.25), (date(2022, 12, 31), 0.27)]
    outside = [(date(2016, 1, 18), 9.0), (date(2023, 1, 1), 9.0), (date(2025, 5, 5), 9.0)]
    bars = inside + outside
    value, n = ss.reference_spread(
        [minutes(d) for d, _ in bars],
        [s for _, s in bars],
        0.01,
        date(2016, 1, 19),
        date(2022, 12, 31),
    )
    assert (value, n) == (0.26, 3)
    s = CONFIG.features
    assert (s["reference_spread_from"], s["reference_spread_to"]) == ("2016-01-19", "2022-12-31")
    assert s["reference_spread"] == round(s["reference_spread"], 2) > 0


@pytest.mark.skipif(not PRIVATE, reason="needs TRADER_ANALYSIS_PRIVATE_DIR")
def test_the_shipped_reference_spread_and_break_on_the_pinned_export():
    from app.trader.ledger import load_config
    from app.trader.market import FxProCsvSource

    market = load_config().market
    source = FxProCsvSource.pinned(Path(PRIVATE), market)
    times, spreads = source.spread_columns()
    s = CONFIG.features
    start = date.fromisoformat(s["reference_spread_from"])
    end = date.fromisoformat(s["reference_spread_to"])
    assert (
        ss.reference_spread(times, spreads, market["point"], start, end)[0] == s["reference_spread"]
    )
    months = [r for r in ss.rows(ss.counts_by(times, spreads, market["point"]), market["point"])]
    months = [r for r in months if len(r.period) == 7]
    assert months[ss.change_point([r.median for r in months])].period == "2023-10"


# --- A3: news series ----------------------------------------------------------------------------


def test_news_counts_the_same_series_in_every_year():
    series = set(CONFIG.features["news_series"])
    assert series == {"US_NFP", "US_CPI", "US_FOMC_STATEMENT", "US_GDP_ADV", "US_PCE"}
    assert "US_FOMC_PRESSER" not in series
    calendar = load_calendar()
    for year in range(2016, 2027):
        present = {
            e.code for e in calendar.events if e.time_utc.year == year and e.importance == "High"
        }
        assert present & series == series, year


# --- A4: sessions on local clocks ---------------------------------------------------------------


SESSIONS = CONFIG.features["sessions"]


@pytest.mark.parametrize(
    "utc, expected",
    [
        # US DST starts 8 March 2026, UK DST 29 March: between them New York opens an hour earlier
        (datetime(2026, 3, 6, 12, 30), "london"),  # NY 07:30 EST
        (datetime(2026, 3, 9, 12, 30), "london_new_york_overlap"),  # NY 08:30 EDT
        (datetime(2026, 3, 27, 7, 30), "asia"),  # London 07:30 GMT
        (datetime(2026, 3, 30, 7, 30), "london"),  # London 08:30 BST
        (datetime(2026, 3, 27, 16, 30), "london_new_york_overlap"),  # London 16:30 GMT
        (datetime(2026, 3, 30, 16, 30), "new_york"),  # London 17:30 BST, NY 12:30
        # UK DST ends 25 October 2026, US DST 1 November
        (datetime(2026, 10, 23, 7, 30), "london"),  # London 08:30 BST
        (datetime(2026, 10, 26, 7, 30), "asia"),  # London 07:30 GMT
        (datetime(2026, 10, 30, 21, 30), "late"),  # NY 17:30 EDT
        (datetime(2026, 11, 2, 21, 30), "new_york"),  # NY 16:30 EST
        (datetime(2026, 11, 2, 4, 30), "late"),  # NY 23:30 EST the day before
        (datetime(2026, 11, 2, 5, 30), "asia"),  # NY 00:30 EST
    ],
)
def test_sessions_follow_each_exchange_through_both_dst_changes(utc, expected):
    assert f.session_of(utc, SESSIONS) == expected


# --- B1, B2: descriptive features ---------------------------------------------------------------


def test_style_and_sample_size_features_are_descriptive():
    for name in ("edge_pvalue", "planned_rr_median", "tp_hit_rate", "win_rate", "realised_payoff"):
        assert name not in SPECS, name
    assert "expectancy_r" in SPECS and "profit_factor" in SPECS
    assert CONFIG.features["min_weeks"] == 4  # edge_pvalue keeps its 4-week rule


# --- B3: risk_cv --------------------------------------------------------------------------------


def fixed_risk_trader(count: int = 30) -> list:
    """Risks exactly 1% of a $10,000 balance on every trade: stop distances 5, 10, 20 and 25
    points, so the lot is 0.2, 0.1, 0.05 and 0.04; every trade closes flat."""
    trades = []
    for i in range(count):
        distance = (5, 10, 20, 25)[i % 4]
        volume = 100 / (distance * 100)
        trades.append(trade(i, start=1440 * i, volume=volume, sl=2000 - distance, tp=2050))
    return trades


def test_a_fixed_one_percent_trader_with_varying_lots_is_not_penalised():
    trades = fixed_risk_trader()
    x = inputs(trades, s=shipped_settings())
    assert f.risk_cv(x).value == pytest.approx(0.0, abs=1e-12)
    lots = [t.volume for t in trades]
    assert len(set(lots)) == 4  # the lot varies a lot; v1's lot_cv would not be 0
    assert points(0.0, SPECS["risk_cv"]["anchors"]) == 100
    e = evaluate(history(trades))
    assert e.features["risk_cv"].value == pytest.approx(0.0, abs=1e-12)
    assert e.detectors["martingale"].flag is False
    result = rule_score(e.features, e.detectors, len(trades), CONFIG.score, CONFIG.minimum)
    axes = {a.axis: a for a in result.axes}
    assert axes["discipline"].features["risk_cv"] == 100


def test_risk_cv_replaces_lot_cv_with_the_same_anchors():
    assert "lot_cv" not in SPECS
    assert SPECS["risk_cv"]["anchors"] == [[0.2, 100], [0.6, 50], [1.5, 0]]
    names = [spec.name for spec in f.FEATURES]
    assert "risk_cv" in names and "lot_cv" not in names


# --- B4, B6: anchors ----------------------------------------------------------------------------


def test_leverage_and_hour_entropy_anchors():
    assert SPECS["leverage_used_p95"]["anchors"] == [[10.0, 100], [40.0, 50], [150.0, 0]]
    assert points(18.0, SPECS["leverage_used_p95"]["anchors"]) > 80  # 0.01 lot on a small account
    assert SPECS["hour_entropy"]["anchors"] == [[0.6, 100], [0.8, 50], [0.95, 0]]
    # a trader who trades only the 13 London and New York hours, evenly: ln 13 / ln 24 = 0.807
    even = [1 if 7 <= h < 20 else 0 for h in range(24)]
    from app.trader.engine.stats import entropy01

    assert points(entropy01(even), SPECS["hour_entropy"]["anchors"]) > 45


# --- B5: the minimum ----------------------------------------------------------------------------


def test_the_minimum_is_ten_qualifying_observations():
    assert CONFIG.features["min_qualifying"] == 10 == CONFIG.minimum["no_score_below"]
    s = shipped_settings()
    nine = inputs([trade(i) for i in range(9)], s=s)
    ten = inputs([trade(i) for i in range(10)], s=s)
    assert "too few qualifying trades (9 of at least 10)" == f.no_sl_rate(nine).reason
    assert f.no_sl_rate(ten).value == 0.0


# --- B7: return concentration -------------------------------------------------------------------


def test_return_concentration_settings():
    s = CONFIG.features
    assert (s["top_winner_share"], s["min_winners"]) == (0.1, 20)
    anchors = SPECS["return_concentration"]["anchors"]
    assert anchors == [[0.35, 100], [0.6, 50], [0.9, 0]]
    assert points(0.1, anchors) == 100  # equal winners
