"""Generator v1.2 and the E3a2 dataset (step E3a2): the broker's commission and swap, sizing modes
and the 0.01-lot floor, the trailing 20-day regime, quota selection that never sees a label or a
feature, 50/50 direction, determinism and the pre-registered counts. No test here needs private
data, except the last one."""

import json
import math
import os
from dataclasses import replace
from datetime import date, datetime, timedelta
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from app.trader.engine.config import file_hash
from tests.trader.test_generator import SESSIONS, random_walk
from tools.trader_synth import generator as g
from tools.trader_synth import quota
from tools.trader_synth.prices import to_minute

ROOT = Path(__file__).resolve().parents[2]
G12, G12_SHA = g.load_toml(g.GENERATOR_V12_PATH)
PRE2, PRE2_SHA = g.load_toml(g.PREREG_E3A2_PATH)
COSTS = G12["costs"]


def server(day: date, hour: int, minute: int = 0) -> float:
    """Minutes on the server clock (the clock swap is charged on)."""
    return float(to_minute(datetime(day.year, day.month, day.day, hour, minute)))


# --- broker specification ---


def test_v12_records_the_broker_specification():
    assert COSTS["commission_per_lot_per_deal"] == 3.5
    assert COSTS["swap_long_per_lot_night"] == -69.25
    assert COSTS["swap_short_per_lot_night"] == 17.15
    assert (COSTS["min_lot"], COSTS["lot_step"], COSTS["max_lot"]) == (0.01, 0.01, 500.0)
    assert G12["generator"]["contract_size"] == 100.0
    assert "commission_per_lot_round_trip" not in COSTS


@pytest.mark.parametrize(
    ("lots", "per_deal"),
    [(0.01, 0.04), (1.0, 3.50), (0.02, 0.07), (0.03, 0.11), (0.5, 1.75), (2.37, 8.30)],
)
def test_commission_is_rounded_half_up_per_deal(lots, per_deal):
    assert g.deal_commission(lots, 3.5) == per_deal


def test_a_001_lot_trade_pays_008_as_the_specification_explains():
    assert 2 * g.deal_commission(0.01, 3.5) == pytest.approx(0.08)


MON = date(2024, 1, 8)  # a Monday


@pytest.mark.parametrize(
    ("opened", "closed", "nights"),
    [
        ((MON, 10), (MON, 23, 59), 0),  # closed before 00:00: no swap
        ((MON, 10), (MON + timedelta(1), 10), 1),  # Monday night
        ((MON + timedelta(2), 10), (MON + timedelta(3), 10), 3),  # Wednesday night: triple
        ((MON + timedelta(4), 10), (MON + timedelta(7), 10), 1),  # Friday night, the weekend free
        ((MON, 10), (MON + timedelta(4), 10), 6),  # Mon 1 + Tue 1 + Wed 3 + Thu 1
        ((MON, 10), (MON + timedelta(7), 10), 7),  # a whole week
    ],
)
def test_swap_nights_at_the_server_day_change(opened, closed, nights):
    assert g.swap_nights(server(*opened), server(*closed)) == nights


def test_swap_money_long_pays_short_earns():
    assert g.swap_money(1, 1.0, 1, COSTS) == -69.25
    assert g.swap_money(1, 0.10, 3, COSTS) == pytest.approx(-20.78)  # -20.775 half up
    assert g.swap_money(-1, 0.01, 3, COSTS) == pytest.approx(0.51)
    assert g.swap_money(-1, 1.0, 0, COSTS) == 0.0


# --- a v1.2 world on a random-walk market --------------------------------------------------------


def v12_world(days: int = 330):
    start = date(2021, 1, 4)
    prices = random_walk(start, days)
    thresholds = g.regime_thresholds(prices, spans=(30, 90))
    d, logc = g.Regimes.daily(prices)
    regimes = g.Regimes(d, logc, thresholds["t_low"], thresholds["t_high"], thresholds["v_mid"])
    tt = g.trailing_thresholds(prices, 20)
    td, tlogc = g.Trailing.daily(prices)
    trailing = g.Trailing(td, tlogc, 20, tt["t_low"], tt["t_high"], tt["v_mid"])
    news = np.array([to_minute(datetime(2021, m, 5, 13, 30)) for m in range(2, 12)])
    market = g.Market(prices, SESSIONS, news, regimes, trailing)
    prereg = json.loads(json.dumps(PRE2))
    prereg["splits"] = {"train": {"start": str(start), "end": str(prices.end), "seed": 21}}
    prereg["counts"]["pure_per_archetype"] = {"train": 2}
    prereg["counts"]["blends_per_pair"] = {"train": 1}
    prereg["strata"]["history_targets"] = [20, 50]
    return prereg, market


@pytest.fixture(scope="module")
def world():
    return v12_world()


