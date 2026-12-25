"""Step E4e (preregistration E4e-style-change-v1): the style-change check and its evaluation tool.

- the rule on toy inputs (detected, same type, similar pair, one half unclear, below 0.5, under
  60 trades, the odd split);
- each half reuses the whole history's per-trade facts, keeps every trade's real balance and
  gives the same features as evaluating the half on its own;
- the whole-history outputs (type, scores, band) are unchanged by the check; determinism;
- the Wilson interval on known values; the evaluation tool never opens the test split and checks
  the E4d robustness manifest's hash; the frozen hashes.
"""

import inspect
import os
from pathlib import Path

import pytest

from app.trader import style_change as SC
from app.trader.analysis import validate_report
from app.trader.classifier import TraderClassifier
from app.trader.engine import evaluate
from app.trader.engine import report_v3 as RV3
from app.trader.engine.config import default_engine_config
from app.trader.engine.derive import derive
from tests.trader import synthetic as S
from tests.trader.test_final_score import config, history_of, made_up_trades, sources  # noqa: F401
from tools.trader_synth import e4e as E

PRIVATE = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
needs_private = pytest.mark.skipif(
    not PRIVATE or not Path(PRIVATE).is_dir(), reason="needs TRADER_ANALYSIS_PRIVATE_DIR"
)


def half(top, p=0.8, unclear=False):
    return {"top_class": top, "top_probability": p, "unclear": unclear}


@pytest.fixture(scope="module")
def setting():
    cfg = default_engine_config()
    return cfg, TraderClassifier.load()


# --- the rule on toy inputs ---


def test_the_rule_on_toy_inputs():
    assert SC.decide(half("conservative"), half("gambler")) == ("detected", None)
    assert SC.decide(half("gambler"), half("gambler")) == ("not_detected", "same_type")
    assert SC.decide(half("disciplined"), half("conservative")) == ("not_detected", "similar_pair")
    assert SC.decide(half("gambler"), half("novice")) == ("not_detected", "similar_pair")
    assert SC.decide(half("aggressive", unclear=True), half("novice")) == (
        "not_detected", "half_unclear")  # fmt: skip
    assert SC.decide(half("aggressive"), half("novice", 0.49)) == ("not_detected", "top_below_0_5")
    assert SC.decide(half("aggressive", 0.5), half("novice", 0.5)) == ("detected", None)
    # the first failing condition, in the registered order
    assert SC.decide(half("gambler", 0.3, True), half("gambler", 0.3)) == (
        "not_detected", "half_unclear")  # fmt: skip


def test_odd_counts_put_the_middle_trade_in_the_recent_half():
    assert SC.split_counts(60) == (30, 30)
    assert SC.split_counts(61) == (30, 31)
    early, recent = SC.halves(history_of(made_up_trades(61)))
    assert (len(early.trades), len(recent.trades)) == (30, 31)
    whole = history_of(made_up_trades(61)).trades
    assert early.trades + recent.trades == whole and early.trades[-1].open_time <= (
        recent.trades[0].open_time)  # fmt: skip


def test_under_60_trades_is_not_assessed(setting):
    cfg, clf = setting
    ev = evaluate(history_of(made_up_trades(59)), None, None, cfg)
    assert SC.style_change(ev, cfg.features, clf) == {
        "status": "not_assessed",
        "reason": "too_few_trades",
        "early": None,
        "recent": None,
    }


# --- halves ---


def test_each_half_keeps_every_trades_real_balance():
    history = history_of(made_up_trades(90))
    whole = derive(history, {}, default_engine_config().features)
    early, recent = SC.halves(history)
    s = default_engine_config().features
    d_early, d_recent = derive(early, {}, s), derive(recent, {}, s)
    assert d_early.balance_before == whole.balance_before[:45]
    assert d_recent.balance_before == whole.balance_before[45:]
    assert d_recent.balance_before_close == whole.balance_before_close[45:]
    added = [f for f in recent.cash_flows if f not in history.cash_flows]
    assert len(added) == 45 and all(f.kind == "adjustment" for f in added)
    assert len(recent.cash_flows) == 45 + len(history.cash_flows)


def test_halves_reuse_the_facts_and_match_a_direct_computation(setting):
    cfg, _ = setting
    history = history_of(made_up_trades(80))
    ev = evaluate(history, None, None, cfg)
    for h in SC.halves(history):
        reused = SC.half_features(ev, h, cfg.features)
        direct = evaluate(h, None, None, cfg)
        assert reused == {k: getattr(direct.features[k], "value", None) for k in reused}
        assert set(reused) == SC.INPUT_FEATURES


def test_the_check_is_deterministic(setting):
    cfg, clf = setting
    ev = evaluate(history_of(made_up_trades(120)), None, None, cfg)
    a = SC.style_change(ev, cfg.features, clf)
    assert a == SC.style_change(ev, cfg.features, clf)
    assert a["status"] in SC.STATUSES and a["reason"] in (None, *SC.REASONS)


