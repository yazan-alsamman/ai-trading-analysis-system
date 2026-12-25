"""Step E5c (preregistration E5c-weak-points-v2): weak points, Layer B contributions and what-if
aligned with decision 78 and the guide.

- the trend segment and its absence without prices; the hour blocks are gone; 15 trades;
- the unit is the engine's R (proxy risk for trades without a stop), with exclusions counted;
- the bootstrap p formula and its determinism; Benjamini-Hochberg at 0.05;
- the own net total and the -1% rule for segments and detectors; the starting balance before
  the first closed trade (also without an opening balance line);
- tier ordering and the limit of 5; contributions + intercept + offset = the Layer B logit,
  exactly; grouping of missing indicators and one-hots; the mapping skip;
- fixed 1% risk on a hand-made history (lot rounding, proxy risk, a no-risk trade, a deposit in
  the middle); the 30-minute rule; advice keys on every weak point and what-if;
- the score, type, band, grade and style change are unchanged; the preregistration matches the
  module; the test split is never opened; frozen hashes; no lightgbm or sklearn at run time.
"""

import hashlib
import inspect
import tomllib
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.trader import weak_points as W
from app.trader.classifier import input_columns, input_row
from app.trader.engine import evaluate
from app.trader.engine import report_v3 as RV3
from app.trader.engine.history import CashFlow
from app.trader.final_score import default_layer_b, feature_values
from tests.trader.test_api import sources  # noqa: F401
from tests.trader.test_weak_points import CFG, MONDAY, SETTINGS, hist, report_for, tr, without_time
from tools.trader_synth import e5c as E5C

ROOT = Path(__file__).resolve().parents[2]
PREREG = ROOT / "tools" / "trader_synth" / "config" / "preregistration_E5c.toml"
PREREG_SHA256 = "157181848da0e09b0a35ec222c155e7eb4aadf23448be6c6a09b49e6c6fd1b3d"
STATUSES = {d: ("unvalidated", None) for d in W.DETECTORS}


def ids(history, s):
    return [t.trade_id for t, m in zip(history.trades, s.members, strict=True) if m]


def segment(history, sid, facts=None, calendar=None):
    return {s.id: s for s in W.segments(history, SETTINGS, calendar, facts)}.get(sid)


def planted(n=40, short_pnl=-6.0, balance=10_000.0, shorts_every=2):
    """Longs win 4, shorts lose; every trade has a stop 10 points away (risk $10)."""
    trades = []
    for i in range(n):
        side = "sell" if i % shorts_every == 0 else "buy"
        trades.append(tr(i, MONDAY + timedelta(hours=3 * i), side=side,
                         pnl=short_pnl if side == "sell" else 4.0))  # fmt: skip
    return hist(trades, balance)


def analyse(history, layer_b=None):
    return W.analyse(evaluate(history, None, None, CFG), None, CFG, STATUSES, layer_b)


# --- A1: segments ---


def test_the_trend_segment_from_the_h1_slope_and_its_absence_without_prices():
    h = hist([tr(1, MONDAY), tr(2, MONDAY.replace(hour=1), side="sell"),
              tr(3, MONDAY.replace(hour=2)), tr(4, MONDAY.replace(hour=3))])  # fmt: skip
    f = SimpleNamespace
    facts = {"1": f(covered=True, slope=0.5), "2": f(covered=True, slope=0.5),
             "3": f(covered=True, slope=0.0), "4": f(covered=False, slope=-1.0)}  # fmt: skip
    aligned, counter = segment(h, "trend:aligned", facts), segment(h, "trend:counter", facts)
    assert ids(h, aligned) == ["1"] and ids(h, counter) == ["2"]
    assert [t.trade_id for t, d in zip(h.trades, aligned.defined, strict=True) if d] == ["1", "2"]
    assert segment(h, "trend:aligned") is None and segment(h, "trend:aligned", {}) is None


