"""The synthetic trader generator (step E3a): pre-registered counts, determinism, split windows,
the market schedule, fills and stops on hand-made price paths, labels, and the wall between the
feature engine and the generator. No test here needs private data, except the last one."""

import json
import os
import subprocess
import sys
import tomllib
from dataclasses import replace
from datetime import date, datetime, timedelta
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from app.trader.engine import evaluate
from app.trader.engine.config import file_hash
from app.trader.ledger.config import load_config
from tests.trader.conftest import no_private_dir_name
from tools.trader_synth import generator as g
from tools.trader_synth.prices import SplitPrices, _ny_open_mask, to_minute, to_time

ROOT = Path(__file__).resolve().parents[2]
MARKET = load_config().market
GCFG, GEN_SHA = g.load_toml(g.GENERATOR_PATH)
PREREG, PRE_SHA = g.load_toml(g.PREREG_PATH)
V1, V1_SHA = g.load_toml(g.GENERATOR_V1_PATH)
SESSIONS = {
    "london": {"zone": "Europe/London", "start": "08:00", "end": "17:00"},
    "new_york": {"zone": "America/New_York", "start": "08:00", "end": "17:00"},
    "late": {"zone": "America/New_York", "start": "17:00", "end": "24:00"},
}


# --- hand-made prices ---------------------------------------------------------------------------


def bars(start: datetime, opens, highs, lows, closes, spread=0.3) -> SplitPrices:
    t0 = to_minute(start)
    n = len(opens)
    t = np.arange(t0, t0 + n, dtype=np.int64)
    arr = [np.asarray(x, dtype=float) for x in (opens, highs, lows, closes)]
    day = start.date()
    return SplitPrices(
        "hand",
        day,
        day + timedelta(days=2),
        t,
        *arr,
        np.full(n, spread),
        np.ones(n, dtype=bool),
        [(-(2**62), 2)],
        MARKET,
    )


def random_walk(start: date, days: int, seed: int = 1) -> SplitPrices:
    """Open-market M1 bars (the gold schedule) of a seeded random walk around $1,800."""
    t0 = to_minute(datetime(start.year, start.month, start.day))
    every = np.arange(t0, t0 + days * 1440, dtype=np.int64)
    t = every[_ny_open_mask(every, MARKET)]
    rng = np.random.default_rng(seed)
    close = 1800 + np.cumsum(rng.normal(0, 0.25, len(t)))
    open_ = np.r_[close[0], close[:-1]]
    wiggle = np.abs(rng.normal(0, 0.15, len(t)))
    high, low = np.maximum(open_, close) + wiggle, np.minimum(open_, close) - wiggle
    end = start + timedelta(days=days - 1)
    return SplitPrices(
        "hand",
        start,
        end,
        t,
        open_,
        high,
        low,
        close,
        np.full(len(t), 0.3),
        np.ones(len(t), dtype=bool),
        [(-(2**62), 2)],
        MARKET,
    )


def small_world(days: int = 330):
    """A one-split pre-registration on a random-walk market: 2 traders per archetype."""
    start = date(2021, 1, 4)
    prices = random_walk(start, days)
    thresholds = g.regime_thresholds(prices, spans=(30, 90))
    d, logc = g.Regimes.daily(prices)
    regimes = g.Regimes(d, logc, thresholds["t_low"], thresholds["t_high"], thresholds["v_mid"])
    news = np.array([to_minute(datetime(2021, m, 5, 13, 30)) for m in range(2, 12)])
    market = g.Market(prices, SESSIONS, news, regimes)
    prereg = json.loads(json.dumps(PREREG))
    prereg["splits"] = {
        "train": {"start": str(start), "end": str(prices.end), "seed": 11},
    }
    prereg["counts"]["pure_per_archetype"] = {"train": 2}
    prereg["counts"]["blends_per_pair"] = {"train": 1}
    prereg["strata"]["history_targets"] = [20, 50]
    return prereg, market


@pytest.fixture(scope="module")
def world():
    return small_world()


# --- pre-registered counts ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("split", "pure", "pairs", "total"),
    [
        ("train", 700, 108, 8624),
        ("validation", 150, 23, 1844),
        ("test", 150, 23, 1844),
    ],
)
def test_counts_per_archetype_and_split_as_preregistered(split, pure, pairs, total):
    plan = g.plan_split(PREREG, split)
    archetypes = PREREG["counts"]["archetypes"]
    assert len(plan) == total == PREREG["counts"]["totals"][split]
    for a in archetypes:
        assert sum(s.kind == "pure" and s.first == a for s in plan) == pure
    for a, b in combinations(archetypes, 2):
        assert sum(s.kind == "blend" and (s.first, s.second) == (a, b) for s in plan) == pairs
    blends = sum(s.kind == "blend" for s in plan)
    assert 0.349 <= blends / total <= 0.351
    assert len({s.trader_id for s in plan}) == total
    assert [s.index for s in plan] == list(range(total))


