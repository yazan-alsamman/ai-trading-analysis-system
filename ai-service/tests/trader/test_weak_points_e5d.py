"""Step E5d (preregistration E5d-model-explanations-v1): the selection of model-explanation weak
points.

- descriptive groups (features.md) never become weak points but stay in the contributions;
- the delta formula on known values; the 5-point threshold and c < 0; ordering by delta;
- the slot rule, the mapping skip and the limit of 5 are unchanged;
- everything else is byte-identical to the E5c reference on fixed synthetic histories;
- the preregistration matches the module; frozen hashes; no lightgbm or sklearn at run time;
  core dependencies and Dockerfile as before E4a; the test split is never opened.
"""

import hashlib
import json
import math
import re
import tomllib
from pathlib import Path

import pytest

from app.trader import weak_points as W
from app.trader.engine import evaluate
from app.trader.final_score import default_layer_b, feature_values
from tests.trader import e5d_reference as REF
from tests.trader import test_weak_points_e5c as T5C
from tests.trader.test_api import sources  # noqa: F401
from tests.trader.test_weak_points import report_for

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "tools" / "trader_synth" / "config" / "preregistration_E5d.toml"
PREREG_SHA256 = "a040ee3df02570e84efd22db8c07ba6640463916b471b529cf4fa9b4de2a83eb"


def g(group, c, d):
    return {"group": group, "contribution": c, "delta": d}


def ids(items):
    return [x["id"] for x in items]


# --- A1: descriptive groups ---


def test_descriptive_groups_never_become_weak_points_but_stay_in_contributions():
    contrib = {"groups": [g(x, -3.0, 40.0) for x in W.EXCLUDED_GROUPS] + [g("tilt_score", -1, 9)]}
    assert ids(W.model_items(contrib, set(), {})) == ["model:tilt_score"]
    c = W.contributions(feature_values(evaluate(REF.histories()["bursts"]).features),
                        default_layer_b().model)  # fmt: skip
    assert {x["group"] for x in c["groups"]} == set(W.GROUPS)
    assert set(W.EXCLUDED_GROUPS) < set(W.GROUPS) and len(W.EXCLUDED_GROUPS) == 14


def test_the_excluded_list_is_the_descriptive_list_of_features_md():
    text = (ROOT / "docs" / "trader" / "features.md").read_text(encoding="utf-8")
    desc = set(re.findall(r"^\| (\w+) \|[^\n]*\| desc", text, re.M))
    profile = text[text.index("### Strategy profile (descriptive") : text.index("### Count")]
    desc |= set(re.findall(r"^\| (\w+) \|", profile, re.M)) - {"Feature"}
    assert set(W.EXCLUDED_GROUPS) == desc & set(W.GROUPS)
    assert {"style", "main_session"} <= set(W.EXCLUDED_GROUPS)
    assert desc - set(W.GROUPS) == {"edge_pvalue", "ea_share"}  # not Layer B inputs


# --- A2: delta and the threshold ---


def test_the_delta_formula_on_known_values():
    sig = lambda x: 1 / (1 + math.exp(-x))  # noqa: E731
    assert W.delta(0.0, -1.0) == pytest.approx(100 * (sig(1.0) - 0.5))  # 23.1059
    assert W.delta(0.0, -1.0) == pytest.approx(23.105857863)
    assert W.delta(2.0, -0.5) == pytest.approx(100 * (sig(2.5) - sig(2.0)))
    assert W.delta(-1.0, 0.4) == pytest.approx(100 * (sig(-1.4) - sig(-1.0)))
    assert W.delta(-1.0, 0.4) < 0
    assert W.delta(0.7, 0.0) == 0.0
    assert W.sigmoid(-800.0) == 0.0 and W.sigmoid(800.0) == 1.0  # no overflow


def test_contributions_carry_delta_for_every_group():
    c = W.contributions(feature_values(evaluate(REF.histories()["bursts"]).features),
                        default_layer_b().model)  # fmt: skip
    for x in c["groups"]:
        assert x["delta"] == pytest.approx(W.delta(c["logit"], x["contribution"]))
        assert (x["delta"] > 0) == (x["contribution"] < 0) or x["contribution"] == 0


