"""Leakage tests for the meta-labeling filter.
Run: python -m pytest research/design/filter/test_filter_leakage.py -q"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pipeline import Config, folds, inner_blocks, resolved_outcome_features, train_mask, uniqueness, walk_forward  # noqa: E402

warnings.filterwarnings("ignore")


def synthetic_events(n=6000, seed=0):
    """Candidates every 15 min (trading hours), random holding 5..240 min."""
    rng = np.random.default_rng(seed)
    t = pd.date_range("2017-01-02 01:15", periods=n * 2, freq="15min")
    t = t[(t.hour >= 1) & (t.hour < 23) & (t.dayofweek < 5)][:n]
    hold = rng.integers(5, 240, n)
    pos = ((t - t[0]) / pd.Timedelta(minutes=1)).astype(int).to_numpy()
    ev = pd.DataFrame({"event_id": np.arange(n), "t": t, "setup": rng.choice(["s1", "s2"], n),
                       "side": rng.choice([-1, 1], n), "entry_pos": pos + 1, "exit_pos": pos + hold})
    ev["t_exit"] = ev["t"] + pd.to_timedelta(hold + 1, unit="m")
    ev["win"] = rng.integers(0, 2, n)
    ev["r"] = np.where(ev["win"] == 1, 0.8, -1.0) + rng.normal(0, 0.05, n)
    return ev


@pytest.mark.parametrize("cut", ["2017-02-15 10:37", "2017-03-20 16:02", "2017-04-11 02:59"])
def test_resolved_features_ignore_unresolved_outcomes(cut):
    ev = synthetic_events()
    cut = pd.Timestamp(cut)
    a = resolved_outcome_features(ev)
    ev2 = ev.copy()
    unresolved = ev2["t_exit"] >= cut                       # not known at the cut yet
    rng = np.random.default_rng(1)
    ev2.loc[unresolved, "win"] = rng.integers(0, 2, unresolved.sum())
    ev2.loc[unresolved, "r"] = rng.normal(0, 1, unresolved.sum())
    b = resolved_outcome_features(ev2)
    keep = ev["t"] <= cut
    assert keep.sum() > 1000
    pd.testing.assert_frame_equal(a[keep], b[keep])


def test_planted_leak_is_caught():
    """Same check on a deliberately leaky version (outcome 'known' at entry time t)
    must fail: proves the test above has teeth."""
    ev = synthetic_events()
    ev["t_known_leaky"] = ev["t"] - pd.Timedelta(seconds=1)
    cut = pd.Timestamp("2017-03-20 16:02")
    a = resolved_outcome_features(ev, known_col="t_known_leaky")
    ev2 = ev.copy()
    unresolved = ev2["t_exit"] >= cut
    ev2.loc[unresolved, "win"] = 1 - ev2.loc[unresolved, "win"]
    ev2.loc[unresolved, "r"] = -ev2.loc[unresolved, "r"]
    b = resolved_outcome_features(ev2, known_col="t_known_leaky")
    keep = ev["t"] <= cut
    with pytest.raises(AssertionError):
        pd.testing.assert_frame_equal(a[keep], b[keep])


def test_purge_and_inner_blocks():
    ev = synthetic_events(20000)
    cfg = Config(test_start="2017-09-01", test_end="2017-12-31", cal_months=2, es_months=1)
    for a, b in folds(cfg):
        m = train_mask(ev, a, cfg)
        assert (ev.loc[m, "t_exit"] < a - cfg.embargo).all()
        tr = ev[m]
        fit, es, cal = inner_blocks(tr, a, cfg)
        assert not (fit & es).any() and not (es & cal).any() and not (fit & cal).any()
        cal_a = a - pd.DateOffset(months=cfg.cal_months)
        es_a = cal_a - pd.DateOffset(months=cfg.es_months)
        assert (tr.loc[fit, "t_exit"] < es_a - cfg.embargo).all()
        assert (tr.loc[es, "t_exit"] < cal_a - cfg.embargo).all()
        assert (tr.loc[cal, "t"] >= cal_a).all()


def test_uniqueness_toy():
    # AFML-style toy: events [0,2], [2,3], [4,5] on bars 0..5
    u = uniqueness(np.array([0, 2, 4]), np.array([2, 3, 5]))
    # bar concurrency: b0=1 b1=1 b2=2 b3=1 b4=1 b5=1
    np.testing.assert_allclose(u, [(1 + 1 + 0.5) / 3, (0.5 + 1) / 2, 1.0])


PSEUDO = HERE / "output" / "pseudo_events.parquet"


@pytest.mark.skipif(not PSEUDO.exists(), reason="run run_prototype.py first")
def test_test_fold_labels_are_never_read():
    """Permuting the labels of the test fold must not change any prediction,
    threshold or grade of that fold."""
    from run_prototype import load
    ev, F = load()
    k = (ev["t"] < "2018-07-01").to_numpy()
    ev, F = ev[k].reset_index(drop=True), F[k].reset_index(drop=True)
    cfg = Config(test_start="2018-04-01", test_end="2018-06-30 23:59")
    o1, f1 = walk_forward(ev, F, cfg, models=("lgb", "lr"), log=lambda *_: None)
    ev2 = ev.copy()
    te = (ev2["t"] >= "2018-04-01").to_numpy()
    rng = np.random.default_rng(3)
    perm = rng.permutation(te.sum())
    ev2.loc[te, "win"] = ev2.loc[te, "win"].to_numpy()[perm]
    ev2.loc[te, "r"] = ev2.loc[te, "r"].to_numpy()[perm]
    o2, f2 = walk_forward(ev2, F, cfg, models=("lgb", "lr"), log=lambda *_: None)
    for c in ["p_lgb", "sel_lgb", "grade_lgb", "p_lr", "sel_lr", "grade_lr"]:
        assert (o1[c].to_numpy() == o2[c].to_numpy()).all(), c
    np.testing.assert_array_equal(f1["tau"].to_numpy(), f2["tau"].to_numpy())