def test_the_whole_history_outputs_are_unchanged_by_the_check(sources, monkeypatch):  # noqa: F811
    from datetime import UTC, datetime

    parsed = S.report(made_up_trades(130))
    when = datetime(2026, 12, 23, tzinfo=UTC)
    with_check = RV3.analyse_v3_report(parsed, sources, config(), generated_at=when, resamples=40)
    monkeypatch.setattr(RV3, "style_change", lambda *a, **k: SC.not_assessed())
    without = RV3.analyse_v3_report(parsed, sources, config(), generated_at=when, resamples=40)
    assert with_check["trader_type"]["style_change"]["status"] != "not_assessed"
    a, b = dict(with_check), dict(without)
    a["trader_type"] = {k: v for k, v in a["trader_type"].items() if k != "style_change"}
    b["trader_type"] = {k: v for k, v in b["trader_type"].items() if k != "style_change"}
    a.pop("narrative"), b.pop("narrative")  # E6: written from the style change too
    for key in ("engine",):
        a[key] = {k: v for k, v in a[key].items() if "second" not in k and "time" not in k}
        b[key] = {k: v for k, v in b[key].items() if "second" not in k and "time" not in k}
    assert a == b
    assert validate_report(with_check, "3") == [] and with_check["engine"]["version"] == (
        "trader-eval/0.7")  # fmt: skip


def test_the_schema_accepts_every_status():
    schema_section = {"status": "detected", "reason": None,
                      "early": {"top_type": "conservative", "top_probability": 0.71},
                      "recent": {"top_type": "gambler", "top_probability": 0.66}}  # fmt: skip
    from app.trader.analysis.validate import load_schema

    ref = load_schema("3")["$defs"]["trader_type"]["properties"]["style_change"]
    # jsonschema comes with the trader-notebooks extra (through nbformat), not with [dev]
    jsonschema = pytest.importorskip("jsonschema", reason="jsonschema is not installed")

    v = jsonschema.Draft202012Validator(ref)
    assert not list(v.iter_errors(schema_section))
    assert not list(v.iter_errors(SC.not_assessed()))
    assert list(v.iter_errors({**schema_section, "reason": "other"}))


# --- the evaluation tool ---


def test_wilson_on_known_values():
    p, lo, hi = E.wilson(5, 10)
    assert p == 0.5 and abs(lo - 0.2366) < 1e-4 and abs(hi - 0.7634) < 1e-4
    p, lo, hi = E.wilson(0, 10)
    assert p == 0.0 and lo == 0.0 and abs(hi - 0.2775) < 1e-4
    assert E.wilson(0, 0) == (None, None, None)


def test_the_e4e_tool_never_opens_the_test_split_and_is_registered():
    for module in (E, SC):
        source = inspect.getsource(module)
        assert '"test"' not in source and "'test'" not in source
    assert E.SPLIT == "validation" and "C.read_table(folder, SPLIT" in inspect.getsource(E)
    prereg = E.load_prereg()  # hash-checked
    assert prereg["rule"]["min_trades"] == SC.MIN_TRADES
    assert prereg["rule"]["top_probability_min"] == SC.TOP_PROBABILITY_MIN
    assert {frozenset(p) for p in prereg["rule"]["similar_pairs"]} == set(SC.SIMILAR_PAIRS)
    assert prereg["rule"]["not_detected_reasons"] == list(SC.REASONS)


def test_the_robustness_manifest_hash_is_verified(tmp_path):
    prereg = E.load_prereg()
    wrong = {"preregistration": {**prereg["preregistration"], "robustness_manifest_sha256": "0"}}
    with pytest.raises(ValueError, match="manifest"):
        E.robustness_folder(tmp_path, wrong)
    path = E.R.REPO_DATASETS / prereg["preregistration"]["robustness_dataset"] / "manifest.json"
    assert E._lf_sha256(path) == prereg["preregistration"]["robustness_manifest_sha256"]


def test_the_style_change_module_imports_only_the_served_models():
    source = inspect.getsource(SC)
    for banned in ("lightgbm", "sklearn", "joblib", "tools"):
        assert banned not in source


def test_metrics_on_toy_rows():
    import pandas as pd

    rob = pd.DataFrame({"drift": [True, True, True, False], "severity": ["medium", "heavy",
                        "heavy", "heavy"], "archetype": ["gambler", "conservative", "novice",
                        "revenge"], "second": ["revenge", "disciplined", "gambler", None],
                        "switched_after_closes": [10, 50, 90, None], "trades": [100] * 4,
                        "status": ["detected", "not_detected", "detected", "detected"],
                        "early_top": ["gambler", "x", "novice", "y"],
                        "recent_top": ["revenge", "x", "aggressive", "z"]})  # fmt: skip
    rows = {(r["severity"], r["position"], r["definition"]): r for r in E.recall_rows(rob)}
    allp = rows[("medium+heavy", "all", "all drift")]
    assert (allp["k"], allp["n"]) == (2, 3)
    excl = rows[("medium+heavy", "all", "excluding similar pairs")]
    assert (excl["k"], excl["n"]) == (1, 1)  # both conservative/disciplined and novice/gambler out
    assert rows[("heavy", "40-60%", "all drift")]["n"] == 1
    order = E.order_row(rob)
    assert (order["k"], order["n"]) == (1, 2)


# --- private checks ---


@needs_private
def test_with_prices_each_half_matches_a_direct_evaluation():
    from tools.trader_synth import robustness as R
    from tools.trader_synth.generator import history_from_trades

    private = Path(PRIVATE)
    R.init_worker(str(private))
    jobs = E.validation_jobs(private)
    trader_id, balance, rows, _ = min(jobs, key=lambda j: len(j[2]))
    history = history_from_trades(rows, balance, R.CTX["market"].prices, R.CTX["gcfg"])
    cfg, prices, cal = R.CTX["engine"], R.CTX["market"].prices, R.CTX["calendar"]
    ev = evaluate(history, prices, cal, cfg)
    assert ev.facts  # the price facts exist and are reused
    for h in SC.halves(history):
        direct = evaluate(h, prices, cal, cfg)
        reused = SC.half_features(ev, h, cfg.features)
        assert reused == {k: getattr(direct.features[k], "value", None) for k in reused}
