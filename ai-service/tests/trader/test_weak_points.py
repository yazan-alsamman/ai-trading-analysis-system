"""Step E5 (preregistration E5-weak-points-v1): weak points and what-if.

- each segment definition on hand-made trades; eligibility limits; one currency unit (net P&L
  with commission and swap); permutation determinism; Benjamini-Hochberg on known p-values;
- a better-than-rest segment is never a weak point; the stability rule; the impact formula;
- tilt never shown alone; overlap and the 0.5 merges (detector-detector, segment-detector);
- the Layer A list and its skip by the mapping;
- what-if: skip on a hand-made history, none for profitable trades, the size cap rounds down;
- weak points leave the score, type, band and grade unchanged; schema; determinism;
- the preregistration matches the module; the test split is never opened; the robustness
  manifest hash is checked; frozen hashes; no lightgbm or sklearn; no .env file is read.
"""

import inspect
import os
import tomllib
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from app.trader.engine import report_v3 as RV3
from app.trader.engine.config import default_engine_config
from app.trader.engine.features import session_of
from app.trader.engine.history import History, Trade
from tests.trader.conftest import fixture_bytes
from tests.trader.test_api import sources  # noqa: F401
from tools.trader_synth import e5 as E5
from tools.trader_synth import weak_points_e5 as W

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
needs_private = pytest.mark.skipif(
    not PRIVATE or not Path(PRIVATE).is_dir(), reason="needs TRADER_ANALYSIS_PRIVATE_DIR"
)
MONDAY = datetime(2026, 3, 2)  # a Monday
CFG = default_engine_config()
SETTINGS = CFG.features


def tr(i, open_, hold=10.0, pnl=1.0, side="buy", vol=0.01, stop=True, known=True, comm=0.0,
       swap=0.0, close=None):  # fmt: skip
    close = close or open_ + timedelta(minutes=hold)
    sl = (3690.0 if side == "buy" else 3710.0) if stop else None
    return Trade(trade_id=str(i), side=side, volume=vol, open_time=open_, close_time=close,
                 entry_price=3700.0, exit_price=3700.0, initial_known=known,
                 sl_initial=sl if known else None, tp_initial=None,
                 sl_final=sl if known else None, tp_final=None, commission=comm, swap=swap,
                 net_pnl=pnl, open_utc=open_, close_utc=close)  # fmt: skip


def hist(trades, balance=10_000.0):
    trades = tuple(sorted(trades, key=lambda t: (t.open_time, t.trade_id)))
    return History(trades=trades, currency="USD", contract_size=100.0, starting_balance=balance)


def seg(history, sid, calendar=None):
    found = {s.id: s for s in W.segments(history, SETTINGS, calendar)}
    s = found[sid]
    return [t.trade_id for t, m in zip(history.trades, s.members, strict=True) if m], [
        t.trade_id for t, d in zip(history.trades, s.defined, strict=True) if d
    ]


# --- A1: the segment definitions ---


def test_hour_blocks_weekdays_direction_and_sessions():
    h = hist([tr(1, MONDAY.replace(hour=3, minute=59)), tr(2, MONDAY.replace(hour=4)),
              tr(3, MONDAY.replace(hour=23) + timedelta(days=4), side="sell")])  # fmt: skip
    assert seg(h, "hour_block:00-04")[0] == ["1"]
    assert seg(h, "hour_block:04-08")[0] == ["2"]
    assert seg(h, "hour_block:20-24")[0] == ["3"]
    assert seg(h, "weekday:mon")[0] == ["1", "2"] and seg(h, "weekday:fri")[0] == ["3"]
    assert seg(h, "direction:short")[0] == ["3"] and seg(h, "direction:long")[0] == ["1", "2"]
    for name in W.SESSIONS:
        want = [
            t.trade_id for t in h.trades if session_of(t.open_utc, SETTINGS["sessions"]) == name
        ]
        assert seg(h, f"session:{name}")[0] == want
    untimed = hist([replace(tr(1, MONDAY), open_utc=None), tr(2, MONDAY.replace(hour=9))])
    assert seg(untimed, "session:asia")[1] == ["2"]  # no UTC entry: in neither side


