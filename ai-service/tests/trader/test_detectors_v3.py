"""Detector structure of score configuration v3 (step E3b, A2): the martingale chain and the
rate-based no-stop detector on hand-made histories, the structure switch, and the calibration's
selection rule and ground truth on toy tables."""

import ast
from pathlib import Path

from app.trader.engine.config import CONFIG_DIR, load_engine_config
from app.trader.engine.derive import derive
from app.trader.engine.detectors import (
    martingale,
    martingale_chain,
    no_stop,
    no_stop_share,
    run_detectors,
)
from tests.trader.engine_support import history, trade
from tools.trader_synth.calibrate_detectors import candidates, load_prereg, metrics, select, truth

V2 = load_engine_config(CONFIG_DIR / "score_v2.toml")
# fixed hand values (not the calibrated ones): the structure is tested on its own
S3 = {
    **V2.detectors,
    "loss_beyond_sl_r": -1.2,
    "structure_version": 3,
    "martingale_volume_multiple": 1.5,
    "martingale_min_steps": 3,
    "martingale_min_episodes": 2,
    "martingale_min_escalation": 0.25,
    "no_stop_min_share": 0.3,
}
S2 = {**V2.detectors, "loss_beyond_sl_r": -1.2}
ROOT = Path(__file__).resolve().parents[2]


def d(trades, **kw):
    return derive(history(trades, **kw))


def pad(first: int, count: int, start: float, gap: float = 300, volume: float = 0.5):
    return [trade(first + k, start=start + k * gap, hold=10, net=10, volume=volume)
            for k in range(count)]  # fmt: skip


def textbook(first: int, start: float) -> list:
    """The textbook doubling trader: 0.5 loses, 1 loses, 2 loses, 4 wins."""
    return [
        trade(first, start=start, hold=10, volume=0.5, net=-10),
        trade(first + 1, start=start + 20, hold=10, volume=1.0, net=-20),
        trade(first + 2, start=start + 40, hold=10, volume=2.0, net=-40),
        trade(first + 3, start=start + 60, hold=10, volume=4.0, net=80),
    ]


def doubling_trader() -> list:
    return textbook(0, 0) + textbook(4, 300) + textbook(8, 600) + pad(12, 20, 1000)


def test_the_doubling_trader_is_flagged():
    # each chain: 1 >= 1.5 x 0.5, 2 >= 1.5 x 1, 4 >= 1.5 x 2: a run of 3 escalations inside a
    # streak of 3 losses; 3 episodes of 3 streaks of >= 3 losses -> rate 1
    result = martingale_chain(d(doubling_trader()), S3)
    assert result.flag is True and result.episodes == 3
    assert result.details == {"losing_streaks_s_plus": 3, "escalation_rate": 1.0}
    assert result.trade_ids[:4] == ("000", "001", "002", "003")


def test_v2_hid_the_doubling_trader_when_its_usual_size_is_large():
    # the same three chains, but the trader's usual size is 2 lots: v2 needs every step to be
    # >= 1.5 x the median volume as well, so only the 4-lot trades count and no streak holds 2
    # steps; v3 has no median condition
    trades = textbook(0, 0) + textbook(4, 300) + textbook(8, 600) + pad(12, 30, 1000, volume=2.0)
    assert martingale(d(trades), S2).episodes == 0
    assert martingale_chain(d(trades), S3).flag is True


def test_varying_size_without_a_chain_is_not_flagged():
    # sizes go up and down inside the losing streaks: an escalation is always followed by a trade
    # that is not one, so no run reaches 3 (nor 2)
    trades, start = [], 0
    for k in range(4):
        for j, (v, net) in enumerate([(0.5, -10), (1.0, -10), (0.6, -10), (1.2, -10), (0.5, 10)]):
            trades.append(trade(5 * k + j, start=start + 20 * j, hold=10, volume=v, net=net))
        start += 300
    result = martingale_chain(d(trades), S3)
    assert result.episodes == 0 and result.flag is False
    assert martingale_chain(d(trades), {**S3, "martingale_min_steps": 2}).episodes == 0


