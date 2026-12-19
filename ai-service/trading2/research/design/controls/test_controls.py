"""Synthetic tests for the controls prototype. No market data is loaded.
Run: python -m pytest research/design/controls -q"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))

import stats as S  # noqa: E402
from matched_random import _keys, balance_report, geometry, matched_random, side_flip, time_shift  # noqa: E402
from proxy_labeler import label_market  # noqa: E402


# ---------------------------------------------------------------- fixtures
def synth_bars(start="2020-01-01", end="2020-03-31", seed=0):
    idx = pd.date_range(start, end + " 23:59", freq="1min")
    idx = idx[(idx.dayofweek < 5) & (idx.hour >= 1)]
    rng = np.random.default_rng(seed)
    c = 1500 + np.cumsum(rng.normal(0, 0.3, len(idx)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.random(len(idx)) * 0.2
    lo = np.minimum(o, c) - rng.random(len(idx)) * 0.2
    b = pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "spread_px": 0.2}, index=idx)
    b["mod"] = idx.hour * 60 + idx.minute
    b["dow"] = idx.dayofweek
    b["entry_blocked"] = False
    return b


def synth_events(bars, n=600, seed=1):
    rng = np.random.default_rng(seed)
    ok = np.flatnonzero((bars["mod"].to_numpy() > 120) & (bars["mod"].to_numpy() < 22 * 60))
    ok = ok[(bars.index[ok].minute % 5) == 4]
    pos = np.sort(rng.choice(ok, n, replace=False))
    side = np.where(rng.random(n) < 0.5, 1, -1)
    close = bars["close"].to_numpy()
    ep = close[pos]
    a = np.full(n, 1.0)
    return pd.DataFrame({
        "event_id": np.arange(n), "t": bars.index[pos], "pos": pos, "setup": rng.choice(["brk", "sweep", "pb"], n),
        "side": side, "entry_kind": "market", "entry_price": ep, "sl": ep - side * 1.5, "tp": ep + side * 2.0,
        "max_bars": 60, "atr_ref": a, "ev_width": rng.random(n),
    })


@pytest.fixture(scope="module")
def data():
    b = synth_bars()
    return b, synth_events(b), np.full(len(b), 1.0)


# ---------------------------------------------------------------- matched random arm
def test_matched_random_preserves_strata_side_geometry(data):
    bars, ev, atr_at = data
    r = matched_random(ev, bars, atr_at, seed=42)
    assert len(r) == len(ev)
    assert (r["side"].to_numpy() == ev["side"].to_numpy()).all()
    assert (r["setup"].to_numpy() == ev["setup"].to_numpy()).all()
    lvl0 = r["match_level"].to_numpy() == 0
    assert lvl0.mean() > 0.95
    ke, kr = _keys(pd.DatetimeIndex(ev["t"]), 5), _keys(pd.DatetimeIndex(r["t"]), 5)
    for k in ("ym", "dow", "hour", "grid"):
        assert (ke[k].to_numpy()[lvl0] == kr[k].to_numpy()[lvl0]).all()
    g0, g1 = geometry(ev, bars["close"].to_numpy()), geometry(r, bars["close"].to_numpy())
    np.testing.assert_allclose(g0.to_numpy(), g1.to_numpy(), atol=1e-9)
    assert r["pos"].is_unique
    assert r["ev_width"].isna().all()
    assert (r["pos"].to_numpy() != ev["pos"].to_numpy()).mean() > 0.95


def test_matched_random_seeds(data):
    bars, ev, atr_at = data
    a = matched_random(ev, bars, atr_at, seed=1)
    b = matched_random(ev, bars, atr_at, seed=1)
    c = matched_random(ev, bars, atr_at, seed=2)
    assert (a["pos"].to_numpy() == b["pos"].to_numpy()).all()
    assert (a["pos"].to_numpy() != c["pos"].to_numpy()).mean() > 0.9


def test_exclude_near_and_balance(data):
    bars, ev, atr_at = data
    r = matched_random(ev, bars, atr_at, seed=3, exclude_near=10)
    d = np.abs(r["pos"].to_numpy()[:, None] - ev["pos"].to_numpy()[None, :]).min(1)
    assert (d > 10).all()
    ev2 = ev.assign(hour=pd.DatetimeIndex(ev["t"]).hour, dow=pd.DatetimeIndex(ev["t"]).dayofweek)
    r2 = r.assign(hour=pd.DatetimeIndex(r["t"]).hour, dow=pd.DatetimeIndex(r["t"]).dayofweek)
    rep = balance_report(ev2, r2, ["hour", "dow", "side"])
    assert (rep["smd"].abs() < 0.05).all()


def test_holdout_guard(data):
    bars, ev, atr_at = data
    late = ev.copy()
    late.loc[0, "t"] = pd.Timestamp("2026-07-02 10:00")
    with pytest.raises(ValueError):
        matched_random(late, bars, atr_at, seed=0)


def test_time_shift_and_flip(data):
    bars, ev, atr_at = data
    s = time_shift(ev, bars, atr_at, 15)
    src = ev.set_index("event_id").loc[s["src_event_id"]]
    assert (s["pos"].to_numpy() == src["pos"].to_numpy() + 15).all()
    assert s.attrs["drop_rate"] < 0.05
    f = side_flip(ev, bars, atr_at)
    assert (f["side"].to_numpy() == -ev["side"].to_numpy()).all()
    assert (f["side"] * (f["entry_price"] - f["sl"]) > 0).all()
    assert (f["ev_width"].to_numpy() == ev["ev_width"].to_numpy()).all()


# ---------------------------------------------------------------- labeler
def test_labeler_matches_engine_on_random_walk(data):
    from engine.config import Costs
    from engine.data import Arrays
    from engine.sim import Manage, simulate
    bars, ev, atr_at = data
    arr = Arrays.from_frame(bars)
    sub = ev.iloc[:80]
    lab = label_market(arr, sub["pos"].to_numpy(), sub["side"].to_numpy(), 1.0, 1.5, 2.0, 60)
    for i in range(len(sub)):
        if not lab["filled"].iat[i]:
            continue
        s = pd.DataFrame([{"bar": int(sub["pos"].iat[i]), "side": int(sub["side"].iat[i]), "kind": "market",
                           "price": np.nan, "sl": lab["sl"].iat[i], "tp": lab["tp"].iat[i], "expiry": 1,
                           "atr": np.nan, "tag": "x", "grade": 1.0}])
        tr = simulate(arr, s, Manage(max_bars=60), Costs()).iloc[0]
        assert tr["r"] == pytest.approx(lab["r"].iat[i], abs=1e-9)
        assert tr["mfe_r"] == pytest.approx(lab["mfe_r"].iat[i], abs=1e-9)
        assert tr["mae_r"] == pytest.approx(lab["mae_r"].iat[i], abs=1e-9)
        assert tr["bars"] == lab["bars"].iat[i]


# ---------------------------------------------------------------- statistics
def _arm(rng, days, effect, day_sd=0.3, per_day=5.5, common=None):
    """Synthetic day tables: day shock (shared with the other arm when `common` given) + noise."""
    n = rng.poisson(per_day, len(days))
    shock = common if common is not None else rng.normal(0, day_sd, len(days))
    s = np.array([rng.normal(effect + shock[i], 0.95, k).sum() for i, k in enumerate(n)])
    return np.c_[s, n].astype(float)


def test_bootstrap_and_signflip_size_and_power():
    rng = np.random.default_rng(0)
    days = np.arange(400)
    rej_b = rej_p = 0
    n_sim = 60
    for _ in range(n_sim):
        common = rng.normal(0, 0.3, len(days))
        A = _arm(rng, days, -0.05, common=common)
        B = [_arm(rng, days, -0.05, common=common) for _ in range(3)]
        rej_b += S.boot_diff(A, B, n_boot=300)["p_one_sided"] < 0.05
        rej_p += S.signflip_test(A, B, n_perm=500)["p_one_sided"] < 0.05
    assert rej_b / n_sim < 0.15 and rej_p / n_sim < 0.15          # nominal 5%, loose MC tolerance
    common = rng.normal(0, 0.3, len(days))
    A = _arm(rng, days, 0.15, common=common)
    B = [_arm(rng, days, -0.05, common=common) for _ in range(3)]
    assert S.boot_diff(A, B, n_boot=500)["p_one_sided"] < 0.01
    assert S.signflip_test(A, B, n_perm=2000)["p_one_sided"] < 0.01


def test_block_bootstrap_widens_se_with_serial_dependence():
    rng = np.random.default_rng(1)
    T = 600
    e = np.zeros(T)
    for t in range(1, T):
        e[t] = 0.8 * e[t - 1] + rng.normal(0, 0.3)
    A = np.c_[e * 5 + rng.normal(0, 1, T), np.full(T, 5.0)]
    s1 = S.boot_mean(A, n_boot=600, mean_block=1)["se"]
    s10 = S.boot_mean(A, n_boot=600, mean_block=10)["se"]
    assert s10 > 1.5 * s1


def test_spa_null_and_alternative():
    rng = np.random.default_rng(2)
    D = rng.normal(0, 1, (500, 20))
    out = S.spa_test(D, n_boot=500)
    assert out["spa_c"] > 0.05 and out["rc"] > 0.05
    D[:, 3] += 0.3
    out = S.spa_test(D, n_boot=500)
    assert out["spa_c"] < 0.01 and out["best_k"] == 3


def test_deflated_sharpe_and_budget():
    assert S.expected_max_sr(1, 0.01) == 0.0
    assert S.expected_max_sr(100, 0.01) > S.expected_max_sr(10, 0.01) > 0
    rng = np.random.default_rng(3)
    r = rng.normal(0.05, 1, 1500)
    d1 = S.deflated_sharpe(r, 1, 0.001)["dsr"]
    d100 = S.deflated_sharpe(r, 100, 0.001)["dsr"]
    assert d100 < d1
    assert S.max_configs(0.015, 0.05) > S.max_configs(0.02, 0.05) > 1
    assert S.n_days_needed(1.0, 0.05) == pytest.approx((1.6449 + 0.8416) ** 2 / 0.0025, rel=1e-3)


def test_multiple_testing():
    p = np.array([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205])
    assert S.bh(p, 0.05).sum() == 2
    assert S.holm(p, 0.05).sum() == 1          # 0.008 > 0.05/7


def test_fixed_coverage():
    df = pd.DataFrame({"fold": np.repeat([0, 1], 100), "day": np.tile(np.repeat(np.arange(10), 10), 2),
                       "p_win": np.random.default_rng(4).random(200)})
    sel = S.fixed_coverage(df, per_day=2.0)
    assert sel.groupby(df["fold"]).sum().tolist() == [20, 20]


# ---------------------------------------------------------------- evaluation
def _oos(rng, n_days=600, per_day=40, skill=0.0):
    day = np.repeat(pd.date_range("2018-01-01", periods=n_days, freq="B"), per_day)
    q = rng.normal(0, 1, len(day))                      # latent quality
    r = np.clip(-0.2 + skill * q + rng.normal(0, 0.9, len(day)), -1.2, 1.5)
    p = 1 / (1 + np.exp(-(q if skill > 0 else rng.normal(0, 1, len(day)))))
    return pd.DataFrame({"day": day, "fold": day.year, "p_win": p, "r": r, "win": (r > 0).astype(float)})


def test_evaluate_pass_and_null():
    from evaluate import evaluate
    rng = np.random.default_rng(8)
    A = _oos(rng, skill=0.15)
    rep = evaluate({"A": [A], "B": [_oos(rng) for _ in range(3)], "D": [_oos(rng) for _ in range(3)]}, n_boot=300)
    assert rep["H1"]["verdict"] == "PASS" and rep["H3"]["verdict"] == "PASS"
    A0 = _oos(rng)
    rep0 = evaluate({"A": [A0], "B": [_oos(rng) for _ in range(3)]}, n_boot=300)
    assert rep0["H1"]["verdict"] in ("REFUTED", "INCONCLUSIVE")