def test_after_a_loss_within_15_minutes():
    t0 = MONDAY.replace(hour=10)
    h = hist([tr(1, t0, hold=10, pnl=-5), tr(2, t0 + timedelta(minutes=25)),   # 15 min after
              tr(3, t0 + timedelta(minutes=60), hold=5, pnl=-5),
              tr(4, t0 + timedelta(minutes=81)),                                # 16 min after
              tr(5, t0 + timedelta(minutes=120), hold=5, pnl=3),
              tr(6, t0 + timedelta(minutes=126))])  # after a win  # fmt: skip
    assert seg(h, "after_loss_15m")[0] == ["2"]


def test_news_within_15_minutes_only_on_covered_entries():
    @dataclass
    class Ev:
        code: str

    class Cal:
        def covers(self, when):
            return when.day != 3

        def near(self, when, minutes, importance=None):
            assert minutes == 15 and importance == SETTINGS["news_importance"]
            return [Ev("US_NFP")] if when.hour == 13 else [Ev("OTHER")]

    h = hist([tr(1, MONDAY.replace(hour=13)), tr(2, MONDAY.replace(hour=9)),
              tr(3, MONDAY.replace(day=3, hour=13))])  # fmt: skip
    assert seg(h, "news_15m", Cal()) == (["1"], ["2", "1"])  # history order
    assert "news_15m" not in {s.id for s in W.segments(h, SETTINGS, None)}


def test_holding_buckets_volume_friday_close_and_no_initial_stop():
    friday = MONDAY + timedelta(days=4, hours=20)
    h = hist([tr(1, MONDAY, hold=14.99, vol=0.01), tr(2, MONDAY.replace(hour=1), hold=15, vol=0.02),
              tr(3, MONDAY.replace(hour=2), hold=1440, vol=0.05, stop=False),
              tr(4, friday, close=friday + timedelta(days=3), vol=0.02, known=False)])  # fmt: skip
    assert seg(h, "hold:scalper")[0] == ["1"] and seg(h, "hold:intraday")[0] == ["2"]
    assert seg(h, "hold:swing")[0] == ["3", "4"]
    assert seg(h, "volume:above_median")[0] == ["3"]  # median 0.02: equal is not above
    assert seg(h, "volume:at_or_below_median")[0] == ["1", "2", "4"]
    assert seg(h, "friday_close")[0] == ["4"]
    assert seg(h, "no_initial_stop") == (["3"], ["1", "2", "3"])  # unknown order: neither side


def test_the_day_after_a_big_losing_day():
    days = [MONDAY + timedelta(days=d) for d in (0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 14)]
    losses = [-10, -10, -10, -10, -10, -10, -10, -10, -10, -100, 0]
    trades = [tr(k, d.replace(hour=10), pnl=p) for k, (d, p) in enumerate(zip(days, losses,
              strict=True))]  # fmt: skip
    trades.append(tr(99, days[-1].replace(hour=12)))
    h = hist(trades)
    # 90th percentile of the 10 daily losses (numpy linear) is 19; only the 100 loss is larger
    assert seg(h, "day_after_big_loss")[0] == ["10", "99"]


# --- A2-A5 ---


def many(n, pnl_of, **kw):
    return hist([tr(i, MONDAY + timedelta(hours=2 * i), pnl=pnl_of(i), **kw) for i in range(n)])


