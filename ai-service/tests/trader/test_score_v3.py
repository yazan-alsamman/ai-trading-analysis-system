"""Score configuration v3 (step E3b): copied from v2 except the calibrated detector values, the two
v3 structures and return_concentration descriptive; the shipped detectors on the hand-made cases;
Layer A monotonicity and caps."""

import tomllib
from pathlib import Path

from app.trader.engine.config import (
    DEFAULT_PATH,
    V2_PATH,
    default_engine_config,
    file_hash,
    load_engine_config,
)
from app.trader.engine.derive import derive
from app.trader.engine.detectors import Detection, run_detectors
from app.trader.engine.features import FEATURES, Feature
from app.trader.engine.report import ENGINE_VERSION
from app.trader.engine.score import points, rule_score
from tests.trader.engine_support import history, trade
from tests.trader.test_detectors_v3 import doubling_trader

CONFIG = default_engine_config()
V2 = load_engine_config(V2_PATH)
DOCS = Path(__file__).resolve().parents[2] / "docs" / "trader"
V3_SHA256 = "20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e"
CHOSEN = {  # selection.json of step E3b (training only, pre-registered rule)
    "revenge_gap_minutes": 5,
    "revenge_risk_multiple": 2.0,
    "revenge_strength_scale": 0.4,
    "flag_min_episodes": 5,
    "martingale_volume_multiple": 2.0,
    "martingale_min_steps": 3,
    "martingale_min_episodes": 1,
    "martingale_min_escalation": 0.25,
    "grid_min_unprotected": 2,
    "grid_risk_multiple": 3.0,
    "grid_min_groups": 3,
    "burst_window_hours": 2,
    "burst_multiple": 8.0,
    "tilt_daily_loss": 0.01,
    "tilt_after_hours": 4,
    "no_stop_min_share": 0.7,
    "stop_moved_strength_share": 0.2,
}


def test_v3_is_the_engine_config_and_its_hash_is_recorded():
    assert DEFAULT_PATH.name == "score_v3.toml"
    assert CONFIG.version == "score_v3" and CONFIG.sha256 == V3_SHA256
    assert file_hash(DEFAULT_PATH.read_bytes()) == V3_SHA256
    assert ENGINE_VERSION == "trader-eval/0.4"
    assert V3_SHA256 in (DOCS / "features.md").read_text(encoding="utf-8")
    assert V3_SHA256 in (DOCS / "generator.md").read_text(encoding="utf-8")


def test_everything_else_is_copied_unchanged_from_v2():
    a = tomllib.loads(V2_PATH.read_text(encoding="utf-8"))
    b = tomllib.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
    assert a["minimum"] == b["minimum"] and a["features"] == b["features"]
    assert a["score"]["axes"] == b["score"]["axes"] and a["score"]["caps"] == b["score"]["caps"]
    v2_specs, v3_specs = a["score"]["features"], b["score"]["features"]
    assert set(v2_specs) - set(v3_specs) == {"return_concentration"}
    assert all(v3_specs[k] == v2_specs[k] for k in v3_specs)
    changed = {k for k in a["detectors"] | b["detectors"]
               if a["detectors"].get(k) != b["detectors"].get(k)}  # fmt: skip
    assert changed <= set(CHOSEN) | {"structure_version"}
    assert b["detectors"]["structure_version"] == 3
    assert {k: b["detectors"][k] for k in CHOSEN} == CHOSEN
    assert b["detectors"]["flag_min_strength"] == 0.5 and b["detectors"]["grid_min_positions"] == 3


def test_return_concentration_is_descriptive_in_v3():
    assert "return_concentration" not in CONFIG.score["features"]
    assert any(spec.name == "return_concentration" for spec in FEATURES)  # still reported


def shipped(trades):
    return run_detectors(derive(history(trades)), CONFIG.detectors, CONFIG.features)


def test_the_shipped_martingale_flags_the_doubling_trader():
    result = shipped(doubling_trader())["martingale"]
    assert result.flag is True and result.episodes == 3


def test_the_shipped_no_stop_ignores_two_forgotten_stops_in_300_trades():
    trades = [trade(i, start=60 * i, hold=10, net=10 if i % 2 else -10,
                    sl=None if i in (50, 200) else 1990.0) for i in range(300)]  # fmt: skip
    assert shipped(trades)["no_stop"].flag is False
    bare = [trade(i, net=10, sl=None if i % 10 else 1990.0) for i in range(30)]  # 27 of 30
    assert shipped(bare)["no_stop"].flag is True


# --- Layer A on v3 -------------------------------------------------------------------------------

SPECS = CONFIG.score["features"]


def at(rank: int) -> dict[str, Feature]:
    """Every scored feature at its anchor number ``rank`` (0 = first anchor)."""
    found = {spec.name: Feature(None, "descriptive") for spec in FEATURES}
    for name, spec in SPECS.items():
        found[name] = Feature(spec["anchors"][rank][0], None, 30)
    return found


def no_flags(**flags) -> dict[str, Detection]:
    names = ("revenge", "martingale", "grid", "overtrading", "tilt", "no_stop", "stop_moved_away")
    return {n: Detection(flags.get(n, False), 0.0, 0) for n in names}


def test_every_v3_anchor_curve_is_monotone():
    for name, spec in SPECS.items():
        xs = [x for x, _ in spec["anchors"]]
        ys = [y for _, y in spec["anchors"]]
        assert xs == sorted(xs), name
        assert ys == sorted(ys) or ys == sorted(ys, reverse=True), name
        grid = [xs[0] - 1 + k * (xs[-1] - xs[0] + 2) / 200 for k in range(201)]
        values = [points(x, spec["anchors"]) for x in grid]
        steps = [b - a for a, b in zip(values, values[1:], strict=False)]
        assert all(s >= -1e-9 for s in steps) or all(s <= 1e-9 for s in steps), name


def test_the_v3_total_moves_with_the_anchors_and_stays_in_range():
    totals = []
    for rank in (0, 1, 2):
        score = rule_score(at(rank), no_flags(), 50, CONFIG.score, CONFIG.minimum)
        assert 0 <= score.total <= 100
        totals.append(score.total)
    # first anchors: each feature's first point value (100 or 0 by curve direction); midpoints 50
    assert totals[1] == 50


def test_the_v3_caps():
    good = rule_score(at(0), no_flags(), 50, CONFIG.score, CONFIG.minimum)
    best = {n: Feature(next(x for x, y in s["anchors"] if y == 100), None, 30)
            for n, s in SPECS.items()}  # fmt: skip
    features = {spec.name: Feature(None, "descriptive") for spec in FEATURES} | best
    top = rule_score(features, no_flags(), 50, CONFIG.score, CONFIG.minimum)
    assert top.total == 100
    capped = rule_score(features, no_flags(martingale=True), 50, CONFIG.score, CONFIG.minimum)
    assert capped.total == 40 and capped.caps_applied[0]["binding"] is True
    bare = features | {"no_sl_rate": Feature(0.6, None, 30)}
    score = rule_score(bare, no_flags(), 50, CONFIG.score, CONFIG.minimum)
    assert score.total == 50 and score.caps_applied == [
        {"id": "no_stop_majority", "cap": 50, "binding": True}
    ]
    assert good.status == "scored"