def test_the_hour_blocks_are_gone_and_the_decided_segments_remain():
    found = {s.id for s in W.segments(planted(), SETTINGS)}
    assert not any(s.startswith("hour_block") for s in found)
    for sid in ("session:london", "after_loss_15m", "with_initial_stop", "no_initial_stop",
                "hold:scalper", "direction:long", "weekday:mon", "volume:above_median",
                "day_after_large_loss", "weekend_hold"):  # fmt: skip
        assert sid in found, sid
    assert "friday_close" not in found


def test_every_segment_has_an_advice_key():
    for s in W.segments(planted(), SETTINGS):
        assert W.segment_advice(s.id).startswith("seg_")
    assert W.segment_advice("trend:counter") == "seg_trend_counter"
    assert W.detector_advice(["martingale", "tilt"]) == "det_emotional_burst"
    assert W.detector_advice(["no_stop", "martingale"]) == "det_martingale"


def test_eligibility_needs_15_segment_and_10_rest_trades():
    m = np.zeros(40, dtype=bool)
    m[:15] = True
    assert W.eligible(m, ~m)
    m[14] = False
    assert not W.eligible(m, ~m)
    m = np.ones(40, dtype=bool)
    m[:9] = False
    assert not W.eligible(m, ~m)  # rest 9
    assert W.MIN_SEGMENT_TRADES == 15 and W.MIN_REST_TRADES == 10


# --- A3: the unit and the test ---


def test_the_unit_is_the_engines_r_with_proxy_risk_and_counted_exclusions():
    h = planted()
    no_stop = hist([replace(t, sl_initial=None, sl_final=None) if i % 5 == 0 else t
                    for i, t in enumerate(h.trades)])  # fmt: skip
    e = evaluate(no_stop, None, None, CFG)
    r, has_r = W.r_values(e.derived)
    assert has_r.all()  # the stopless trades use the proxy risk (median stopped risk)
    assert r[0] == pytest.approx(no_stop.trades[0].net_pnl / 10.0)
    assert e.derived.proxy_used[0] is True
    results, excluded = W.test_segments(e, SETTINGS)
    short = next(s for s in results if s.id == "direction:short")
    assert short.mean_r == pytest.approx(-0.6) and short.rest_mean_r == pytest.approx(0.4)
    assert excluded == 0
    bare = hist([replace(t, sl_initial=None, sl_final=None) for t in h.trades])
    results, excluded = W.test_segments(evaluate(bare, None, None, CFG), SETTINGS)
    assert excluded == len(bare.trades) and results == []  # no stop, no proxy: no R


def test_the_bootstrap_p_formula_and_determinism():
    a, b = np.array([-1.0, 0.5, -0.2, -0.8, 0.1]), np.array([0.3, 0.9, -0.1, 0.4, 0.2, 0.6])
    seed = W.segment_seed("direction:short")
    rng = np.random.default_rng(seed)
    da = a[rng.integers(0, 5, size=(W.RESAMPLES, 5))].mean(axis=1)
    db = b[rng.integers(0, 6, size=(W.RESAMPLES, 6))].mean(axis=1)
    d, B = da - db, W.RESAMPLES
    want = min(1.0, 2 * min((np.sum(d >= 0) + 1) / (B + 1), (np.sum(d <= 0) + 1) / (B + 1)))
    assert W.bootstrap_p(a, b, seed) == pytest.approx(want)
    assert W.bootstrap_p(a, b, seed) == W.bootstrap_p(a, b, seed)
    assert W.bootstrap_p(-np.ones(20), np.ones(20), seed) == pytest.approx(2 / (B + 1))
    assert W.bootstrap_p(np.ones(20), np.ones(20), seed) == 1.0
    expected = int.from_bytes(hashlib.sha256(b"20261226:direction:short").digest()[:8], "big")
    assert seed == expected and W.RESAMPLES == 2000


def test_benjamini_hochberg_at_0_05():
    rejected, adjusted = W.benjamini_hochberg([0.01, 0.04, 0.03, 0.5])
    assert rejected == [True, False, False, False]  # 0.03 > 2 x 0.05 / 4? no: 0.03 > 0.025
    assert adjusted == pytest.approx([0.04, 0.05333333, 0.05333333, 0.5])
    rejected, _ = W.benjamini_hochberg([0.01, 0.02, 0.03, 0.5])
    assert rejected == [True, True, True, False]
    assert W.BH_Q == 0.05