def planted(n=80, early=-20.0, late=-20.0):
    """Every fourth trade is a short sell losing money (early / late half); the rest win 2."""
    return hist([tr(i, MONDAY + timedelta(hours=2 * i), side="sell" if i % 4 == 0 else "buy",
                    pnl=(early if i < n // 2 else late) if i % 4 == 0 else 2.0)
                 for i in range(n)])  # fmt: skip


def test_eligibility_limits():
    n = 200
    every = np.ones(n, dtype=bool)

    def s(k, rest=None):
        m = np.zeros(n, dtype=bool)
        m[:k] = True
        d = (
            every.copy()
            if rest is None
            else m | np.r_[np.zeros(k, bool), np.ones(n - k, bool)] & (np.arange(n) < k + rest)
        )
        return W.Segment("x", "x", m, d)

    assert W.eligible(s(10), n)  # 10 trades = 5% of 200
    assert not W.eligible(s(9), n)
    assert W.eligible(s(10, rest=10), n) and not W.eligible(s(10, rest=9), n)
    assert not W.eligible(W.Segment("x", "x", np.r_[np.ones(10, bool), np.zeros(290, bool)],
                                    np.ones(300, bool)), 300)  # 10 < 5% of 300  # fmt: skip


def test_histories_under_30_trades_get_no_segment_weak_points():
    from app.trader.engine import evaluate

    ev = evaluate(many(29, lambda i: -1.0 if i % 2 else 1.0), None, None, CFG)
    a = W.analyse(ev, None, CFG, RV3.VALIDATION_STATUS)
    assert (a.status, a.segments_status, a.segments_reason) == ("assessed", "not_tested",
                                                                "too_few_trades")  # fmt: skip
    ev9 = evaluate(many(9, lambda i: 1.0), None, None, CFG)
    out = W.section(W.analyse(ev9, None, CFG, RV3.VALIDATION_STATUS))
    assert (out["status"], out["reason"], out["money"]) == ("not_assessed", "too_few_trades", [])


def test_the_unit_is_net_pnl_in_account_currency_with_commission_and_swap():
    # long trades: profit +10, commission -3, swap -2 -> net +5; short trades net 0
    trades = [tr(i, MONDAY + timedelta(hours=2 * i), side="buy" if i < 20 else "sell",
                 pnl=5.0 if i < 20 else 0.0, comm=-3.0 if i < 20 else 0.0,
                 swap=-2.0 if i < 20 else 0.0) for i in range(40)]  # fmt: skip
    results = {r.id: r for r in W.test_segments(hist(trades), SETTINGS)}
    long = results["direction:long"]
    assert (long.mean, long.rest_mean, long.net_pnl) == (5.0, 0.0, 100.0)
    assert long.impact == (5.0 - 0.0) * 20


def test_permutations_are_deterministic_and_seeded_by_the_segment():
    rng = np.random.default_rng(1)
    v, m = rng.normal(size=60), np.r_[np.ones(15, bool), np.zeros(45, bool)]
    a = W.permutation_p(v, m, W.segment_seed("weekday:mon"))
    assert a == W.permutation_p(v, m, W.segment_seed("weekday:mon"))
    assert W.segment_seed("weekday:mon") != W.segment_seed("weekday:tue")
    assert W.segment_seed("x") == int.from_bytes(
        __import__("hashlib").sha256(b"20261225:x").digest()[:8], "big")  # fmt: skip
    assert 1 / 2001 <= a <= 1
    strong = W.permutation_p(np.r_[np.full(15, -10.0), np.zeros(45)] + v * 0.01, m, 7)
    assert strong == 1 / 2001


def test_benjamini_hochberg_on_known_p_values():
    p = [0.01, 0.04, 0.03, 0.20, 0.005]
    rejected, adjusted = W.benjamini_hochberg(p, 0.10)
    # sorted 0.005 0.01 0.03 0.04 0.20 vs k*0.1/5 = .02 .04 .06 .08 .10: first four pass
    assert rejected == [True, True, True, False, True]
    assert adjusted == pytest.approx([0.025, 0.05, 0.05, 0.20, 0.025])
    assert W.benjamini_hochberg([0.5, 0.6], 0.10)[0] == [False, False]
    assert W.benjamini_hochberg([]) == ([], [])


def test_a_better_than_rest_segment_is_never_a_weak_point():
    # Monday trades win big: significant, but above the rest
    h = hist([tr(i, MONDAY + timedelta(days=i // 4 * 7 + (i % 4), hours=10),
                 pnl=50.0 if i % 4 == 0 else -1.0) for i in range(80)])  # fmt: skip
    mon = {r.id: r for r in W.test_segments(h, SETTINGS)}["weekday:mon"]
    assert mon.bh and not mon.below and mon.status == "tested"


def test_the_stability_rule():
    n = 80
    members = np.zeros(n, dtype=bool)
    members[::4] = True
    s = W.Segment("x", "x", members, np.ones(n, dtype=bool))
    pnl = np.where(members, -5.0, 1.0)
    assert W.stable(s, pnl)
    late = pnl.copy()
    late[members & (np.arange(n) < 40)] = 5.0  # better than the rest in the early half
    assert not W.stable(s, late)
    few = np.zeros(n, dtype=bool)
    few[[0, 4, 8, 12, 44, 48, 52, 56, 60]] = True  # 4 in the early half
    assert not W.stable(W.Segment("x", "x", few, np.ones(n, dtype=bool)), np.where(few, -5.0, 1.0))


def test_a_stable_losing_segment_is_kept_and_an_unstable_one_dropped():
    kept = {r.id: r for r in W.test_segments(planted(), SETTINGS) if r.status == "kept"}
    assert "direction:short" in kept and all(r.below and r.bh for r in kept.values())
    s = {r.id: r for r in W.test_segments(planted(early=-60.0, late=3.0), SETTINGS)}
    short = s["direction:short"]  # far below the rest overall, above it in the recent half
    assert short.bh and short.below and short.status == "not_stable" and short.stable is False


# --- A6: detectors ---


@dataclass
class D:
    flag: bool
    trade_ids: tuple


def test_overlap():
    assert W.overlap({1, 2, 3, 4}, {3, 4}) == 1.0
    assert W.overlap({1, 2, 3, 4}, {4, 5, 6, 7}) == 0.25
    assert W.overlap(set(), {1}) == 0.0


def test_tilt_is_never_shown_alone():
    assert W.detector_groups({"tilt": D(True, ("1", "2"))}) == []
    assert W.detector_groups({"tilt": D(True, ("1", "2")), "no_stop": D(True, ("1", "2"))}) == [
        ["no_stop"]]  # fmt: skip
    groups = W.detector_groups({"tilt": D(True, ("1", "2")), "revenge": D(True, ("2", "3"))})
    assert groups == [["revenge", "tilt"]]
    far = W.detector_groups({"tilt": D(True, ("1", "2", "3")), "overtrading": D(True, ("3", "9",
                             "8"))})  # fmt: skip
    assert far == [["overtrading"]]


def test_detectors_merge_at_half_overlap_with_the_title_rule():
    from app.trader.engine import evaluate

    ev = evaluate(many(40, lambda i: -3.0 if i < 10 else 1.0), None, None, CFG)
    dets = {k: D(False, ()) for k in W.DETECTORS}
    dets["martingale"] = D(True, ("0", "1", "2", "3"))
    dets["overtrading"] = D(True, ("2", "3", "20", "21"))  # overlap 0.5: merge
    dets["no_stop"] = D(True, ("30", "31", "32"))
    ev = replace(ev, detectors=dets)
    money = W.analyse(ev, None, CFG, RV3.VALIDATION_STATUS).money
    titles = {w["title"]: w for w in money if w["kind"] == "detector"}
    assert set(titles) == {"martingale + overtrading", "no_stop"}
    merged = titles["martingale + overtrading"]
    assert merged["trade_ids"] == sorted({"0", "1", "2", "3", "20", "21"})
    assert merged["validation_status"][0]["status"] == RV3.VALIDATION_STATUS["martingale"][0]
    dets["revenge"] = D(True, ("0", "1"))
    money = W.analyse(replace(ev, detectors=dets), None, CFG, RV3.VALIDATION_STATUS).money
    assert "emotional burst after losses" in {w["title"] for w in money}


def test_a_segment_overlapping_a_detector_becomes_the_detectors_weak_point():
    from app.trader.engine import evaluate

    ev = evaluate(planted(), None, None, CFG)
    kept = [r for r in W.test_segments(ev.history, SETTINGS) if r.status == "kept"]
    target = kept[0]
    dets = {k: D(False, ()) for k in W.DETECTORS}
    dets["no_stop"] = D(True, target.trade_ids[: len(target.trade_ids) // 2 + 1])
    money = W.analyse(replace(ev, detectors=dets), None, CFG, RV3.VALIDATION_STATUS).money
    det = next(w for w in money if w["kind"] == "detector")
    assert target.id in [s["segment"] for s in det["segments"]]
    assert f"segment:{target.id}" not in {w["id"] for w in money}
    assert det["trade_ids"] == sorted(dets["no_stop"].trade_ids)  # the detector's own trades
    s = next(s for s in det["segments"] if s["segment"] == target.id)
    assert s["p_adjusted"] == target.p_adjusted and s["overlap"] >= 0.5


def test_impact_ranks_and_reports_at_most_five():
    from app.trader.engine import evaluate

    ev = evaluate(planted(), None, None, CFG)
    a = W.analyse(ev, None, CFG, RV3.VALIDATION_STATUS)
    impacts = [w["impact"] for w in a.money]
    assert impacts == sorted(impacts)
    out = W.section(a)
    assert len(out["money"]) == min(5, len(a.money))
    assert out["not_shown"] == max(0, len(a.money) - 5)
    w = a.money[0]
    assert w["impact"] == pytest.approx((w["mean"] - w["rest_mean"]) * w["trades"])
    assert w["impact_share_of_start"] == pytest.approx(w["impact"] / 10_000.0)


# --- A7: Layer A ---


def test_layer_a_weak_points_and_the_mapping_skip():
    from app.trader.engine import evaluate

    @dataclass
    class RS:
        points_lost: list

    ev = evaluate(many(40, lambda i: 1.0), None, None, CFG)
    lost = [{"feature": "cap:martingale", "points": None, "points_lost": 30.0},
            {"feature": "no_sl_rate", "points": 0.0, "points_lost": 12.0},
            {"feature": "max_drawdown", "points": 10.0, "points_lost": 9.0},
            {"feature": "risk_cv", "points": 10.0, "points_lost": 7.0},
            {"feature": "hour_entropy", "points": 50.0, "points_lost": 6.0},
            {"feature": "profit_factor", "points": 50.0, "points_lost": 5.5},
            {"feature": "sharpe_trade", "points": 50.0, "points_lost": 4.9}]  # fmt: skip
    dets = {k: D(False, ()) for k in W.DETECTORS}
    a = W.analyse(replace(ev, detectors=dets), RS(lost), CFG, RV3.VALIDATION_STATUS)
    assert [r["feature"] for r in a.rule] == ["no_sl_rate", "max_drawdown", "risk_cv"]
    assert a.rule[0]["anchors"] == CFG.score["features"]["no_sl_rate"]["anchors"]
    dets["no_stop"] = D(True, ("0", "1", "2"))
    b = W.analyse(replace(ev, detectors=dets), RS(lost), CFG, RV3.VALIDATION_STATUS)
    assert [r["feature"] for r in b.rule] == ["max_drawdown", "risk_cv", "hour_entropy"]
    prereg = E5.load_prereg()["rule_score_weak_points"]["mapping"]
    assert {k: tuple(v) for k, v in prereg.items()} == W.MAPPING


# --- A8: what-if ---


def test_what_if_skip_on_a_hand_made_history():
    # 30 trades of +10 with one -300 loss at the 11th: peak 1,100, trough 800
    t = [tr(i, MONDAY + timedelta(hours=2 * i), pnl=-300.0 if i == 10 else 10.0)
         for i in range(30)]  # fmt: skip
    h = hist(t, balance=1_000.0)
    base = W.balance_summary(h, SETTINGS)
    assert base[0] == pytest.approx(1_000 + 29 * 10 - 300)
    assert base[1] == pytest.approx(1 - 800 / 1100)
    out = W.what_if(h, SETTINGS, {"10"}, False, base)
    assert out["hindsight_estimate"] is True and out["skip_reason"] is None
    assert out["skip"] == {"final_balance_before": 990.0, "final_balance_after": 1290.0,
                           "max_drawdown_before": round(1 - 800 / 1100, 4),
                           "max_drawdown_after": 0.0}  # fmt: skip
    assert out["size_cap"] is None


def test_no_skip_what_if_for_profitable_trades():
    h = hist([tr(1, MONDAY, pnl=100.0), tr(2, MONDAY.replace(hour=2), pnl=-30.0)])
    out = W.what_if(h, SETTINGS, {"1"}, False, W.balance_summary(h, SETTINGS))
    assert out["skip"] is None and out["skip_reason"] == "trades_profitable"
    nob = hist(h.trades, balance=None)
    assert W.what_if(nob, SETTINGS, {"2"}, True, (None, None))["skip_reason"] == "no_balance"


def test_the_size_cap_rounds_down_to_0_01_and_scales_money():
    t = [tr(1, MONDAY, vol=0.01, pnl=1.0), tr(2, MONDAY.replace(hour=1), vol=0.025, pnl=2.0),
         tr(3, MONDAY.replace(hour=2), vol=0.029, pnl=-2.9),
         tr(4, MONDAY.replace(hour=3), vol=0.10, pnl=-20.0, comm=-1.0, swap=-0.5)]  # fmt: skip
    capped, cap = W.capped(hist(t))
    assert cap == 0.02  # median 0.027 rounded down
    by = {x.trade_id: x for x in capped.trades}
    assert by["1"].volume == 0.01 and by["1"].net_pnl == 1.0
    assert by["4"].volume == 0.02
    assert (by["4"].net_pnl, by["4"].commission, by["4"].swap) == pytest.approx((-4.0, -0.2, -0.1))
    out = W.what_if(hist(t), SETTINGS, {"4"}, True, W.balance_summary(hist(t), SETTINGS))
    assert out["size_cap"]["approximation"] is True and out["size_cap"]["cap_volume"] == 0.02
    assert out["size_cap"]["final_balance_after"] == pytest.approx(10_000 + 1.0 + 1.6 - 2.0 - 4.0)


# --- the report ---


def report_for(sources_, name="scenario_long_fxpro_demo.html"):  # noqa: F811
    from app.trader import api

    return RV3.analyse_v3(fixture_bytes(name), sources_, api.config())


def without_time(r):
    return {**r, "header": {k: v for k, v in r["header"].items() if k != "generated_at"}}


# (the report-level tests moved to test_weak_points_e5c.py: the report now runs the E5c rules)


# --- registration and guards ---


def test_the_preregistration_matches_the_module():
    p = E5.load_prereg()  # hash-checked
    assert p["segments"]["hour_block_edges"] == list(W.HOUR_EDGES)
    assert p["segments"]["hold_edges_minutes"] == list(W.HOLD_EDGES)
    assert p["segments"]["after_loss_minutes"] == W.AFTER_LOSS_MINUTES
    assert p["segments"]["news_window_minutes"] == W.NEWS_WINDOW_MINUTES
    assert p["segments"]["big_loss_percentile"] == W.BIG_LOSS_PERCENTILE
    e = p["eligibility"]
    assert (e["min_segment_trades"], e["min_segment_share"], e["min_rest_trades"],
            e["min_history_for_segments"], e["min_history_for_weak_points"]) == (
        W.MIN_SEGMENT_TRADES, W.MIN_SEGMENT_SHARE, W.MIN_REST_TRADES, W.MIN_HISTORY_SEGMENTS,
        W.MIN_HISTORY)  # fmt: skip
    assert (p["test"]["permutations"], p["test"]["config_seed"]) == (W.PERMUTATIONS, W.CONFIG_SEED)
    assert p["stability"]["min_half_trades"] == W.MIN_HALF_TRADES
    assert p["impact"]["max_reported"] == W.MAX_MONEY
    assert p["detectors"]["names"] == list(W.DETECTORS) and p["detectors"]["merge_at"] == W.MERGE_AT
    r = p["rule_score_weak_points"]
    assert (r["max_reported"], r["min_points_lost"]) == (W.MAX_RULE, W.MIN_POINTS_LOST)
    assert p["preregistration"]["engine_version"] == "trader-eval/0.6"  # E5, frozen


def test_the_e5_tool_never_opens_the_test_split():
    for module in (E5, W):
        source = inspect.getsource(module)
        assert '"test"' not in source and "'test'" not in source
    assert E5.SPLIT == "validation" and "C.jobs_for(folder, SPLIT)" in inspect.getsource(E5)


def test_the_robustness_manifest_hash_is_verified(tmp_path):
    from tools.trader_synth import e4e as E

    prereg = E.load_prereg()
    wrong = {"preregistration": {**prereg["preregistration"], "robustness_manifest_sha256": "0"}}
    with pytest.raises(ValueError, match="manifest"):
        E.robustness_folder(tmp_path, wrong)
    assert E5.load_prereg()["preregistration"]["robustness_manifest_sha256"] == (
        prereg["preregistration"]["robustness_manifest_sha256"])  # fmt: skip
    assert "E.robustness_folder(private" in inspect.getsource(E5.cmd_run)


def test_the_frozen_artifacts_keep_their_hashes():
    from app.trader import final_score
    from app.trader.engine.config import file_hash
    from tests.trader.test_robustness import test_the_frozen_artifacts_keep_their_hashes as frozen
    from tools.trader_synth import e4e as E

    frozen()
    p = E5.load_prereg()["preregistration"]
    assert final_score.LAYER_B_RUNTIME_SHA256 == p["layer_b_runtime_sha256"]
    cfg = ROOT / "app" / "trader" / "config" / "score_v3.toml"
    assert file_hash(cfg.read_bytes()) == p["score_config_sha256"]
    assert E._lf_sha256(E.PREREG_E4E_PATH) == p["e4e_preregistration_sha256"]


def test_no_lightgbm_or_sklearn_and_dependencies_unchanged():
    from tests.trader import test_runtime_inference as RT

    source = inspect.getsource(W)
    for banned in ("lightgbm", "sklearn", "joblib", "tools.", "app.agent", "app.data"):
        assert banned not in source, banned
    RT.test_core_dependencies_and_dockerfile_are_as_before_e4a()


def test_no_env_file_is_read():
    """The PART 0.2 LLM check was a read-only search of tracked files (git grep); a .env file is
    git-ignored, so it was never searched. Nothing in E5 reads the environment for keys."""
    ignore = (ROOT.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in [line.strip() for line in ignore]
    for module in (W, E5):
        source = inspect.getsource(module)
        for banned in (".env", "dotenv", "API_KEY", "getenv", "os.environ"):
            assert banned not in source, banned
    doc = (ROOT / "docs" / "trader" / "weak_points.md").read_text(encoding="utf-8")
    assert "no .env file was opened" in " ".join(doc.lower().split())


# --- private checks ---


@needs_private
def test_on_a_validation_trader_the_route_path_gives_a_valid_section():
    from tools.trader_synth import robustness as R

    R.init_worker(PRIVATE)
    jobs = E5.validation_jobs(Path(PRIVATE))
    row = E5.validation_job(min(jobs, key=lambda j: len(j[2])))
    assert row["status"] == "assessed" and row["money_reported"] <= 5


def test_metrics_on_toy_rows():
    import pandas as pd

    prereg = tomllib.loads(E5.PREREG_E5_PATH.read_text(encoding="utf-8"))
    rob = pd.DataFrame({
        "index": [1, 1, 2, 2], "severity": ["heavy", "clean", "heavy", "clean"],
        "archetype": ["conservative"] * 4, "drift": [False] * 4, "trades": [100] * 4,
        "refs": ["segment:friday_close", "", "detector:revenge", "segment:friday_close"],
        **{f"touched_{b}": [20, 0, 20, 0] for b in E5.BEHAVIOURS}})  # fmt: skip
    rows = {(r["group"], r["behaviour"], r["measure"][:6]): r for r in E5.planted_rows(rob, prereg)}
    h6 = rows[("careful types", "H6", "recall")]
    assert (h6["k"], h6["n"]) == (1, 2)
    assert (rows[("careful types", "H6", "false ")]["k"]) == 1
    assert rows[("careful types", "H2", "recall")]["k"] == 1
    assert E5.matches("segment:session:asia|x", ["segment:session:*"])
    assert not E5.matches("segment:hold:swing", ["segment:session:*"])
