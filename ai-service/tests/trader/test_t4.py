"""Step T4 (preregistration T4-supplementary-v1): the single-opening guard, the pre-registration
hash check, no id or seed overlap, preprocessing fitted on training traders only, and the
first-N truncation. Every test works in a temporary folder and never opens the real test4."""

from __future__ import annotations

import numpy as np
import pytest

from tools.trader_synth import t4


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """The opening log and the results file moved to a temporary folder."""
    log = tmp_path / "t4" / "test4_opening.log"
    results = tmp_path / "T4_experiments.json"
    monkeypatch.setattr(t4, "OPENING_LOG", log)
    monkeypatch.setattr(t4, "RESULTS_PATH", results)
    return tmp_path, log, results


# --- the guard ------------------------------------------------------------------------------------


def test_guard_refuses_a_second_opening_and_changes_nothing(sandbox):
    tmp, log, results = sandbox
    log.parent.mkdir(parents=True)
    log.write_text('{"opened_utc": "2026-12-27T00:00:00+00:00"}\n', encoding="utf-8")
    before = log.read_bytes()
    with pytest.raises(t4.Test4Opened):
        t4.open_test4(tmp / "private", "abc1234")
    assert log.read_bytes() == before
    assert not results.exists()
    assert not (tmp / "private").exists()
    assert t4.openings() == 1


def test_guard_refuses_when_the_results_file_exists(sandbox):
    tmp, log, results = sandbox
    results.write_text("{}", encoding="utf-8")
    with pytest.raises(t4.Test4Opened):
        t4.open_test4(tmp / "private", "abc1234")
    assert not log.exists()
    assert results.read_text(encoding="utf-8") == "{}"


def test_opening_refuses_a_changed_preregistration(sandbox, monkeypatch):
    tmp, log, results = sandbox
    changed = tmp / "preregistration_T4.toml"
    changed.write_bytes(t4.PREREG_T4_PATH.read_bytes() + b"\n# one changed line\n")
    monkeypatch.setattr(t4, "PREREG_T4_PATH", changed)
    with pytest.raises(SystemExit, match="changed"):
        t4.open_test4(tmp / "private", "abc1234")
    assert not log.exists()
    assert not results.exists()


def test_the_registered_preregistration_loads():
    t = t4.load_prereg()
    assert t["preregistration"]["id"] == "T4-supplementary-v1"
    assert t["split"]["seed"] == 20261227
    assert t["experiment_b"]["n_values"] == [15, 30, 50, 100, 200]


# --- ids and seeds --------------------------------------------------------------------------------


def test_closed_tests_cannot_share_an_id_with_test4():
    assert all(t4.closed_rules_ok(["test4-00000", "test4-01843"]).values())
    assert not t4.closed_rules_ok(["test3-00001"])["T3 third test"]
    assert not t4.closed_rules_ok(["test-00001"])["E8a original test"]
    assert not t4.closed_rules_ok(["fresh-00001"])["Q2b fresh test"]


def test_id_overlap_counts_shared_ids():
    earlier = {"a": {"train-00001", "test4-00007"}, "b": {"validation-00002"}}
    assert t4.id_overlap({"test4-00007", "test4-00008"}, earlier) == {"a": 1, "b": 0}


def test_planned_test4_ids_and_seed_are_new():
    from tools.trader_synth.generator import plan_split

    prereg = t4.generator_prereg(t4.load_prereg())
    specs = plan_split(prereg, t4.SPLIT)
    ids = [s.trader_id for s in specs]
    assert len(ids) == 1844 and len(set(ids)) == 1844
    assert all(i.startswith("test4-") for i in ids)
    assert all(t4.closed_rules_ok(ids).values())
    assert {s.seed for s in specs} == {20261227}
    assert t4.seed_unused(20261227)
    for used in (73301, 73302, 73303, 20261224, 20261226):  # e3a3 splits, Q2b, T3
        assert not t4.seed_unused(used)


# --- preprocessing fitted on training traders only ----------------------------------------------