# --- A5: money, the -1% rule and the starting balance ---


def test_a_planted_segment_is_reported_with_its_own_net_total():
    a = analyse(planted())
    short = next(w for w in a.money if w["id"] == "segment:direction:short")
    assert short["net_pnl"] == pytest.approx(20 * -6.0)
    assert short["net_pnl_share_of_start"] == pytest.approx(-0.012)
    assert short["relative_money"] == pytest.approx((-6.0 - 4.0) * 20)
    assert short["final_balance_without"] == pytest.approx(10_000 + 20 * 4.0)
    assert short["tier"] == "behavioural" and short["advice_key"] == "seg_direction_short"


def test_the_minus_one_percent_rule_drops_small_segments_and_detectors():
    a = analyse(planted(balance=100_000.0))  # -120 is -0.12%
    assert "segment:direction:short" in a.dropped_large
    assert all(w["net_pnl_share_of_start"] <= W.LARGE_SHARE for w in a.money)
    # detectors: the same rule, while the detectors section keeps its flags
    h = planted()
    e = evaluate(h, None, None, CFG)
    fake = SimpleNamespace(flag=True, trade_ids=frozenset(t.trade_id for t in h.trades[:2]))
    e.detectors["no_stop"] = fake
    a = W.analyse(e, None, CFG, STATUSES)
    assert "detector:no_stop" in a.dropped_large and e.detectors["no_stop"].flag is True


def test_the_starting_balance_is_the_balance_before_the_first_close():
    t1 = tr(1, MONDAY, close=MONDAY + timedelta(hours=5), pnl=50)
    t2 = tr(2, MONDAY.replace(hour=1), hold=30, pnl=-20)  # opened later, closed first
    deposit = CashFlow(MONDAY.replace(hour=1, minute=10), 500.0, "deposit")
    h = replace(hist([t1, t2], balance=1000.0), cash_flows=(deposit,))
    e = evaluate(h, None, None, CFG)
    assert W.starting_balance(e.derived) == pytest.approx(1500.0)
    # a custom-period report: the converter's anchor is the balance before the first row; no
    # opening balance line is needed
    later = replace(h, cash_flows=(replace(deposit, time=MONDAY.replace(hour=3)),))
    assert W.starting_balance(evaluate(later, None, None, CFG).derived) == pytest.approx(1000.0)
    unknown = replace(h, starting_balance=None)
    assert W.starting_balance(evaluate(unknown, None, None, CFG).derived) is None


# --- A6: tiers and the limit ---


def test_behavioural_first_then_calendar_then_model_at_most_five():
    def w(i, tier, net):
        return {"id": i, "tier": tier, "net_pnl": net, "detectors": [], "segments": []}

    money = W.rank([w("segment:session:asia", "calendar", -900), w("segment:hold:swing",
                    "behavioural", -100), w("detector:revenge", "behavioural", -300),
                    w("segment:weekday:mon", "calendar", -200)])  # fmt: skip
    assert [x["id"] for x in money] == [
        "detector:revenge",
        "segment:hold:swing",
        "segment:session:asia",
        "segment:weekday:mon",
    ]
    model = [{"id": f"model:{k}"} for k in "abc"]
    assert [x["id"] for x in W.fill(money, model)][-1] == "model:a"
    assert len(W.fill(money, model)) == 5 and len(W.fill(money * 2, model)) == 5
    assert W.tier_of("weekday:fri") == "calendar" and W.tier_of("news_15m") == "behavioural"


# --- A7: contributions ---