def test_the_five_point_threshold_and_a_negative_contribution():
    contrib = {"groups": [g("tilt_score", -0.4, 4.99), g("max_drawdown", -0.5, 5.0),
                          g("no_sl_rate", 0.3, 6.0), g("profit_factor", -0.2, 5.5)]}  # fmt: skip
    assert ids(W.model_items(contrib, set(), {})) == ["model:profit_factor", "model:max_drawdown"]
    assert W.MODEL_MIN_POINTS == 5.0


def test_ordering_by_delta_not_by_contribution():
    contrib = {"groups": [g("tilt_score", -2.0, 6.0), g("max_drawdown", -0.6, 12.0),
                          g("risk_cv", -0.9, 12.0)]}  # fmt: skip
    got = W.model_items(contrib, set(), {})
    assert ids(got) == ["model:max_drawdown", "model:risk_cv", "model:tilt_score"]
    assert got[0]["delta"] == 12.0 and got[0]["advice_key"] == "model_max_drawdown"


# --- unchanged: slots, mapping skip, limit ---


def test_slot_rule_mapping_skip_and_limit_are_unchanged():
    contrib = {"groups": [g("no_sl_rate", -1.0, 20.0), g("tilt_score", -1.0, 15.0),
                          g("max_drawdown", -1.0, 10.0)]}  # fmt: skip
    got = W.model_items(contrib, {"detector:no_stop"}, {})
    assert ids(got) == ["model:tilt_score", "model:max_drawdown"]  # no_sl_rate mapped
    assert ids(W.model_items(contrib, {"detector:tilt"}, {})) == [
        "model:no_sl_rate",
        "model:max_drawdown",
    ]
    money = [{"id": f"segment:{k}", "detectors": [], "segments": []} for k in "abcd"]
    assert ids(W.fill(money, got)) == [*ids(money), "model:tilt_score"]
    assert len(W.fill(money * 2, got)) == 5 and W.MAX_REPORTED == 5


def test_everything_else_is_byte_identical_to_the_e5c_reference():
    want = json.loads(REF.PATH.read_text(encoding="utf-8"))
    assert REF.snapshots() == want


def test_the_report_carries_outcome_score_points_and_delta(sources):  # noqa: F811
    from app.trader.analysis.validate import validate_report

    r = report_for(sources)
    assert validate_report(r, "3") == [] and r["engine"]["version"] == "trader-eval/0.7"
    for w in r["weak_points"]["items"]:
        if w["kind"] == "model":
            assert w["evidence"]["outcome_score_points"] >= W.MODEL_MIN_POINTS
            assert w["evidence"]["group"] not in W.EXCLUDED_GROUPS
    c = r["scores"]["outcome_score"]["contributions"]
    if c is not None:
        assert all("delta" in x for x in c["groups"])


def test_score_type_band_grade_and_style_change_unchanged(sources, monkeypatch):  # noqa: F811
    T5C.test_e5c_leaves_score_type_band_grade_and_style_change_unchanged(sources, monkeypatch)


# --- registration and guards ---


def prereg():
    raw = PREREG.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == PREREG_SHA256
    return tomllib.loads(raw.decode("utf-8"))


def test_the_preregistration_matches_the_module():
    p = prereg()
    assert p["exclusion"]["excluded_groups"] == list(W.EXCLUDED_GROUPS)
    assert p["threshold"]["min_points"] == W.MODEL_MIN_POINTS
    assert p["preregistration"]["engine_version"] == "trader-eval/0.6.2"  # E5d; E8a2 is 0.6.3
    assert p["preregistration"]["not_yet_available"] == ["narrative"]  # E5d; E6 built it
    assert p["preregistration"]["e5c_preregistration_sha256"] == T5C.PREREG_SHA256


def test_frozen_hashes_runtime_imports_dependencies_and_no_test_split():
    from app.trader import final_score

    T5C.test_the_frozen_artifacts_keep_their_hashes()
    T5C.test_no_lightgbm_or_sklearn_no_test_split_and_dependencies_unchanged()
    p = prereg()["preregistration"]
    assert final_score.LAYER_B_RUNTIME_SHA256 == p["layer_b_runtime_sha256"]