def trader_for(world, archetype="conservative", **shared):
    prereg, market = world
    spec = next(s for s in g.plan_split(prereg, "train") if s.first == archetype)
    t = g.Trader(spec, G12, market, g.rng_for(spec))
    t.shared.update(shared)
    return t


def test_swap_and_commission_reach_the_trade(world):
    t = trader_for(world)
    a = to_minute(datetime(2021, 3, 3, 9, 0))  # Wednesday, UTC (server = UTC + 2 here)
    commission, swap = t.costs_of(1, 0.10, float(a), float(a + 1440))
    assert commission == -0.70
    assert swap == g.swap_money(1, 0.10, 3, COSTS)
    commission, swap = t.costs_of(-1, 0.10, float(a), float(a + 600))
    assert (commission, swap) == (-0.70, 0.0)


# --- sizing (B2, B3) ---


def test_final_lot_floors_at_001_and_respects_the_margin():
    assert g.final_lot_v12(0.0004, 5.0, COSTS) == 0.01  # small account: over-risks at 0.01
    assert g.final_lot_v12(0.004, 5.0, COSTS) == 0.01
    assert g.final_lot_v12(0.237, 5.0, COSTS) == 0.24
    assert g.final_lot_v12(9.0, 0.5, COSTS) == 0.5  # margin cap
    assert g.final_lot_v12(0.3, 0.005, COSTS) is None  # not even 0.01 fits the margin


def test_fixed_lot_is_the_nearest_listed_lot_the_account_can_hold():
    listed = G12["sizing"]["fixed_lots"]
    assert g.nearest_listed_lot(0.04, listed, 10.0) == 0.05
    assert g.nearest_listed_lot(0.013, listed, 10.0) == 0.01
    assert g.nearest_listed_lot(0.0001, listed, 10.0) == 0.01
    assert g.nearest_listed_lot(3.0, listed, 10.0) == 1.0
    assert g.nearest_listed_lot(0.4, listed, 0.25) == 0.2  # 0.5 exceeds the margin


def _lots(t, mode, dist, risk=1.0, extra=1.0):
    q = dict(t.params[0], risk_pct=1.0, max_steps=0, size_after_loss=1.0, size_error_rate=0.0)
    i0 = int(np.flatnonzero(t.p.is_open)[5000])
    return t._lots_v12(i0, q, 0, risk, extra, dist, 1)


def test_each_sizing_mode_on_hand_made_inputs(world):
    contract = G12["generator"]["contract_size"]
    t = trader_for(world, sizing="percent")
    t.balance = 10_000.0
    assert _lots(t, 0, 5.0) == pytest.approx(10_000 * 1.0 / 100 / (5.0 * contract))  # 0.2
    assert _lots(t, 0, 10.0) == pytest.approx(0.1)  # percent risk: a wider stop, a smaller lot

    t = trader_for(world, sizing="fixed_lot")
    t.start_balance = t.balance = 10_000.0
    first = _lots(t, 0, 5.0)  # wanted 0.2 -> the listed 0.2
    assert first == 0.2
    assert _lots(t, 0, 10.0) == 0.2  # fixed lot: the same lot whatever the stop
    assert _lots(t, 0, 2.0, extra=2.0) == 0.4  # a rule break or tilt doubles it

    t = trader_for(world, sizing="erratic")
    t.balance = 10_000.0
    sizes = [_lots(t, 0, 5.0) for _ in range(400)]
    assert min(sizes) > 0
    sigma = np.std(np.log(np.array(sizes) / 0.2))
    assert sigma == pytest.approx(G12["sizing"]["erratic_sigma"], rel=0.15)


def test_sizing_mode_and_session_preference_do_not_depend_on_the_archetype():
    """The trader-level draws share their shares across archetypes (novice's sizing excepted, as the
    guide defines it); checked on 3,000 draws per archetype."""
    out = {}
    for a in ("conservative", "gambler", "overtrader"):
        spec = g.Spec("train", 0, "x", "pure", a, None, 20, 2020, ("up", "high"), 5)
        modes, narrow = [], []
        for k in range(3000):
            sh = g.draw_shared_v12(
                G12, replace(spec, index=k), None, g.rng_for(replace(spec, index=k))
            )
            modes.append(sh["sizing"])
            narrow.append(sh["window"] is not None)
        out[a] = (modes.count("fixed_lot") / 3000, np.mean(narrow))
    for share, narrow in out.values():
        assert share == pytest.approx(G12["sizing"]["shares"][0], abs=0.035)
        assert narrow == pytest.approx(G12["common"]["narrow_window_share"], abs=0.025)


