"""Layer A (guide 8.1, decisions 70 and 72): anchors, monotonicity, caps, weight redistribution,
minimum trades, and a perfect and a worst hand-made trader."""

from dataclasses import replace

import pytest

from app.trader.engine import evaluate
from app.trader.engine.config import default_engine_config, file_hash
from app.trader.engine.detectors import Detection
from app.trader.engine.features import AXES, FEATURES, Feature
from app.trader.engine.score import points, rule_score
from tests.trader.engine_support import history, trade

CONFIG = default_engine_config()
SPECS = CONFIG.score["features"]


def score(features, detectors=None, trades=50):
    return rule_score(features, detectors or {}, trades, CONFIG.score, CONFIG.minimum)


def best(spec: dict) -> float:
    """The value at the anchor worth 100 points."""
    return next(x for x, y in spec["anchors"] if y == 100)


def midpoints() -> dict[str, Feature]:
    """Every scored feature at its middle anchor (50 points); descriptive ones unavailable."""
    found = {spec.name: Feature(None, "descriptive") for spec in FEATURES}
    for name, spec in SPECS.items():
        found[name] = Feature(spec["anchors"][1][0], None, 30)
    return found


def test_the_config_is_versioned_and_hashed():
    assert CONFIG.version == "score_v3"
    assert len(CONFIG.sha256) == 64
    assert file_hash(b"a\r\nb\n") == file_hash(b"a\nb\n")  # the same on every checkout
    assert CONFIG.score["axes"] == {
        "risk": 30,
        "discipline": 20,
        "psychology": 20,
        "entry_quality": 15,
        "performance": 15,
    }
    assert CONFIG.score["caps"]["martingale"] == 40
    assert CONFIG.score["caps"]["no_stop_majority"] == 50
    # the guide's anchors (8.1)
    assert SPECS["no_sl_rate"]["anchors"] == [[0.0, 100], [0.15, 50], [0.5, 0]]
    assert SPECS["risk_pct_median"]["anchors"] == [[0.01, 100], [0.03, 50], [0.08, 0]]
    assert SPECS["size_after_loss"]["anchors"] == [[1.0, 100], [1.4, 50], [2.0, 0]]
    assert SPECS["disposition_ratio"]["anchors"] == [[1.0, 100], [1.6, 50], [3.0, 0]]
    assert SPECS["max_drawdown"]["anchors"] == [[0.05, 100], [0.15, 50], [0.4, 0]]


def test_every_scored_feature_exists_on_its_axis():
    by_name = {spec.name: spec.axis for spec in FEATURES}
    for name, spec in SPECS.items():
        assert by_name[name] == spec["axis"] and spec["axis"] in AXES


def test_points_are_linear_between_anchors_and_held_beyond():
    anchors = [[0.0, 100], [0.15, 50], [0.5, 0]]
    assert points(-1, anchors) == 100
    assert points(0.075, anchors) == pytest.approx(75)
    assert points(0.15, anchors) == 50
    assert points(0.325, anchors) == pytest.approx(25)
    assert points(9, anchors) == 0
    rising = [[0.5, 0], [1.0, 50], [2.0, 100]]
    assert points(0.75, rising) == pytest.approx(25) and points(3, rising) == 100


@pytest.mark.parametrize("name", sorted(SPECS))
def test_a_worse_value_never_raises_the_score(name):
    # the anchors run one way: worse = the direction in which points fall
    anchors = SPECS[name]["anchors"]
    xs = [a[0] for a in anchors]
    ys = [a[1] for a in anchors]
    assert xs == sorted(xs) and len(set(xs)) == len(xs)
    assert ys == sorted(ys) or ys == sorted(ys, reverse=True)
    low, high = xs[0] - (xs[-1] - xs[0]), xs[-1] + (xs[-1] - xs[0])
    grid = [low + (high - low) * k / 200 for k in range(201)]
    if ys[0] < ys[-1]:
        grid.reverse()  # higher is better: walk downwards
    features, totals = midpoints(), []
    for x in grid:
        features[name] = Feature(x, None, 30)
        totals.append(score(features).total)
    assert all(b <= a + 1e-9 for a, b in zip(totals, totals[1:], strict=False))
    assert totals[0] > totals[-1]


def test_points_lost_add_up_to_what_the_total_misses():
    result = score(midpoints())
    assert result.total == pytest.approx(50)
    assert sum(item["points_lost"] for item in result.points_lost) == pytest.approx(50)
    first = result.points_lost[0]
    assert set(first) == {"feature", "axis", "points", "effective_weight", "points_lost"}


def test_weight_of_an_unavailable_axis_is_spread_in_proportion():
    features = midpoints()
    for name, spec in SPECS.items():
        if spec["axis"] == "entry_quality":
            features[name] = Feature(None, "no prices for the period")
        if spec["axis"] == "risk":
            features[name] = Feature(best(spec), None, 30)  # 100 points
    result = score(features)
    axes = {a.axis: a for a in result.axes}
    assert axes["entry_quality"].score is None and axes["entry_quality"].effective_weight == 0
    assert axes["risk"].effective_weight == pytest.approx(30 / 85)
    assert axes["discipline"].effective_weight == pytest.approx(20 / 85)
    assert axes["performance"].effective_weight == pytest.approx(15 / 85)
    # risk 100, every other available axis 50: (30 x 100 + 55 x 50) / 85
    assert result.total == pytest.approx((30 * 100 + 55 * 50) / 85)