def test_mlp_preprocessing_is_fitted_on_the_training_indices_only():
    pytest.importorskip("sklearn")
    from app.trader.classifier import NUMERIC
    from tools.trader_synth import classifier as C
    from tools.trader_synth import t4_support as U4

    rng = np.random.default_rng(7)
    n, k = 120, len(NUMERIC)
    x = rng.normal(size=(n, len(C.input_columns())))
    block = x[:, :k]
    block[rng.random((n, k)) < 0.1] = np.nan
    train = np.arange(60)
    x[60:, :k] = 1e6  # traders outside the training indices: any leak would move the fit
    lab = C.Labels(np.arange(n) % 8, -np.ones(n, dtype=int), np.ones(n))
    cfg = {"hidden_layer_sizes": (4,), "alpha": 1e-4}
    m = U4.fit_mlp(cfg, x, lab, train, 1, t4.load_prereg())
    assert m.audit["prep_traders"].tolist() == train.tolist()
    np.testing.assert_allclose(m.prep.medians, np.nanmedian(x[train, :k], axis=0))
    z = np.where(np.isnan(x[train, :k]), m.prep.medians, x[train, :k])
    np.testing.assert_allclose(m.prep.scaler.mean_, z.mean(axis=0))
    np.testing.assert_allclose(m.prep.scaler.scale_, z.std(axis=0))
    assert m.prep.scaler.n_features_in_ == k  # flags and one-hot columns are not scaled
    out = m.prep.transform(x[:3])
    np.testing.assert_array_equal(out[:, k:], x[:3, k:])


# --- truncation -----------------------------------------------------------------------------------


def test_truncation_keeps_exactly_the_first_n_chronological_trades():
    rng = np.random.default_rng(3)
    rows = [
        {"trade_id": f"t{i:03d}", "open_minute": int(o), "close_minute": int(o + d)}
        for i, (o, d) in enumerate(
            zip(rng.integers(0, 10_000, 40), rng.integers(1, 500, 40), strict=True)
        )
    ]
    rows += [
        {"trade_id": "tie-b", "open_minute": 5, "close_minute": 7},
        {"trade_id": "tie-a", "open_minute": 5, "close_minute": 7},
        {"trade_id": "tie-c", "open_minute": 3, "close_minute": 7},
    ]
    rng.shuffle(rows)
    ordered = sorted(rows, key=lambda t: (t["close_minute"], t["open_minute"], t["trade_id"]))
    for n in (1, 5, 15, 43):
        kept = t4.truncate(rows, n)
        assert len(kept) == n
        assert kept == ordered[:n]
        assert all(
            a["close_minute"] <= b["close_minute"] for a, b in zip(kept, kept[1:], strict=False)
        )
    assert [t["trade_id"] for t in t4.truncate(rows, 43) if t["close_minute"] == 7][:3] == [
        "tie-c",
        "tie-a",
        "tie-b",
    ]
    assert t4.truncate(rows, None) == rows  # full history: as stored
    assert len(t4.truncate(rows, 100)) == len(rows)


# --- the weighted metrics equal T3's definitions at weight 1 --------------------------------------


def test_weighted_macro_f1_and_losses_equal_the_t3_definitions():
    pytest.importorskip("sklearn")
    from tools.trader_synth import classifier as C
    from tools.trader_synth import t4_support as U4

    rng = np.random.default_rng(11)
    n = 300
    probs = rng.dirichlet(np.ones(8), size=n)
    a = rng.integers(0, 8, n)
    b = np.where(rng.random(n) < 0.3, (a + 1) % 8, -1)
    w = np.where(b >= 0, 0.7, 1.0)
    lab = C.Labels(a, b, w)
    pure = lab.pure
    assert (
        abs(
            U4.macro_f1_w(a[pure], probs[pure].argmax(1), np.ones(pure.sum()))
            - C.macro_f1(probs, lab)
        )
        < 1e-12
    )
    assert abs(U4.trader_losses(probs, lab).mean() - C.log_loss_soft(probs, lab)) < 1e-12
    r1 = U4.paired_bootstrap(probs, probs[::-1].copy(), lab, 50, 20261227)
    r2 = U4.paired_bootstrap(probs, probs[::-1].copy(), lab, 50, 20261227)
    assert r1 == r2  # the seed fixes the resamples