def test_contributions_plus_intercept_and_offset_equal_the_layer_b_logit():
    layer_b = default_layer_b()
    e = evaluate(planted(), None, None, CFG)
    values = feature_values(e.features)
    c = W.contributions(values, layer_b.model)
    logit = float(layer_b.model.decision(input_row(values)[None, :])[0])
    total = c["intercept"] + c["offset"] + sum(g["contribution"] for g in c["groups"])
    assert total == pytest.approx(logit, abs=1e-12) and c["logit"] == pytest.approx(logit)
    assert c["offset"] == pytest.approx(0.6382383475996606)
    p = 1 / (1 + np.exp(-logit))
    assert layer_b.p_good(values) == pytest.approx(p)
    assert len(c["groups"]) == 44 == len(W.GROUPS)
    contribs = [g["contribution"] for g in c["groups"]]
    assert contribs == sorted(contribs)


def test_indicators_and_one_hots_join_their_group():
    cols = input_columns()
    assert W.group_of("no_sl_rate__missing") == "no_sl_rate"
    assert W.group_of("style=swing") == W.group_of("style__missing") == "style"
    assert {W.group_of(c) for c in cols} == set(W.GROUPS)
    model = SimpleNamespace(coef=np.zeros(len(cols)), intercept=0.0, offset=0.0,
                            transform=lambda x: np.ones_like(x))  # fmt: skip
    for k in ("main_session=asia", "main_session=late", "main_session__missing"):
        model.coef[cols.index(k)] = 1.0
    c = W.contributions({}, model)
    assert {g["group"]: g["contribution"] for g in c["groups"]}["main_session"] == 3.0


def test_model_weak_points_skip_a_group_mapped_to_a_reported_money_weak_point():
    contrib = {"groups": [{"group": "no_sl_rate", "contribution": -0.9},
                          {"group": "main_session", "contribution": -0.5},
                          {"group": "win_rate", "contribution": -0.3},
                          {"group": "tilt_score", "contribution": -0.2}]}  # fmt: skip
    got = E5C.model_items_e5c(contrib, {"detector:no_stop", "segment:session:asia"}, {})
    assert [g["id"] for g in got] == ["model:win_rate"]  # tilt above -0.25
    assert got[0]["advice_key"] == "model_win_rate" and W.MODEL_WORDING in got[0]["title"]
    got = E5C.model_items_e5c(contrib, set(), {})
    assert [g["id"] for g in got] == ["model:no_sl_rate", "model:main_session", "model:win_rate"]
    assert set(W.MODEL_MAPPING) <= set(W.GROUPS)


# --- A9: what-if ---


def test_fixed_one_percent_risk_on_a_hand_made_history():
    t = [tr(1, MONDAY, hold=30, pnl=-10.0, vol=0.01),
         tr(2, MONDAY.replace(hour=1), hold=30, pnl=20.0, vol=0.02),
         tr(3, MONDAY.replace(hour=2), hold=30, pnl=5.0, vol=0.01),
         tr(4, MONDAY.replace(hour=3), hold=30, pnl=7.0, vol=0.01)]  # fmt: skip
    deposit = CashFlow(MONDAY.replace(hour=2, minute=45), 1000.0, "deposit")
    h = replace(hist(t, balance=1000.0), cash_flows=(deposit,))
    risk = [10.0, 13.0, None, 10.0]  # trade 2: a proxy risk; trade 3: none
    out, affected, no_risk = W.fixed_risk_replay(SimpleNamespace(history=h, risk=risk))
    v = [x.volume for x in out.trades]
    # 1: 0.01 x 1000 / 10 = 1 lot per 1 lot of risk -> 0.01 x 1 = 0.01 (k = 1, unchanged)
    assert v[0] == 0.01 and out.trades[0].net_pnl == -10.0
    # 2: E = 990; lot = 0.02 x 0.01 x 990 / 13 = 0.01523 -> 0.02 (k = 1)
    assert v[1] == 0.02
    assert v[2] == 0.01 and out.trades[2].net_pnl == 5.0 and no_risk == 1
    # 4: after the deposit E = 990 + 20 + 5 + 1000 = 2015; lot = 0.01 x 0.01 x 2015 / 10
    # = 0.02015 -> 0.02, k = 2
    assert v[3] == 0.02 and out.trades[3].net_pnl == pytest.approx(14.0)
    assert affected == 1
    huge = SimpleNamespace(history=h, risk=[0.0001, 13.0, None, 10.0])
    assert W.fixed_risk_replay(huge)[0].trades[0].volume == W.MAX_LOT
    tiny = SimpleNamespace(history=h, risk=[1e9, 13.0, None, 10.0])
    assert W.fixed_risk_replay(tiny)[0].trades[0].volume == W.MIN_LOT