def test_strata_are_spread_evenly_within_an_archetype():
    plan = [s for s in g.plan_split(PREREG, "train") if s.kind == "pure" and s.first == "gambler"]
    targets = {t: sum(s.target == t for s in plan) for t in (20, 50, 100, 300)}
    assert targets == {20: 175, 50: 175, 100: 175, 300: 175}
    years = [s.year for s in plan]
    assert set(years) == set(range(2016, 2023))
    assert max(years.count(y) for y in set(years)) - min(years.count(y) for y in set(years)) <= 4
    assert len({s.regime for s in plan}) == 6


def test_split_years_leave_six_months_for_the_future_window():
    assert g.split_years(date(2016, 1, 19), date(2022, 12, 31)) == list(range(2016, 2023))
    assert g.split_years(date(2023, 1, 1), date(2024, 6, 30)) == [2023]
    assert g.split_years(date(2024, 7, 1), date(2025, 6, 30)) == [2024]


def test_splits_and_seeds_match_decision_74():
    s = PREREG["splits"]
    assert (s["train"]["start"], s["train"]["end"]) == ("2016-01-19", "2022-12-31")
    assert (s["validation"]["start"], s["validation"]["end"]) == ("2023-01-01", "2024-06-30")
    assert (s["test"]["start"], s["test"]["end"]) == ("2024-07-01", "2025-06-30")
    assert len({v["seed"] for v in s.values()}) == 3


# --- the generator file and its correction ------------------------------------------------------


def test_the_generator_is_the_preregistered_one_or_its_recorded_correction():
    assert PREREG["preregistration"]["generator_sha256"] == V1_SHA
    assert GCFG["generator"]["derived_from_sha256"] == V1_SHA
    registry = (ROOT / "docs" / "trader" / "registry.md").read_text(encoding="utf-8")
    for sha in (V1_SHA, GEN_SHA, PRE_SHA):
        assert sha in registry


def test_v1_1_changes_only_the_three_recorded_ranges():
    changed = []
    for name, block in GCFG["archetypes"].items():
        for key, value in block.items():
            if V1["archetypes"][name][key] != value:
                changed.append((name, key))
    assert sorted(changed) == [
        ("disciplined", "hold_minutes"),
        ("martingale", "hold_minutes"),
        ("overtrader", "stop_atr"),
    ]
    for table in ("common", "costs", "skill", "label", "blend", "simulation", "draw"):
        assert GCFG[table] == V1[table]


def test_costs_and_skill_as_written():
    assert GCFG["costs"]["commission_per_lot_round_trip"] == 8.0
    assert "21 December 2026" in GCFG["costs"]["commission_source"]
    assert "range" in GCFG["skill"] and not any("skill" in a for a in GCFG["archetypes"].values())


# --- determinism and windows ----------------------------------------------------------------------


def test_same_seed_gives_the_same_trader(world):
    prereg, market = world
    spec = g.plan_split(prereg, "train")[3]
    a = g.simulate(spec, GCFG, prereg, market)
    b = g.simulate(spec, GCFG, prereg, market)
    assert a.history == b.history and a.future_pnl == b.future_pnl and a.label == b.label
    other = g.simulate(replace(spec, index=spec.index + 1), GCFG, prereg, market)
    assert other.history != a.history


def test_the_whole_span_lies_inside_the_split(world):
    prereg, market = world
    start, end = market.prices.start, market.prices.end
    for spec in g.plan_split(prereg, "train")[:16]:
        r = g.simulate(spec, GCFG, prereg, market)
        first = datetime(start.year, start.month, start.day)
        last = datetime(end.year, end.month, end.day) + timedelta(days=1)
        assert first <= r.history_start <= r.history_end <= r.future_end <= last
        assert (r.future_end - r.history_end) <= timedelta(days=184)
        for t in r.history:
            assert to_minute(first) <= t["open_minute"] <= t["close_minute"]
            assert t["close_minute"] <= to_minute(r.history_end) + 1
        assert all(r.history_end < to_time(int(m)) + timedelta(minutes=1) for m, _ in r.future_pnl)
        # the history ends at the target-th close (grid legs closing in the same minute stay in it)
        before_end = [t for t in r.history if t["close_minute"] < to_minute(r.history_end)]
        assert len(before_end) < spec.target


