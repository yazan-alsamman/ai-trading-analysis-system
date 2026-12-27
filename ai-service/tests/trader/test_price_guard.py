"""Step E8a2 (after the test): the missing-price guard."""

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from app.trader import price_guard as G
from app.trader.engine import evaluate
from tests.trader import e8a2_reference as R
from tests.trader.e5d_reference import histories


@pytest.fixture(scope="module")
def hist():
    return histories()


def test_coverage_all_some_none_and_no_source(hist):
    h = hist["planted"]  # 40 trades
    assert G.coverage(R.priced(h)) == 1.0
    assert G.coverage(R.priced(h, share=0.5)) == 0.5
    assert G.coverage(R.priced(h, share=0.0)) == 0.0
    assert G.coverage(evaluate(h, None, None, R.CFG)) == 0.0  # no price source: no facts
    assert (
        G.coverage(replace(evaluate(h, None, None, R.CFG), history=replace(h, trades=()))) is None
    )


@pytest.mark.parametrize(
    "share, withheld", [(1.0, False), (0.9, False), (0.875, True), (0.0, True)]
)
def test_the_threshold(hist, share, withheld):
    g = G.check(R.priced(hist["planted"], share=share))
    assert g.withheld is withheld and g.coverage == pytest.approx(share)


def test_short_histories_are_never_withheld(hist):
    short = replace(hist["planted"], trades=hist["planted"].trades[:9])
    assert G.check(evaluate(short, None, None, R.CFG)).withheld is False


def test_with_prices_the_sections_are_byte_identical_to_e8a(hist):
    ref = json.loads(R.PATH.read_text(encoding="utf-8"))
    assert set(ref) == set(hist)
    assert any(r["scores"]["outcome_score"]["status"] == "scored" for r in ref.values())
    for name, h in hist.items():
        assert R.dumps(R.sections_now(R.priced(h))) == R.dumps(ref[name]), name


@pytest.fixture(scope="module")
def withheld(hist):
    return R.sections_now(R.priced(hist["bursts"], share=0.5))


def test_withheld_fields_and_reasons(withheld):
    o, f = withheld["scores"]["outcome_score"], withheld["scores"]["final_score"]
    assert (o["status"], o["reason"]) == ("withheld", "prices_unavailable")
    assert o["value"] is None and o["p_good"] is None
    assert o["contributions"] is None and o["price_coverage"] == 0.5
    assert (f["status"], f["reason"], f["value"], f["band"], f["grade"]) == (
        "withheld", "prices_unavailable", None, None, None)  # fmt: skip
    assert f["price_coverage"] == 0.5 and withheld["scores"]["confidence"] is None


def test_withheld_keeps_type_rule_score_money_weak_points_and_what_if(hist):
    for name, h in hist.items():
        out = R.sections_now(R.priced(h, share=0.0))
        if len(h.trades) < G.MIN_TRADES:
            continue
        t = out["trader_type"]
        assert t["status"] == "classified" and t["note"] == G.TYPE_NOTE and t["probabilities"]
        assert out["scores"]["rule_score"]["trades"] == len(h.trades)
        assert out["what_if"]
        assert all(w["kind"] != "model" for w in out["weak_points"]["items"])
        ref = R.sections_now(R.priced(h))
        money = [w for w in ref["weak_points"]["items"] if w["kind"] != "model"]
        assert [w for w in out["weak_points"]["items"]][: len(money)] == money, name


def test_not_withheld_has_no_extra_fields(hist):
    out = R.sections_now(R.priced(hist["planted"]))
    assert "note" not in out["trader_type"]
    assert "price_coverage" not in out["scores"]["outcome_score"]
    assert "price_coverage" not in out["scores"]["final_score"]


def test_the_route_without_a_price_source_withholds_and_validates():
    from app.trader import api
    from app.trader.analysis import Sources, validate_report
    from app.trader.engine.report_v3 import analyse_v3
    from app.trader.news import load_calendar
    from tests.trader.conftest import fixture_bytes

    report = analyse_v3(fixture_bytes("scenario_long_fxpro_demo.xlsx"),
                        Sources(None, load_calendar(), "none"), api.config())  # fmt: skip
    assert validate_report(report, "3") == []
    s = report["scores"]
    if s["rule_score"]["trades"] >= G.MIN_TRADES:
        assert s["outcome_score"]["status"] == s["final_score"]["status"] == "withheld"
        assert s["outcome_score"]["price_coverage"] == 0.0
        assert report["trader_type"]["note"] == G.TYPE_NOTE
    assert report["detectors"] and report["engine"]["version"] == "trader-eval/0.7"


def test_the_test_split_was_opened_once():
    folder = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    log = Path(folder, "results", "E8a", "openings.jsonl") if folder else None
    if log is None or not log.is_file():
        pytest.skip("the private opening log is not on this machine")
    assert len(log.read_text(encoding="utf-8").splitlines()) == 1


def test_frozen_model_hashes_runtime_imports_and_dependencies_unchanged():
    from tests.trader import test_weak_points_e5c as T5C

    T5C.test_the_frozen_artifacts_keep_their_hashes()
    T5C.test_no_lightgbm_or_sklearn_no_test_split_and_dependencies_unchanged()


def test_the_guard_imports_nothing_outside_the_trader_package():
    import ast

    tree = ast.parse(Path(G.__file__).read_text(encoding="utf-8"))
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert set(names) <= {"__future__", "dataclasses"}


def test_the_preregistration_matches_the_module():
    import tomllib

    from app.trader.engine.config import file_hash
    from app.trader.engine.report_v3 import ENGINE_VERSION

    path = (
        Path(__file__).resolve().parents[2] / "tools/trader_synth/config/preregistration_E8a2.toml"
    )
    raw = path.read_bytes()
    assert file_hash(raw) == "bdd24fdf00c5541ecfeca8ccd22a86e9a2c0bc97d71e04640a8c2522703144d8"
    p = tomllib.loads(raw.decode("utf-8"))
    assert p["guard"]["threshold"] == G.THRESHOLD
    assert p["preregistration"]["engine_version_after"] == "trader-eval/0.6.3"  # E6 is 0.7
    assert ENGINE_VERSION == "trader-eval/0.7"