def test_no_trade_within_30_minutes_after_a_loss():
    t0 = MONDAY.replace(hour=10)
    h = hist([tr(1, t0, hold=10, pnl=-5),                   # closes at 10:10
              tr(2, t0 + timedelta(minutes=40)),            # 30 min after: removed
              tr(3, t0 + timedelta(minutes=41), hold=5, pnl=-1),  # 31 min after: kept
              tr(4, t0 + timedelta(minutes=50)),            # 4 min after 3 closed: removed
              tr(5, t0 + timedelta(minutes=77)),            # 31 min after 3: kept
              tr(6, t0 + timedelta(minutes=90), hold=5, pnl=2),
              tr(7, t0 + timedelta(minutes=96))])  # after a win: kept  # fmt: skip
    assert W.after_loss_ids(h) == {"2", "4"}
    assert W.WHAT_IF_AFTER_LOSS_MINUTES == 30


def test_the_what_if_list_has_both_rules_with_advice_keys():
    e = evaluate(planted(), None, None, CFG)
    rows = W.what_if_rules(e, SETTINGS)
    assert [r["rule"] for r in rows] == ["fixed_1pct_risk", "no_trade_30min_after_loss"]
    for r in rows:
        assert r["advice_key"] == W.WHAT_IF_ADVICE[r["rule"]] and r["status"] == "computed"
        assert r["note"] == "estimate: other trades assumed unchanged"
    assert rows[0]["approximation"] is True and rows[0]["trades_unchanged_no_risk"] == 0
    assert rows[1]["net_pnl_before"] == pytest.approx(20 * 4.0 - 20 * 6.0)
    none = W.what_if_rules(evaluate(replace(planted(), starting_balance=None)), SETTINGS)
    assert {r["reason"] for r in none} == {"no_balance"}


# --- the report ---


def test_e5c_leaves_score_type_band_grade_and_style_change_unchanged(sources, monkeypatch):  # noqa: F811
    with_wp = report_for(sources)
    monkeypatch.setattr(RV3, "weak_points", lambda *a, **k: {"weak_points": {},
                        "contributions": None, "what_if": []})  # fmt: skip
    without_wp = report_for(sources)
    for key in with_wp:
        if key in ("weak_points", "what_if", "header", "narrative"):  # narrative: from these
            continue
        if key == "scores":
            a, b = dict(with_wp[key]), dict(without_wp[key])
            a["outcome_score"] = {k: v for k, v in a["outcome_score"].items()
                                  if k != "contributions"}  # fmt: skip
            b["outcome_score"] = {k: v for k, v in b["outcome_score"].items()
                                  if k != "contributions"}  # fmt: skip
            assert a == b
            continue
        assert with_wp[key] == without_wp[key], key
    assert with_wp["trader_type"] == without_wp["trader_type"]  # incl. the style change


def test_the_report_carries_tiers_advice_keys_contributions_and_what_if(sources):  # noqa: F811
    from app.trader.analysis.validate import validate_report

    a, b = report_for(sources), report_for(sources)
    assert without_time(a) == without_time(b)
    assert validate_report(a, "3") == []
    assert a["engine"]["version"] == RV3.ENGINE_VERSION
    wp = a["weak_points"]
    assert len(wp["items"]) <= 5
    for w in wp["items"]:
        assert w["advice_key"] and w["tier"] in ("behavioural", "calendar", "model")
    for x in wp["rule_score"]:
        assert x["advice_key"] == f"rule_{x['feature']}"
    for r in a["what_if"]:
        assert r["advice_key"].startswith("whatif_")
    outcome = a["scores"]["outcome_score"]
    if outcome["status"] == "scored":
        c = outcome["contributions"]
        logit = np.log(outcome["p_good"] / (1 - outcome["p_good"]))
        total = c["intercept"] + c["offset"] + sum(g["contribution"] for g in c["groups"])
        assert total == pytest.approx(logit, abs=1e-4)