def test_narrow_window_traders_enter_only_inside_their_window(world):
    prereg, market = world
    for spec in g.plan_split(prereg, "train")[:16]:
        t = g.Trader(spec, G12, market, g.rng_for(spec))
        t.shared["window"] = (9, 2)
        q = dict(t.params[0], trades_per_day=20.0)
        day = to_minute(datetime(2021, 3, 3)) // 1440
        for k in g._day_entries(t, day, q, t.rng):
            assert 9 <= market.server_hour[k] < 11


# --- direction (B5) ---


def test_direction_is_a_fair_coin_without_skill(world):
    t = trader_for(world, skill=0.0)
    i0 = int(np.flatnonzero(t.p.is_open)[3000])
    sides = [t._side_v12(i0, int(t.p.t[i0]), 60.0, None) for _ in range(4000)]
    assert np.mean(np.array(sides) > 0) == pytest.approx(0.5, abs=0.03)


def test_negative_skill_takes_the_wrong_side(world):
    t = trader_for(world, skill=-1.0)
    p = t.p
    i0 = int(np.flatnonzero(p.is_open)[3000])
    j = max(int(np.searchsorted(p.t, p.t[i0] + 60, side="right")) - 1, i0)
    move = 1 if p.c[j] >= p.o[i0] else -1
    assert {t._side_v12(i0, int(p.t[i0]), 60.0, None) for _ in range(50)} == {-move}
    t.shared["skill"] = 1.0
    assert {t._side_v12(i0, int(p.t[i0]), 60.0, None) for _ in range(50)} == {move}
    assert t._side_v12(i0, int(p.t[i0]), 60.0, -move) == -move  # revenge keeps its side


# --- regime (B6) ---


def test_regime_uses_the_trailing_20_trading_days_only():
    days = np.arange(18_000, 18_060)
    rising = np.log(1800 + 2.0 * np.arange(60) + np.sin(np.arange(60)))
    tr = g.Trailing(days, rising, 20, -0.3, 0.5, 0.1)
    assert tr.label_at(19) is None  # fewer than 20 trading days behind it
    assert tr.label_at(30)[0] == "up"
    crash = rising.copy()
    crash[31:] = np.log(1000 - np.arange(29))  # a crash AFTER day 30
    later = g.Trailing(days, crash, 20, -0.3, 0.5, 0.1)
    assert later.label_at(30) == tr.label_at(30)  # nothing after the last trade is read
    assert later.label_at(55)[0] == "down"
    assert tr.at(float((18_030 + 0.5) * 1440)) == tr.label_at(30)


def test_every_simulated_trader_has_a_regime(world):
    prereg, market = world
    for spec in g.plan_split(prereg, "train")[:24]:
        r = g.simulate(spec, G12, prereg, market)
        assert r.regime is not None


# --- quota selection (B7) ---


def _cands():
    out = []
    rng = np.random.default_rng(3)
    for k in range(160):
        group = "gambler" if k < 80 else "conservative+gambler"
        regime = ["up/high", "up/low", "down/high", "down/low", "range/high", "range/low"][
            int(rng.integers(6))
        ]
        out.append(quota.view(k, group, [20, 50, 100, 300][k % 4], regime, 2016 + k % 7))
    return out


def test_quota_keeps_the_exact_counts_and_balances_cells():
    kept = set(quota.select(_cands(), {"gambler": 50, "conservative+gambler": 50}))
    assert len(kept) == 100
    cands = _cands()
    for group in ("gambler", "conservative+gambler"):
        mine = [c for c in cands if c["group"] == group and c["candidate"] in kept]
        assert len(mine) == 50
        per_target = {t: sum(c["target"] == t for c in mine) for t in (20, 50, 100, 300)}
        assert max(per_target.values()) - min(per_target.values()) <= 4


def test_quota_never_receives_a_label_or_a_feature():
    cands = _cands()
    leaked = [dict(c, good=1) for c in cands]
    with pytest.raises(ValueError, match="good"):
        quota.select(leaked, {"gambler": 10})
    with pytest.raises(ValueError, match="f_expectancy_r"):
        quota.select([dict(c, f_expectancy_r=0.1) for c in cands], {"gambler": 10})
    assert set(quota.view(1, "g", 20, "up/high", 2020)) == quota.FIELDS
    assert set(PRE2["selection"]["reads"]) == quota.FIELDS


def test_quota_result_depends_only_on_the_view():
    cands = _cands()
    a = quota.select(cands, {"gambler": 40, "conservative+gambler": 40})
    b = quota.select(list(reversed(cands)), {"gambler": 40, "conservative+gambler": 40})
    assert a == b


def test_build_dataset_passes_only_views_to_selection():
    src = (ROOT / "tools" / "trader_synth" / "build_dataset.py").read_text(encoding="utf-8")
    assert 'quota.select([c["view"] for c in cands], need)' in src
    body = src.split("def run_candidate")[1].split("\ndef ")[0]
    assert "label" not in body.replace("no label", "") and "evaluate" not in body


