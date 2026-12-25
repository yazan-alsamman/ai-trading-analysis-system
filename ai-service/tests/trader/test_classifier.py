"""Step E4a: the trader-type classifier (preregistration E4a-classifier-v1).

The pipeline tests run on random toy traders (no private data); the committed-model tests load
``app/trader/models/``. Nothing here reads the dataset's test split, and one test proves the
E4a code cannot.
"""

import copy
import inspect
import json
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.trader import classifier as rt
from tests.trader.timing import assert_within
from tools.trader_synth import classifier as C

SCORE_V3_SHA256 = "20631ebaa7863ce809762a30a2e73952b0d8efdfc37e52adf9a676e7f985565e"
LAYER_B_FILES = ("layer_b_logistic.json", "layer_b_runtime.json")
EXCLUDED = ("edge_pvalue", "skill_vs_random", "ea_share", "symbol_count", "symbol_hhi")
GRIDS = {
    "lightgbm": [{"num_leaves": 7, "min_child_samples": 20, "feature_fraction": 1.0}],
    "logistic": [{"C": 0.1}],
    "random_forest": [{"max_features": "sqrt", "min_samples_leaf": 5}],
}


def toy(n=400, seed=0):
    rng = np.random.default_rng(seed)
    a = rng.integers(0, 8, n)
    b = np.where(rng.random(n) < 0.35, (a + 1 + rng.integers(0, 7, n)) % 8, -1)
    w = np.where(b >= 0, rng.uniform(0.3, 0.7, n), 1.0)
    x = rng.normal(size=(n, len(rt.input_columns())))
    x[:, :8] += np.eye(8)[a] * 2.0
    nan = rng.random((n, len(rt.NUMERIC))) < 0.1
    x[:, : len(rt.NUMERIC)][nan] = np.nan
    x[:, len(rt.NUMERIC) : 2 * len(rt.NUMERIC)] = nan
    return x, C.Labels(a, b, w)


def small_prereg():
    prereg = copy.deepcopy(C.load_prereg())
    prereg["models"]["lightgbm"]["fixed"].update(max_rounds=60, early_stopping_rounds=10,
                                                 num_threads=1)  # fmt: skip
    prereg["models"]["random_forest"]["fixed"].update(n_estimators=30, n_jobs=1)
    return prereg


@pytest.fixture(scope="module")
def pipeline():
    x, lab = toy()
    return x, lab, C.fit_pipeline(x, lab, small_prereg(), grids=GRIDS, log=lambda m: None)


# --- the test split ------------------------------------------------------------------------------


def test_the_loader_refuses_the_test_split(tmp_path):
    for name in ("traders", "trades", "features", "e4a/v3", "e3b/v3"):
        with pytest.raises(C.TestSplitRefused):
            C.read_table(tmp_path, "test", name)
    with pytest.raises(C.TestSplitRefused):
        C.init_worker(str(tmp_path), "test")


def test_the_e4a_code_never_opens_a_test_file(tmp_path, monkeypatch):
    folder = tmp_path / "synthetic" / C.DATASET
    (folder / "e4a").mkdir(parents=True)
    traders = pd.DataFrame({"trader_id": ["t1", "t2"], "kind": ["pure", "blend"],
                            "first": ["gambler", "novice"], "second": [None, "revenge"],
                            "weight": [np.nan, 0.6], "regime": "up/low", "sizing": "percent",
                            "start_year": 2018, "account_size": 1000.0,
                            "history_end": pd.Timestamp("2018-06-01")})  # fmt: skip
    v3 = pd.DataFrame({"trader_id": ["t1", "t2"], "trades": [50, 12]})
    for c in C.DETECTOR_COLUMNS:
        v3[c] = [1.0, None]
    for split in ("train", "validation"):
        traders.to_parquet(folder / f"{split}_traders.parquet")
        v3.to_parquet(folder / "e4a" / f"{split}_v3.parquet")
    (folder / "test_traders.parquet").write_bytes(b"not a parquet file")
    opened = []
    real = pd.read_parquet
    monkeypatch.setattr(
        C.pd, "read_parquet", lambda path, *a, **k: opened.append(str(path)) or real(path, *a, **k)
    )
    for split in ("train", "validation"):
        out = C.load_split(tmp_path, split)
        assert list(out["X"].columns) == rt.input_columns() and len(out["meta"]) == 2
    assert opened and not any(Path(p).name.startswith("test_") for p in opened)
    # every dataset read in the module goes through read_table
    assert inspect.getsource(C).count("read_parquet(") == 1


# --- inputs --------------------------------------------------------------------------------------


def test_no_excluded_column_is_an_input():
    cols = rt.input_columns()
    assert len(cols) == 94 and len(set(cols)) == 94
    assert rt.inputs_sha256() == C.load_prereg()["inputs"].get("list_sha256", rt.inputs_sha256())
    for name in EXCLUDED:
        assert not any(c == name or c.startswith(f"{name}__") for c in cols), name
    for bad in (
        "d_",
        "rule_",
        "cap_",
        "pa_",
        "pb_",
        "skill",
        "sizing",
        "regime",
        "account",
        "start_year",
        "weight",
        "seed",
        "target",
        "actual",
        "history_",
    ):
        assert not any(c.startswith(bad) for c in cols), bad
    assert set(C.load_prereg()["inputs"]["numeric"]) == set(rt.NUMERIC)