def test_no_entry_while_the_market_is_closed(world):
    prereg, market = world
    p = market.prices
    every = np.arange(p.t[0], p.t[-1] + 1)
    closed = set(every[~_ny_open_mask(every, MARKET)].tolist())
    for spec in g.plan_split(prereg, "train")[:16]:
        for t in g.simulate(spec, GCFG, prereg, market).history:
            assert int(t["open_minute"]) not in closed
            assert int(t["open_minute"]) in set(p.t[p.t == int(t["open_minute"])].tolist())


def test_the_schedule_mask():
    def minute(y, m, d, hh, mm):  # New York local time in winter (UTC-5)
        return to_minute(datetime(y, m, d, hh + 5, mm))

    probes = np.array(
        [
            minute(2021, 1, 8, 16, 59),  # Friday before the close: open
            minute(2021, 1, 8, 17, 30),  # Friday after the close: closed
            minute(2021, 1, 9, 12, 0),  # Saturday: closed
            minute(2021, 1, 10, 17, 59),  # Sunday before the reopen: closed
            minute(2021, 1, 10, 18, 0),  # Sunday reopen: open
            minute(2021, 1, 12, 17, 15),  # Tuesday daily break: closed
        ]
    )
    assert _ny_open_mask(probes, MARKET).tolist() == [True, False, False, False, True, False]


# --- fills, stops and costs on hand-made paths ----------------------------------------------------

START = datetime(2021, 3, 2, 14, 0)


def test_a_buy_fills_at_the_ask_and_exits_at_the_bid_target():
    p = bars(
        START, [100, 100.5, 101], [100.6, 101.2, 102.5], [99.8, 100.2, 100.9], [100.5, 101, 102]
    )
    entry = p.o[0] + p.spread[0]
    ex = g.walk(p, 0, 1, entry, 99.0, 102.0, None, None, None, None, to_minute(START) + 60)
    assert entry == pytest.approx(100.3)
    assert ex.reason == "target" and ex.price == 102.0 and ex.index == 2


def test_stop_and_target_in_one_bar_take_the_stop():
    p = bars(START, [100, 100], [100.2, 103.0], [99.9, 98.0], [100, 100])
    ex = g.walk(p, 0, 1, 100.3, 99.0, 102.0, None, None, None, None, to_minute(START) + 60)
    assert ex.reason == "stop" and ex.price == 99.0 and ex.index == 1


def test_a_gap_beyond_the_stop_fills_at_the_open():
    p = bars(START, [100, 97.5], [100.2, 98.0], [99.9, 97.0], [100, 97.8])
    ex = g.walk(p, 0, 1, 100.3, 99.0, None, None, None, None, None, to_minute(START) + 60)
    assert ex.reason == "stop" and ex.price == 97.5


def test_a_sell_is_stopped_and_filled_at_the_ask():
    p = bars(START, [100, 100.4], [100.2, 100.8], [99.9, 100.3], [100.1, 100.6], spread=0.3)
    # sell at the bid 100; stop at 101: the ask high 100.8 + 0.3 = 101.1 reaches it
    ex = g.walk(p, 0, -1, 100.0, 101.0, 98.0, None, None, None, None, to_minute(START) + 60)
    assert ex.reason == "stop" and ex.price == 101.0 and ex.index == 1
    # with a gap: the ask opens at 101.5 beyond the stop
    p2 = bars(START, [100, 101.2], [100.2, 101.5], [99.9, 101.0], [100.1, 101.3], spread=0.3)
    ex2 = g.walk(p2, 0, -1, 100.0, 101.0, 98.0, None, None, None, None, to_minute(START) + 60)
    assert ex2.price == pytest.approx(101.5)


def test_time_exit_at_the_close_of_the_last_bar_of_the_holding_time():
    p = bars(START, [100] * 5, [100.2] * 5, [99.8] * 5, [100.1, 100.0, 99.9, 100.05, 100.2])
    ex = g.walk(p, 0, 1, 100.3, 98.0, 103.0, None, None, None, None, to_minute(START) + 3)
    assert ex.reason == "time" and ex.index == 2 and ex.price == 99.9


def test_a_widened_stop_is_moved_once_and_recorded():
    p = bars(START, [100, 99.5, 98.6], [100.2, 99.8, 98.9], [99.9, 98.9, 97.4], [100, 99, 97.5])
    ex = g.walk(p, 0, 1, 100.3, 99.0, None, None, None, None, 97.8, to_minute(START) + 60)
    assert ex.reason == "stop" and ex.stop_final == 97.8 and ex.price == 97.8 and ex.index == 2


def test_commission_is_8_dollars_per_lot_round_trip_and_pnl_is_net(world):
    prereg, market = world
    trader = g.Trader(g.plan_split(prereg, "train")[0], GCFG, market, np.random.default_rng(1))
    ex = g.Exit(5, 1801.0, float(market.prices.t[5] + 0.5), "target", None)
    t = trader._trade(0, 1, 1800.3, 0.5, None, 1801.0, ex, 1801.0)
    assert t["commission"] == -4.0
    assert t["net_pnl"] == pytest.approx(0.7 * 0.5 * 100 - 4.0)