# --- determinism and counts ---


def test_v12_simulation_is_deterministic(world):
    prereg, market = world
    for spec in g.plan_split(prereg, "train")[::7][:6]:
        a = g.simulate(spec, G12, prereg, market)
        b = g.simulate(spec, G12, prereg, market)
        assert a.history == b.history and a.label == b.label and a.shared == b.shared


@pytest.mark.parametrize(("split", "pure", "pairs"), [("train", 700, 108), ("validation", 150, 23),
                                                      ("test", 150, 23)])  # fmt: skip
def test_e3a2_counts_and_candidates_as_preregistered(split, pure, pairs):
    plan = g.plan_split(PRE2, split)
    assert len(plan) == PRE2["counts"]["totals"][split] == 8 * pure + 28 * pairs
    cands = g.plan_candidates(PRE2, split)
    factor = PRE2["selection"]["candidate_factor"]
    archetypes = PRE2["counts"]["archetypes"]
    for a in archetypes:
        assert sum(s.kind == "pure" and s.first == a for s in cands) == math.ceil(factor * pure)
    for a, b in combinations(archetypes, 2):
        n = sum(s.kind == "blend" and (s.first, s.second) == (a, b) for s in cands)
        assert n == math.ceil(factor * pairs)
    assert PRE2["splits"][split]["seed"] not in (73001, 73002, 73003)


def test_v12_is_registered_and_hashed():
    assert PRE2["preregistration"]["generator_sha256"] == G12_SHA
    assert G12["generator"]["derived_from_sha256"] == g.load_toml(g.GENERATOR_PATH)[1]
    registry = (ROOT / "docs" / "trader" / "registry.md").read_text(encoding="utf-8")
    assert G12_SHA in registry and PRE2_SHA in registry
    assert file_hash(g.PREREG_E3A2_PATH.read_bytes()) == PRE2_SHA


def test_skill_centres_are_set_and_inside_the_clip():
    centres = G12["skill"]["centre"]
    assert set(centres) == set(PRE2["counts"]["archetypes"])
    lo, hi = G12["skill"]["clip"]
    assert all(lo <= v <= hi for v in centres.values())


# --- the dataset (private files) ---


def _manifest():
    found = sorted((ROOT / "docs" / "trader" / "datasets").glob("e3a2-*/manifest.json"))
    return json.loads(found[-1].read_text(encoding="utf-8")) if found else None


def test_committed_e3a2_manifest_matches_the_preregistration():
    m = _manifest()
    assert m is not None, "the E3a2 manifest is committed"
    assert m["generator_sha256"] == G12_SHA and m["preregistration_sha256"] == PRE2_SHA
    for split in ("train", "validation", "test"):
        assert m["counts"][split]["traders"] == PRE2["counts"]["totals"][split]
        assert m["candidates"][split]["kept"] == PRE2["counts"]["totals"][split]


@pytest.mark.skipif(not os.environ.get("TRADER_ANALYSIS_PRIVATE_DIR"), reason="private data")
def test_private_e3a2_files_match_the_manifest():
    import hashlib

    m = _manifest()
    folder = Path(os.environ["TRADER_ANALYSIS_PRIVATE_DIR"]) / "synthetic" / m["dataset_id"]
    for name, sha in m["files"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha


def test_integer_bar_lookup_matches_the_float_search():
    """E3a2 performance fix: last_bar_at_or_before(t, x) == searchsorted(t, x, "right") - 1
    for whole-minute bars, at exact bar minutes, between them, before the first and after the
    last bar (registry.md)."""
    from tools.trader_synth.generator import last_bar_at_or_before

    rng = np.random.default_rng(73299)
    t = np.cumsum(rng.integers(1, 90, size=5000)).astype(np.int64) + 25_000_000
    xs = np.concatenate([
        t.astype(np.float64),  # exactly on a bar
        t + 0.5, t - 1e-6, t + 1e-6,  # between bars
        rng.uniform(t[0] - 100, t[-1] + 100, size=20_000),
        [t[0] - 1.0, t[0] - 0.25, t[-1] + 0.75, t[-1] + 1000.0],
    ])  # fmt: skip
    for x in xs:
        x = float(x)
        assert last_bar_at_or_before(t, x) == int(np.searchsorted(t, x, side="right")) - 1


def test_progress_log_is_written_and_flushed(tmp_path):
    from tools.trader_synth.build_dataset import Progress

    log = tmp_path / "progress.log"
    p = Progress(log, "train", "evaluate", 2, every=3600)
    p.tick()
    p.tick()
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2  # the start line and the final line (the middle is throttled)
    assert "train" in lines[-1] and "2/2" in lines[-1] and "traders/min" in lines[-1]