def test_detector_outputs_and_layer_a_never_reach_the_inputs():
    table = pd.DataFrame([{"f_no_sl_rate": 0.2, "f_style": "scalper", "d_martingale_flag": True,
                           "d_martingale_strength": 0.9, "rule_total": 40.0}])  # fmt: skip
    x = rt.inputs_frame(table)
    assert list(x.columns) == rt.input_columns()
    assert x.loc[0, "no_sl_rate"] == 0.2 and x.loc[0, "style=scalper"] == 1.0
    assert x.loc[0, "risk_cv__missing"] == 1.0 and np.isnan(x.loc[0, "risk_cv"])
    assert x.loc[0, "main_session__missing"] == 1.0


# --- labels, folds, preprocessing, calibration, OOD -----------------------------------------------


def test_blend_rows_stay_together():
    lab = C.Labels([0, 3, 5], [-1, 4, 1], [1.0, 0.6, 0.3])
    rows, y, w = C.expand([0, 1, 2], lab)
    assert sorted(zip(rows.tolist(), y.tolist(), np.round(w, 2).tolist(), strict=True)) == [
        (0, 0, 1.0), (1, 3, 0.6), (1, 4, 0.4), (2, 1, 0.7), (2, 5, 0.3)]  # fmt: skip
    assert lab.strata().tolist() == [0, 3, 1]
    x, toy_lab = toy()
    folds = C.cv_folds(toy_lab, 5, 1)
    seen = np.concatenate([va for _, va in folds])
    assert sorted(seen.tolist()) == list(range(len(toy_lab)))  # each trader in one fold only
    fit, hold = C.holdout_split(toy_lab, 0.2, 2)
    assert not set(fit) & set(hold) and len(fit) + len(hold) == len(toy_lab)


def test_soft_log_loss_counts_a_blend_once():
    lab = C.Labels([0, 1], [-1, 2], [1.0, 0.75])
    p = np.full((2, 8), 0.01)
    p[0, 0], p[1, 1], p[1, 2] = 0.93, 0.6, 0.33
    expected = -(np.log(0.93) + 0.75 * np.log(0.6) + 0.25 * np.log(0.33)) / 2
    assert abs(C.log_loss_soft(p, lab) - expected) < 1e-12


def test_preprocessing_and_early_stopping_see_only_fold_training_traders(pipeline):
    _, _, fp = pipeline
    audit = fp["audit"]
    hold = set(audit["hold_traders"].tolist())
    train_sets = [set(s.tolist()) for s in audit["cv_fold_train"]]
    valid_sets = [set(s.tolist()) for s in audit["cv_fold_valid"]]
    assert audit["cv_prep_traders"] and audit["early_stopping_traders"]
    for group in ("cv_prep_traders", "early_stopping_traders"):
        for k, s in enumerate(audit[group]):
            s = set(s.tolist())
            fold = k % len(train_sets)
            assert s <= train_sets[fold] and not s & valid_sets[fold] and not s & hold, group
    for s in train_sets + valid_sets:
        assert not s & hold


def test_the_calibrator_sees_only_the_hold_out_and_the_ood_model_only_the_fitting_part(pipeline):
    x, lab, fp = pipeline
    audit = fp["audit"]
    assert np.array_equal(audit["calibrator_traders"], fp["hold_idx"])
    assert np.array_equal(audit["ood_traders"], fp["fit_idx"])
    assert not set(audit["ood_traders"]) & set(fp["hold_idx"])
    assert fp["ood"].n_features_in_ == x.shape[1]
    assert "validation" not in inspect.signature(C.fit_pipeline).parameters
    p = fp["refits"][fp["final"]].predict(x[:20])
    q = rt.calibrate(p, fp["calibrators"])
    assert np.allclose(q.sum(axis=1), 1.0)


def test_the_selection_rule():
    base = {"losses": [1.0] * 5, "mean": 1.0}
    cv = {"lightgbm": base, "logistic": {"losses": [1.1] * 5, "mean": 1.1},
          "random_forest": {"losses": [0.9, 1.0, 1.1, 0.95, 1.05], "mean": 1.0}}  # fmt: skip
    assert C.choose_final(cv)[0] == "lightgbm"
    cv["logistic"] = {"losses": [0.90, 0.91, 0.89, 0.90, 0.92], "mean": 0.904}
    final, tests = C.choose_final(cv)
    assert final == "logistic" and tests["logistic"]["qualifies"]


# --- output rule ---------------------------------------------------------------------------------