def test_the_chain_counts_only_consecutive_escalations():
    # 0.5 L, 1.0 L (step), 1.0 L (no step), 2.0 L (step), 4.0 W (step): longest run 2 < 3
    one = [(0.5, -10), (1.0, -10), (1.0, -10), (2.0, -10), (4.0, 10)]
    trades = []
    for k in range(3):
        trades += [trade(5 * k + j, start=300 * k + 20 * j, hold=10, volume=v, net=n)
                   for j, (v, n) in enumerate(one)]  # fmt: skip
    assert martingale_chain(d(trades), S3).episodes == 0
    assert martingale_chain(d(trades), {**S3, "martingale_min_steps": 2}).episodes == 3


def test_the_escalation_rate_counts_streaks_long_enough_to_hold_an_episode():
    # 3 chains plus 10 plain streaks of 3 losses at a constant size: rate 3 / 13 < 0.25
    plain = []
    for k in range(10):
        plain += [trade(12 + 4 * k + j, start=1000 + 300 * k + 20 * j, hold=10, volume=0.5,
                        net=-10 if j < 3 else 10) for j in range(4)]  # fmt: skip
    trades = textbook(0, 0) + textbook(4, 300) + textbook(8, 600) + plain
    result = martingale_chain(d(trades), S3)
    assert result.episodes == 3 and result.details["losing_streaks_s_plus"] == 13
    assert result.flag is False


def test_constant_size_has_no_martingale():
    trades = [trade(i, net=-10 if i % 3 else 10) for i in range(30)]
    assert martingale_chain(d(trades), S3).flag is False


def test_two_forgotten_stops_in_300_trades_are_not_a_no_stop_behaviour():
    trades = [trade(i, start=60 * i, hold=10, net=10 if i % 2 else -10,
                    sl=None if i in (50, 200) else 1990.0) for i in range(300)]  # fmt: skip
    result = no_stop_share(d(trades), S3)
    assert result.flag is False and result.episodes == 2
    assert abs(result.strength - 2 / 300) < 1e-12


def test_a_trader_who_mostly_trades_without_stops_is_flagged():
    trades = [trade(i, net=10, sl=None if i % 3 else 1990.0) for i in range(30)]  # 20 of 30 bare
    result = no_stop_share(d(trades), S3)
    assert result.flag is True and result.episodes == 20
    assert abs(result.details["no_initial_stop_share"] - 2 / 3) < 1e-12
    assert "no_stop_rate" in result.details  # v2's measures stay as details


def test_no_stop_needs_ten_trades_with_a_known_stop_at_entry():
    trades = [trade(i, net=10, sl=None, known=i < 5) for i in range(30)]
    result = no_stop_share(d(trades), S3)
    assert result.flag is None and "known stop" in result.reason


def test_the_structure_switch():
    trades = doubling_trader()
    two = run_detectors(d(trades), {**S2, "structure_version": 2}, V2.features)
    three = run_detectors(d(trades), S3, V2.features)
    assert two["martingale"] == martingale(d(trades), S2)
    assert three["martingale"] == martingale_chain(d(trades), S3)
    assert two["no_stop"] == no_stop(d(trades), S2)
    assert three["no_stop"] == no_stop_share(d(trades), S3)
    assert run_detectors(d(trades), S2, V2.features)["martingale"] == two["martingale"]


# --- selection rule and ground truth (toy tables) ------------------------------------------------


def row(f1, fpr, flagged):
    return {"f1": f1, "fpr": fpr, "flagged": flagged}


def test_selection_takes_the_highest_f1_inside_the_fpr_limit():
    rows = [row(0.9, 0.10, 50), row(0.7, 0.05, 30), row(0.6, 0.01, 20)]
    assert select(rows) == (1, "highest F1 with FPR <= 0.05")


def test_selection_ties_go_to_the_stricter_candidate():
    rows = [row(0.7, 0.04, 30), row(0.7, 0.03, 25), row(0.7, 0.03, 25), row(0.5, 0.0, 5)]
    assert select(rows)[0] == 2  # fewer flagged, then the later one in grid order
    rows = [row(0.7000001, 0.04, 30), row(0.7, 0.04, 20)]
    assert select(rows)[0] == 1  # equal when rounded to 6 decimals