def test_martingale_cap():
    features = {**midpoints()}
    for name, spec in SPECS.items():
        features[name] = Feature(
            spec["anchors"][0][0] if spec["anchors"][0][1] == 100 else spec["anchors"][-1][0],
            None,
            30,
        )  # all 100 points
    flagged = {"martingale": Detection(True, 1.0, 2, ("1", "2"))}
    result = score(features, flagged)
    assert result.total_before_caps == pytest.approx(100)
    assert result.total == 40
    assert result.caps_applied == [{"id": "martingale", "cap": 40, "binding": True}]
    assert result.points_lost[0] == {
        "feature": "cap:martingale",
        "axis": None,
        "points": None,
        "effective_weight": None,
        "points_lost": pytest.approx(60),
    }


def test_no_stop_majority_cap():
    features = midpoints()
    for name, spec in SPECS.items():
        best = spec["anchors"][0][0] if spec["anchors"][0][1] == 100 else spec["anchors"][-1][0]
        features[name] = Feature(best, None, 30)
    features["no_sl_rate"] = Feature(0.6, None, 30)  # above half -> at most 50
    result = score(features)
    assert result.total_before_caps > 50
    assert result.total == 50
    assert result.caps_applied[0]["id"] == "no_stop_majority"
    # exactly half is not "more than half"
    features["no_sl_rate"] = Feature(0.5, None, 30)
    assert score(features).caps_applied == []


def test_a_cap_below_the_total_does_not_bind():
    flagged = {"martingale": Detection(True, 1.0, 2, ())}
    features = midpoints()
    for name, spec in SPECS.items():
        worst = spec["anchors"][-1][0] if spec["anchors"][-1][1] == 0 else spec["anchors"][0][0]
        features[name] = Feature(worst, None, 30)
    result = score(features, flagged)
    assert result.total == pytest.approx(0)
    assert result.caps_applied == [{"id": "martingale", "cap": 40, "binding": False}]


def test_minimum_trades():
    assert score(midpoints(), trades=9).status == "not_scored"
    assert "fewer than 10" in score(midpoints(), trades=9).reason
    assert score(midpoints(), trades=9).total is None
    assert score(midpoints(), trades=10).confidence == "low"
    assert score(midpoints(), trades=29).confidence == "low"
    assert score(midpoints(), trades=30).confidence == "full"


def test_every_axis_unavailable_gives_no_score():
    result = score({spec.name: Feature(None, "x") for spec in FEATURES})
    assert result.status == "not_scored" and result.total is None


# --- whole histories -------------------------------------------------------------------------


def run(trades, **kw):
    e = evaluate(history(trades, **kw))
    return e, rule_score(e.features, e.detectors, len(trades), CONFIG.score, CONFIG.minimum)


def perfect():
    """40 days, one trade a day at 10:00: 0.05 lot (0.5% of the balance at risk), stop 10
    below, target 25 above (2.5 R); three wins (closed at the target, held 4 h), then two losses
    (closed at the stop, held 1 h), and again."""
    trades = []
    for day in range(40):
        win = day % 5 < 3
        trades.append(
            trade(
                day,
                start=day * 1440,
                hold=240 if win else 60,
                volume=0.05,
                exit=2025.0 if win else 1990.0,
                tp=2025.0,
            )
        )
    return trades


def worst():
    """37 trades without stops at every hour, sizes doubling inside losing streaks, quick
    re-entries after losses; the big win at the end of each streak hides the damage. Five
    sizes a streak, so that two steps clear 1.5 x the history's median volume (2 lots), as the
    v2 martingale rule (C1) asks."""
    trades, start, i = [], 0, 0
    cycle = ((0.5, 1990.0), (1.0, 1990.0), (2.0, 1990.0), (4.0, 1990.0), (8.0, 2010.0))
    for _cycle in range(7):
        for volume, exit in cycle:
            trades.append(
                trade(i, start=start, hold=50, volume=volume, exit=exit, sl=None, tp=None)
            )
            i += 1
            start += 55
        start += 37
    trades += [trade(i + k, start=start + 60 * k, volume=3.0, sl=None, tp=None) for k in range(2)]
    return trades


def test_a_perfect_trader_scores_near_the_top():
    e, result = run(perfect())
    assert result.status == "scored" and result.confidence == "full"
    assert result.total >= 95
    assert result.caps_applied == []
    # no prices: of the entry-quality axis only spread_cost_r is available (v2, A2: a constant
    # spread, no candles); 0.26 x 0.05 lot x 100 oz / $50 at risk = 0.026 R -> 100 points
    axes = {a.axis: a for a in result.axes}
    assert axes["entry_quality"].features == {"spread_cost_r": 100.0}


def test_a_worst_trader_is_capped_and_low():
    e, result = run(worst())
    assert e.detectors["martingale"].flag is True
    assert e.features["no_sl_rate"].value == 1.0
    ids = {c["id"] for c in result.caps_applied}
    assert ids == {"martingale", "no_stop_majority"}
    assert result.total <= 40
    assert result.total_before_caps < 50


def test_adding_no_stop_trades_never_raises_the_score():
    # guide 13.3: the same perfect history with more and more trades losing their stop
    base = perfect()
    totals = []
    for k in range(0, 40, 5):
        trades = [
            replace(t, sl_initial=None, sl_final=None) if i < k else t for i, t in enumerate(base)
        ]
        totals.append(run(trades)[1].total)
    assert all(b <= a + 1e-9 for a, b in zip(totals, totals[1:], strict=False))
    assert totals[-1] < totals[0]


def test_raising_the_size_never_raises_the_score():
    # guide 13.3: every volume x 1, x 2, x 4, x 8 (R unchanged, risk shares up)
    totals = []
    for k in (1, 2, 4, 8):
        trades = [replace(t, volume=t.volume * k, net_pnl=t.net_pnl * k) for t in perfect()]
        totals.append(run(trades)[1].total)
    assert all(b <= a + 1e-9 for a, b in zip(totals, totals[1:], strict=False))
    assert totals[-1] < totals[0]