def test_unclear_and_ood_rules():
    p = np.array([[0.70] + [0.3 / 7] * 7, [0.39] + [0.61 / 7] * 7, [0.80] + [0.2 / 7] * 7])
    out = rt.decide(p, np.array([False, False, True]))
    assert out[0]["label"] == "conservative" and not out[0]["unclear"]
    assert out[1]["label"] == rt.UNCLEAR_LABEL and out[1]["reasons"] == ["low_probability"]
    assert out[2]["label"] == rt.UNCLEAR_LABEL and out[2]["reasons"] == ["out_of_distribution"]
    assert rt.decide(np.array([[0.40] + [0.6 / 7] * 7]), np.array([False]))[0]["unclear"] is False


def test_an_all_zero_calibrated_row_keeps_its_probabilities():
    class Zero:
        def predict(self, v):
            return np.zeros(len(v))

    p = np.array([[0.5, 0.5, 0, 0, 0, 0, 0, 0]])
    assert np.array_equal(rt.calibrate(p, [Zero()] * 8), p)


# --- determinism ---------------------------------------------------------------------------------


def test_fitting_twice_gives_identical_models_and_predictions():
    x, lab = toy(n=300, seed=5)
    prereg = small_prereg()
    idx = np.arange(250)
    for family, cfg in (
        ("lightgbm", GRIDS["lightgbm"][0]),
        ("random_forest", GRIDS["random_forest"][0]),
    ):
        a = C.fit_model(family, cfg, x, lab, idx, prereg)
        b = C.fit_model(family, cfg, x, lab, idx, prereg)
        assert np.array_equal(a.predict(x[250:]), b.predict(x[250:])), family
        if family == "lightgbm":
            assert a.model.model_to_string() == b.model.model_to_string()


# --- committed model -----------------------------------------------------------------------------


def test_score_v3_is_unchanged():
    from app.trader.engine.config import DEFAULT_PATH, file_hash

    assert file_hash(DEFAULT_PATH.read_bytes()) == SCORE_V3_SHA256


def test_the_committed_model_is_the_main_model():
    manifest = json.loads((rt.MODELS_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["inputs"] == rt.input_columns()
    assert manifest["inputs_sha256"] == rt.inputs_sha256()
    assert not any(c.startswith("d_") for c in manifest["inputs"])
    assert manifest["preregistration_sha256"] == C.PREREG_E4A_SHA256
    model = rt.TraderClassifier.load()
    assert manifest["family"] == model.manifest["family"] == "lightgbm"
    assert model.model.num_features == len(rt.input_columns())
    assert model.model.num_class == len(rt.CLASSES)
    # the runtime export was made from exactly these E4a files
    assert model.manifest["exported_from"] == {"manifest.json": rt.MANIFEST_SHA256,
                                                **manifest["files"]}  # fmt: skip
    names = sorted(p.name for p in rt.MODELS_DIR.iterdir() if p.is_file())
    assert not any("ablation" in n or "baseline" in n or "comparison" in n for n in names)
    allowed = (
        set(manifest["files"])
        | set(model.manifest["files"])
        | {"manifest.json", "classifier_runtime.json", ".gitattributes", *LAYER_B_FILES}
    )
    assert allowed >= set(names)


def test_model_hashes_are_verified_at_load(tmp_path):
    copy_dir = tmp_path / "models"
    shutil.copytree(rt.MODELS_DIR, copy_dir)
    rt.TraderClassifier.load(copy_dir)  # untouched: loads
    manifest = json.loads((copy_dir / "classifier_runtime.json").read_text(encoding="utf-8"))
    for role in ("model", "calibrator", "ood", "preprocessing"):
        target = copy_dir / manifest["roles"][role]
        original = target.read_bytes()
        target.write_bytes(original[:-1] + b" \n")  # one byte added, still valid JSON
        with pytest.raises(rt.ModelIntegrityError):
            rt.TraderClassifier.load(copy_dir)
        target.write_bytes(original)
    (copy_dir / "classifier_runtime.json").write_text("{}", encoding="utf-8")
    with pytest.raises(rt.ModelIntegrityError):
        rt.TraderClassifier.load(copy_dir)


def test_the_classifier_returns_probabilities_and_a_label():
    model = rt.TraderClassifier.load()
    assert model.classify({}, trades=5)["status"] == "insufficient_history"
    out = model.classify({"no_sl_rate": 0.0, "win_rate": 0.5, "style": "intraday"}, trades=50)
    assert out["status"] == "classified"
    assert abs(sum(out["probabilities"].values()) - 1.0) < 1e-9
    assert out["label"] in (*rt.CLASSES, rt.UNCLEAR_LABEL)


def test_classifying_a_demo_report_is_fast(capsys):
    """B4: one timing check on a demo fixture; nothing about it is printed or asserted."""
    from app.trader.engine import evaluate
    from app.trader.engine.config import load_engine_config
    from app.trader.news import load_calendar
    from tests.trader.test_engine_convert import convert

    model = rt.TraderClassifier.load()
    *_, history = convert("scenario_fxpro_demo.html")
    started = time.perf_counter()
    ev = evaluate(history, None, load_calendar(), load_engine_config())
    features = {n: f.value for n, f in ev.features.items()}
    model.classify(features, trades=len(history.trades))
    elapsed = time.perf_counter() - started
    assert capsys.readouterr().out == ""
    assert_within(elapsed, 5.0, "classifying a demo report")