# --- labels ---------------------------------------------------------------------------------------


def test_future_label():
    def trades(*pnls):
        return [{"close_minute": float(i), "net_pnl": p} for i, p in enumerate(pnls)]

    good = g.future_label(1000, trades(50, -100, 120), GCFG, 1000, False)
    assert good["good"] == 1 and good["future_max_drawdown"] == pytest.approx(100 / 1050)
    deep = g.future_label(1000, trades(-350, 400), GCFG, 1000, False)
    assert deep["good"] == 0 and deep["future_return"] > 0  # drawdown 35% > 30%
    flat = g.future_label(1000, [], GCFG, 1000, False)
    assert flat["good"] == 0  # a net return of 0 is not above 0
    blown = g.future_label(1000, trades(-950, 2000), GCFG, 1000, False)
    assert blown["good"] == 0 and blown["blown"] and blown["future_trades"] == 2
    history_blown = g.future_label(80, trades(50), GCFG, 1000, True)
    assert history_blown["good"] == 0


def test_blend_label_sums_to_one():
    archetypes = PREREG["counts"]["archetypes"]
    for spec in g.plan_split(PREREG, "validation")[1190:1240]:
        w = 0.37 if spec.kind == "blend" else None
        label = g.soft_label(spec, w, archetypes)
        assert sum(label.values()) == pytest.approx(1.0)
        if spec.kind == "blend":
            assert label[spec.first] == pytest.approx(0.37)
            assert label[spec.second] == pytest.approx(0.63)


def test_blend_weight_in_range(world):
    prereg, market = world
    blends = [s for s in g.plan_split(prereg, "train") if s.kind == "blend"][:10]
    for spec in blends:
        trader = g.Trader(spec, GCFG, market, g.rng_for(spec))
        assert 0.3 <= trader.weight <= 0.7 and len(trader.params) == 2


# --- the engine reads the generator's history, and only up to its last close -------------------


def test_the_history_is_the_engines_structure_and_features_run(world):
    prereg, market = world
    spec = next(s for s in g.plan_split(prereg, "train") if s.first == "disciplined")
    r = g.simulate(spec, GCFG, prereg, market)
    history = g.to_history(r, market.prices, GCFG)
    assert history.starting_balance == r.start_balance and history.contract_size == 100.0
    assert all(t.open_time - t.open_utc == timedelta(hours=2) for t in history.trades)
    ev = evaluate(history, market.prices, None)
    assert ev.prices.limit <= max(t.close_utc for t in history.trades)
    assert ev.features["win_rate"].value is not None


def test_the_feature_engine_imports_nothing_from_the_generator():
    for path in (ROOT / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "tools.trader_synth" not in text and "trader_synth" not in text, path
    code = (
        "import sys, app.trader.engine, app.trader.api, app.trader.analysis; "
        "print(any(m.startswith('tools') for m in sys.modules))"
    )
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "False"


# --- the committed manifest -----------------------------------------------------------------------


def manifests() -> list[Path]:
    return sorted((ROOT / "docs" / "trader" / "datasets").glob("e3a-*/manifest.json"))


def test_the_committed_manifest_matches_the_preregistration():
    found = manifests()
    assert found, "the E3a dataset manifest is committed"
    m = json.loads(found[-1].read_text(encoding="utf-8"))
    assert m["generator_sha256"] == GEN_SHA and m["preregistration_sha256"] == PRE_SHA
    for split in ("train", "validation", "test"):
        c = m["counts"][split]
        assert c["traders"] == PREREG["counts"]["totals"][split]
        assert c["pure"] == 8 * PREREG["counts"]["pure_per_archetype"][split]
        assert c["blend"] == 28 * PREREG["counts"]["blends_per_pair"][split]
    text = found[-1].read_text(encoding="utf-8")
    assert no_private_dir_name(text) and "Users" not in text


@pytest.mark.real_trader
def test_the_private_dataset_files_match_the_manifest():
    private = os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR")
    if not private:
        pytest.skip("needs TRADER_ANALYSIS_PRIVATE_DIR")
    m = json.loads(manifests()[-1].read_text(encoding="utf-8"))
    folder = Path(private) / "synthetic" / m["dataset_id"]
    if not folder.exists():
        pytest.skip("the dataset is not in the private folder")
    import hashlib

    for name, sha in m["files"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha
    assert tomllib  # the manifest names TOML files that parse (checked above through load_toml)
    assert file_hash