def test_selection_without_any_candidate_under_the_limit_takes_the_lowest_fpr():
    rows = [row(0.9, 0.20, 50), row(0.4, 0.08, 30), row(0.6, 0.08, 31)]
    index, how = select(rows)
    assert index == 2 and how.startswith("no candidate")


def test_metrics_on_a_toy_table():
    m = metrics([True, True, False, False, False], [True, False, True, False, False])
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 2)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5
    assert abs(m["fpr"] - 1 / 3) < 1e-12
    assert metrics([True, False], [False, False])["f1"] == 0.0


def params(**kw):
    base = {"revenge_rate": 0.0, "martingale_multiplier": 1.0, "max_steps": 0, "grid_rate": 0.0,
            "grid_adds": 0, "stop_use": 1.0, "trades_per_day": 1.0, "tilt_risk_multiple": 1.0,
            "stop_widen_rate": 0.0}  # fmt: skip
    return {**base, **kw}


def trader(kind="pure", weight=None, a=None, b=None):
    out = {"kind": kind, "weight": weight}
    out.update({f"pa_{k}": v for k, v in (a or params()).items()})
    if b is not None:
        out.update({f"pb_{k}": v for k, v in b.items()})
    return out


def test_truth_comes_from_the_generator_parameters():
    assert truth(trader(a=params(revenge_rate=0.3)), "revenge") is True
    assert truth(trader(a=params(revenge_rate=0.29)), "revenge") is False
    assert truth(trader(a=params(martingale_multiplier=1.5, max_steps=4)), "martingale") is True
    assert truth(trader(a=params(martingale_multiplier=1.5, max_steps=0)), "martingale") is False
    grid_on = params(grid_rate=0.05, grid_adds=1, stop_use=0.4)
    assert truth(trader(a=grid_on), "grid") is True
    assert truth(trader(a={**grid_on, "stop_use": 0.5}), "grid") is False
    assert truth(trader(a=params(trades_per_day=20.0)), "overtrading") is True
    assert truth(trader(a=params(tilt_risk_multiple=1.49)), "tilt") is False
    assert truth(trader(a=params(stop_use=0.49)), "no_stop") is True
    assert truth(trader(a=params(stop_widen_rate=0.1)), "stop_moved_away") is True


def test_a_blend_has_the_behaviour_when_its_carrier_weighs_at_least_half():
    carrier, plain = params(revenge_rate=0.6), params()
    assert truth(trader("blend", 0.6, carrier, plain), "revenge") is True
    assert truth(trader("blend", 0.4, carrier, plain), "revenge") is False
    assert truth(trader("blend", 0.4, plain, carrier), "revenge") is True  # B weighs 0.6
    assert truth(trader("blend", 0.5, carrier, plain), "revenge") is True


def test_the_candidate_grids_are_as_registered():
    prereg = load_prereg()
    sizes = {n: len(candidates(prereg, n)) for n in prereg["grid"]}
    assert sizes == {"revenge": 108, "martingale": 72, "grid": 36, "overtrading": 15,
                     "tilt": 12, "no_stop": 7, "stop_moved_away": 6}  # fmt: skip
    assert candidates(prereg, "no_stop")[0] == {"no_stop_min_share": 0.1}


def test_the_detectors_never_import_the_generator():
    for path in (ROOT / "app" / "trader").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            assert not any(n.startswith("tools") for n in names), path


def test_the_calibration_gives_the_engine_only_trades_and_a_balance():
    # the worker builds the history from the trade rows and the starting balance; the generator
    # parameters (pa_*, pb_*) are read only by the ground-truth functions
    source = (ROOT / "tools" / "trader_synth" / "calibrate_detectors.py").read_text("utf-8")
    tree = ast.parse(source)
    worker = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "run_trader")
    text = ast.unparse(worker)
    assert "pa_" not in text and "pb_" not in text and "truth" not in text
    jobs = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "jobs_for")
    assert "pa_" not in ast.unparse(jobs)