# --- registration and guards ---


def prereg():
    raw = PREREG.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == PREREG_SHA256
    return tomllib.loads(raw.decode("utf-8"))


def test_the_preregistration_matches_the_module():
    p = prereg()
    s, e, t = p["segments"], p["eligibility"], p["test"]
    assert (s["after_loss_minutes"], s["news_window_minutes"], s["large_loss_percentile"]) == (
        W.AFTER_LOSS_MINUTES, W.NEWS_WINDOW_MINUTES, W.LARGE_LOSS_PERCENTILE)  # fmt: skip
    assert s["hold_edges_minutes"] == list(W.HOLD_EDGES)
    assert (
        e["min_segment_trades"],
        e["min_rest_trades"],
        e["min_history_for_segments"],
        e["min_history_for_weak_points"],
    ) == (W.MIN_SEGMENT_TRADES, W.MIN_REST_TRADES, W.MIN_HISTORY_SEGMENTS, W.MIN_HISTORY)
    assert (t["resamples"], t["config_seed"], t["bh_q"]) == (W.RESAMPLES, W.CONFIG_SEED, W.BH_Q)
    assert p["stability"]["min_half_trades"] == W.MIN_HALF_TRADES
    assert p["impact"]["large_share"] == W.LARGE_SHARE
    assert p["ordering"]["max_reported"] == W.MAX_REPORTED
    assert p["model_explanation"]["threshold_log_odds"] == E5C.MODEL_THRESHOLD
    assert {k: tuple(v) for k, v in p["model_explanation"]["mapping"].items()} == W.MODEL_MAPPING
    w = p["what_if"]
    assert (w["risk_pct"], w["lot_step"], w["min_lot"], w["max_lot"], w["after_loss_minutes"]) == (
        W.RISK_PCT, W.LOT_STEP, W.MIN_LOT, W.MAX_LOT, W.WHAT_IF_AFTER_LOSS_MINUTES)  # fmt: skip
    assert p["advice_keys"]["segments"] == W.SEGMENT_ADVICE
    assert p["advice_keys"]["what_if"] == W.WHAT_IF_ADVICE
    assert p["preregistration"]["engine_version"] == "trader-eval/0.6.1"  # E5c; E5d is 0.6.2
    assert p["preregistration"]["not_yet_available"] == ["narrative"]  # E5c; E6 built it


def test_the_frozen_artifacts_keep_their_hashes():
    from app.trader import final_score
    from app.trader.engine.config import file_hash
    from tests.trader.test_robustness import test_the_frozen_artifacts_keep_their_hashes as frozen

    frozen()
    p = prereg()["preregistration"]
    assert final_score.LAYER_B_RUNTIME_SHA256 == p["layer_b_runtime_sha256"]
    cfg = ROOT / "app" / "trader" / "config" / "score_v3.toml"
    assert file_hash(cfg.read_bytes()) == p["score_config_sha256"]
    e5 = ROOT / "tools" / "trader_synth" / "config" / "preregistration_E5.toml"
    assert hashlib.sha256(e5.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == (
        p["e5_preregistration_sha256"])  # fmt: skip


def test_no_lightgbm_or_sklearn_no_test_split_and_dependencies_unchanged():
    from tests.trader import test_runtime_inference as RT

    source = inspect.getsource(W)
    for banned in ("lightgbm", "sklearn", "joblib", "tools.", "app.agent", "app.data", ".env",
                   "getenv", "os.environ", '"test"', "'test'"):  # fmt: skip
        assert banned not in source, banned
    RT.test_core_dependencies_and_dockerfile_are_as_before_e4a()
