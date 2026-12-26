"""Models, metrics and figures of step T4 (preregistration T4-supplementary-v1). New code for this
step only.

Every definition is reused, not reimplemented: data, splits, rows and the T3 families from
tools.trader_synth.classifier; isotonic calibration (fit_calibrators), calibrate and the 0.005
floor from the engine (app.trader.classifier); every classifier metric from
tools.trader_synth.t3_support.classifier_block (T3's definitions: macro F1, weighted soft-label log
loss, Brier, top-label ECE, per-class F1, confusion, reliability). What is new here: the MLP and its
preprocessing, the paired bootstrap of experiment A, the trade-count metrics of experiment B (with
the bootstrap's resample weights; their point estimates are checked against the T3 definitions),
the timings and the figures.

Nothing here reads a test split; evaluate_records only sees the records it is given.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from tools.trader_synth import committee_style as S

ROOT = Path(__file__).resolve().parents[2]
VALIDATION_PATH = ROOT / "docs" / "trader" / "results" / "T4_validation.json"
RESULTS_PATH = ROOT / "docs" / "trader" / "results" / "T4_experiments.json"
OPENING_LOG = ROOT / "tools" / "trader_synth" / "experimental" / "t4" / "test4_opening.log"
ROW_LABELS = {
    "lightgbm": "LightGBM (T3, uncalibrated)",
    "random_forest": "random forest (T3)",
    "logistic": "logistic regression (T3)",
    "mlp": "MLP (uncalibrated)",
    "mlp_calibrated": "MLP + isotonic + floor",
    "lightgbm_served": "LightGBM as served (isotonic + floor)",
}
UNCALIBRATED = ("lightgbm", "random_forest", "logistic", "mlp")
CALIBRATED = ("mlp_calibrated", "lightgbm_served")
ROWS = UNCALIBRATED + CALIBRATED


# --- small helpers -------------------------------------------------------------------------------


def matrix_sha256(a) -> str:
    """The registered matrix hash: SHA-256 of str(shape) then the float64 C-order bytes."""
    a = np.ascontiguousarray(np.asarray(a, dtype=np.float64))
    h = hashlib.sha256()
    h.update(str(a.shape).encode())
    h.update(a.tobytes())
    return h.hexdigest()


def labels_matrix(lab) -> np.ndarray:
    return np.column_stack([lab.a, lab.b, lab.w])


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jsonable(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, tuple):
        return list(o)
    raise TypeError(type(o))


class Proofs(list):
    """Checks against saved originals: each recorded, a failure raises."""

    def check(self, what: str, computed, saved, tol: float) -> None:
        a, b = np.asarray(computed, dtype=float), np.asarray(saved, dtype=float)
        if a.shape != b.shape:
            raise AssertionError(f"{what}: shapes differ")
        diff = float(np.nanmax(np.abs(a - b))) if a.size else 0.0
        ok = diff <= tol and bool((np.isnan(a) == np.isnan(b)).all())
        self.append({"what": what, "largest_difference": diff, "tolerance": tol, "ok": ok})
        if not ok:
            raise AssertionError(f"{what}: {diff} > {tol}")

    def equal(self, what: str, computed, saved) -> None:
        ok = computed == saved
        self.append(
            {
                "what": what,
                "largest_difference": 0.0 if ok else None,
                "tolerance": 0,
                "ok": bool(ok),
            }
        )
        if not ok:
            raise AssertionError(what)


def time_inference(fn, x: np.ndarray, repeats: int = 5) -> float:
    """Median seconds per 1,000 traders over ``repeats`` predictions of ``x``."""
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn(x)
        times.append(time.perf_counter() - t0)
    return float(np.median(times) / len(x) * 1000)


# --- the shared data (exactly T3's) --------------------------------------------------------------


def shared_data(private: Path, t4: dict) -> dict:
    """T3's training data: the classifiable training traders split into the fitting part and the
    calibration hold-out, and the classifiable validation traders, through T3's loaders; every
    hash is checked against the pre-registration (else stop)."""
    from tools.trader_synth import classifier as C

    reg = t4["shared_data"]
    prereg = C.load_prereg()
    folder = C.dataset_dir(private)
    tables = {s: C.table_sha256(C.read_table(folder, s, "e4a/v3")) for s in ("train", "validation")}
    tr, va = C.load_split(private, "train"), C.load_split(private, "validation")
    lab, x = C.Labels.from_meta(tr["meta"]), tr["X"].to_numpy()
    fit_idx, hold_idx = C.holdout_split(lab, prereg["holdout"]["share"], prereg["holdout"]["seed"])
    lv, xv = C.Labels.from_meta(va["meta"]), va["X"].to_numpy()
    sha = {
        "rebuilt_table_train": tables["train"],
        "rebuilt_table_validation": tables["validation"],
        "fitting_part_X": matrix_sha256(x[fit_idx]),
        "fitting_part_labels": matrix_sha256(labels_matrix(lab.subset(fit_idx))),
        "calibration_holdout_X": matrix_sha256(x[hold_idx]),
        "calibration_holdout_labels": matrix_sha256(labels_matrix(lab.subset(hold_idx))),
        "validation_X": matrix_sha256(xv),
        "validation_labels": matrix_sha256(labels_matrix(lv)),
    }
    expected = {
        "rebuilt_table_train": reg["rebuilt_table_sha256_train"],
        "rebuilt_table_validation": reg["rebuilt_table_sha256_validation"],
        **{k: reg[f"{k}_sha256"] for k in sha if not k.startswith("rebuilt")},
    }
    bad = [k for k in sha if sha[k] != expected[k]]
    if bad:
        raise SystemExit(f"the shared data differ from the pre-registered hashes: {bad}")
    return {
        "prereg_e4a": prereg,
        "folder": folder,
        "lab": lab,
        "x": x,
        "fit_idx": fit_idx,
        "hold_idx": hold_idx,
        "lv": lv,
        "xv": xv,
        "sha256": sha,
        "counts": {
            "fitting_part": int(len(fit_idx)),
            "calibration_holdout": int(len(hold_idx)),
            "validation": int(len(lv)),
            "inputs": int(x.shape[1]),
        },
    }


# --- the MLP --------------------------------------------------------------------------------------


class MLPPrep:
    """Median imputation of the numeric inputs, then StandardScaler on them; the missing-value
    flags and the one-hot columns pass through unscaled. Fitted on the traders given to fit only."""

    def __init__(self, medians, scaler):
        self.medians, self.scaler = np.asarray(medians, dtype=float), scaler

    @classmethod
    def fit(cls, x: np.ndarray) -> MLPPrep:
        from sklearn.preprocessing import StandardScaler

        from app.trader.classifier import NUMERIC, impute
        from tools.trader_synth import classifier as C

        medians = C.Prep.fit(x).medians
        z = impute(x, medians)
        return cls(medians, StandardScaler().fit(z[:, : len(NUMERIC)]))

    def transform(self, x: np.ndarray) -> np.ndarray:
        from app.trader.classifier import NUMERIC, impute

        z = impute(x, self.medians)
        k = len(NUMERIC)
        z[:, :k] = self.scaler.transform(z[:, :k])
        return z


class MLPModel:
    def __init__(self, prep: MLPPrep, model, audit: dict | None = None):
        self.prep, self.model, self.audit = prep, model, audit or {}

    def predict(self, x: np.ndarray) -> np.ndarray:
        return np.asarray(self.model.predict_proba(self.prep.transform(np.atleast_2d(x))))


def mlp_settings(t4: dict) -> dict:
    a = t4["experiment_a"]
    return {
        "solver": "adam",
        "early_stopping": True,
        "validation_fraction": 0.1,
        "n_iter_no_change": 20,
        "max_iter": 500,
        "learning_rate_init": a["learning_rate_init"],
    }


def mlp_grid(t4: dict) -> list[dict]:
    a = t4["experiment_a"]
    return [
        {"hidden_layer_sizes": tuple(h), "alpha": float(al)}
        for h in a["grid_hidden_layer_sizes"]
        for al in a["grid_alpha"]
    ]


def fit_mlp(cfg: dict, x: np.ndarray, lab, idx, seed: int, t4: dict) -> MLPModel:
    """One MLP on the traders ``idx`` only: preprocessing fitted on them, their rows (a blend as two
    weighted rows, classifier.expand) with sample_weight."""
    import warnings

    from sklearn.exceptions import ConvergenceWarning
    from sklearn.neural_network import MLPClassifier

    from app.trader.classifier import CLASSES
    from tools.trader_synth import classifier as C

    idx = np.asarray(idx, dtype=int)
    prep = MLPPrep.fit(x[idx])
    rows, y, w = C.expand(idx, lab)
    model = MLPClassifier(**mlp_settings(t4), **cfg, random_state=seed)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model.fit(prep.transform(x[rows]), y, sample_weight=w)
    if list(model.classes_) != list(range(len(CLASSES))):
        raise AssertionError("the MLP's classes are not the eight types in order")
    return MLPModel(prep, model, {"prep_traders": idx, "fit_traders": idx})


def curves(m: MLPModel) -> dict:
    return {
        "loss_curve": [float(v) for v in m.model.loss_curve_],
        "validation_scores": [float(v) for v in m.model.validation_scores_],
        "n_iter": int(m.model.n_iter_),
        "best_validation_score": float(m.model.best_validation_score_),
    }


def calibrated(probs: np.ndarray, calibrators: list) -> np.ndarray:
    """The engine's calibration (renormalised) and 0.005 floor."""
    from app.trader.classifier import calibrate, floor_probabilities

    return floor_probabilities(calibrate(probs, calibrators))


def run_grid(data: dict, t4: dict, log=print) -> list[dict]:
    """The nine registered configurations, each fitted on the fitting part (random_state 20261227)
    and scored on validation (uncalibrated)."""
    from tools.trader_synth import classifier as C

    x, lab, fit_idx = data["x"], data["lab"], data["fit_idx"]
    x_fit, lab_fit = x[fit_idx], lab.subset(fit_idx)
    seed = int(t4["experiment_a"]["random_state"])
    rows = []
    for cfg in mlp_grid(t4):
        t0 = time.perf_counter()
        m = fit_mlp(cfg, x_fit, lab_fit, np.arange(len(fit_idx)), seed, t4)
        secs = time.perf_counter() - t0
        p = m.predict(data["xv"])
        rows.append(
            {
                "config": cfg,
                "validation_log_loss": C.log_loss_soft(p, data["lv"]),
                "validation_macro_f1": C.macro_f1(p, data["lv"]),
                "fit_seconds": secs,
                "model": m,
                **{k: v for k, v in curves(m).items() if k in ("n_iter", "best_validation_score")},
            }
        )
        log(
            f"MLP {cfg}: validation log loss {rows[-1]['validation_log_loss']:.4f}, macro F1 "
            f"{rows[-1]['validation_macro_f1']:.4f}, {m.model.n_iter_} epochs, {secs:.0f} s"
        )
    return rows


def select(rows: list[dict]) -> int:
    """Lowest validation log loss; a tie (within 1e-12) goes to the higher validation macro F1."""
    best = min(r["validation_log_loss"] for r in rows)
    tied = [k for k, r in enumerate(rows) if r["validation_log_loss"] - best <= 1e-12]
    return max(tied, key=lambda k: rows[k]["validation_macro_f1"])


# --- training before the opening ------------------------------------------------------------------


def predict_rows(models: dict, x: np.ndarray) -> dict[str, np.ndarray]:
    """Every row of experiment A on inputs ``x``."""
    served = models["served"]
    mlp = models["mlp"].predict(x)
    return {
        "lightgbm": np.asarray(models["lightgbm"].predict(x, num_iteration=models["rounds"])),
        "random_forest": models["random_forest"].predict(x),
        "logistic": models["logistic"].predict(x),
        "mlp": mlp,
        "mlp_calibrated": calibrated(mlp, models["mlp_calibrators"]),
        "lightgbm_served": calibrated(served.raw_probabilities(x), served.calibrators),
    }


def predictors(models: dict) -> dict:
    """Row -> function of x (preprocessing and calibration included) for the timings."""
    served = models["served"]
    return {
        "lightgbm": lambda x: models["lightgbm"].predict(x, num_iteration=models["rounds"]),
        "random_forest": models["random_forest"].predict,
        "logistic": models["logistic"].predict,
        "mlp": models["mlp"].predict,
        "mlp_calibrated": lambda x: calibrated(models["mlp"].predict(x), models["mlp_calibrators"]),
        "lightgbm_served": lambda x: calibrated(served.raw_probabilities(x), served.calibrators),
    }


def blocks(probs: dict, lab, ood) -> dict:
    """T3's classifier_block for every row (with the served OOD rule for the calibrated rows)."""
    from tools.trader_synth import t3_support as U

    return {
        k: U.classifier_block(p, lab, ood if k in CALIBRATED else None) for k, p in probs.items()
    }


def train_all(data: dict, t4: dict, models_dir: Path, log=print) -> dict:
    """The grid, the seed stability, the calibration, the comparators (each proved against its
    saved original and against T3's saved validation numbers), validation metrics, timings; the
    fitted models saved with their SHA-256."""
    import joblib
    import lightgbm as lgb

    from app.trader.classifier import MODELS_DIR
    from tools.trader_synth import classifier as C
    from tools.trader_synth import t3_support as U

    proofs = Proofs()
    prereg = data["prereg_e4a"]
    x, lab, fit_idx, hold_idx = data["x"], data["lab"], data["fit_idx"], data["hold_idx"]
    xv, lv = data["xv"], data["lv"]
    x_fit, lab_fit = x[fit_idx], lab.subset(fit_idx)
    seed = int(t4["experiment_a"]["random_state"])

    t0 = time.perf_counter()
    grid_rows = run_grid(data, t4, log)
    grid_seconds = time.perf_counter() - t0
    k = select(grid_rows)
    chosen = grid_rows[k]["config"]
    mlp = grid_rows[k]["model"]
    proofs.equal(
        "MLP preprocessing fitted on the fitting part only",
        mlp.audit["prep_traders"].tolist(),
        list(range(len(fit_idx))),
    )
    seeds = []
    for s in t4["experiment_a"]["seed_stability_seeds"]:
        m = fit_mlp(chosen, x_fit, lab_fit, np.arange(len(fit_idx)), int(s), t4)
        p = m.predict(xv)
        seeds.append(
            {
                "random_state": int(s),
                "validation_macro_f1": C.macro_f1(p, lv),
                "validation_log_loss": C.log_loss_soft(p, lv),
                "n_iter": int(m.model.n_iter_),
            }
        )
        log(
            f"seed {s}: macro F1 {seeds[-1]['validation_macro_f1']:.4f}, log loss "
            f"{seeds[-1]['validation_log_loss']:.4f}"
        )
    f1s = np.array([r["validation_macro_f1"] for r in seeds])
    lls = np.array([r["validation_log_loss"] for r in seeds])
    t0 = time.perf_counter()
    mlp_cal = C.fit_calibrators(mlp.predict(x[hold_idx]), lab.subset(hold_idx))
    cal_seconds = time.perf_counter() - t0

    saved_e4a = json.loads((data["folder"] / "e4a" / "results.json").read_text(encoding="utf-8"))
    fam = saved_e4a["chosen"]
    manifest = json.loads((MODELS_DIR / "manifest.json").read_text(encoding="utf-8"))
    proofs.equal(
        "LightGBM configuration and rounds: the served model's",
        (fam["lightgbm"], LGBM),
        (manifest["config"], manifest["rounds"]),
    )
    train_seconds, refits = {}, {}
    for family in ("lightgbm", "random_forest", "logistic"):
        t0 = time.perf_counter()
        refits[family] = C.fit_model(
            family,
            fam[family],
            x_fit,
            lab_fit,
            np.arange(len(fit_idx)),
            prereg,
            rounds=LGBM if family == "lightgbm" else None,
        )
        train_seconds[family] = time.perf_counter() - t0
    t0 = time.perf_counter()
    fit_mlp(chosen, x_fit, lab_fit, np.arange(len(fit_idx)), seed, t4)
    train_seconds["mlp"] = time.perf_counter() - t0
    train_seconds["mlp_calibration"] = cal_seconds
    train_seconds["mlp_grid_total"] = grid_seconds

    served_file = lgb.Booster(model_file=str(MODELS_DIR / manifest["roles"]["model"]))
    proofs.check(
        "LightGBM: validation probabilities against the served model file",
        refits["lightgbm"].predict(xv),
        served_file.predict(xv),
        1e-9,
    )
    for family in ("random_forest", "logistic"):
        saved_model = joblib.load(data["folder"] / "e4a" / "models" / f"{family}.joblib")
        proofs.check(
            f"{family}: validation probabilities against the saved E4a model",
            refits[family].predict(xv),
            saved_model.predict_proba(refits[family].prep.transform(xv)),
            1e-9,
        )

    models_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "mlp": "mlp.joblib",
        "mlp_calibrators": "mlp_calibrators.joblib",
        "lightgbm": "lightgbm.txt",
        "random_forest": "random_forest.joblib",
        "logistic": "logistic.joblib",
    }
    joblib.dump(mlp, models_dir / files["mlp"])
    joblib.dump(mlp_cal, models_dir / files["mlp_calibrators"])
    refits["lightgbm"].model.save_model(str(models_dir / files["lightgbm"]))
    joblib.dump(refits["random_forest"], models_dir / files["random_forest"])
    joblib.dump(refits["logistic"], models_dir / files["logistic"])
    models_sha = {name: file_sha256(models_dir / f) for name, f in files.items()}
    models = load_models(
        models_dir, {"models_sha256": models_sha, "model_files": files, "lightgbm_rounds": LGBM}
    )
    probs = predict_rows(models, xv)
    proofs.check("saved MLP reloaded: validation probabilities", probs["mlp"], mlp.predict(xv), 0)
    served = models["served"]
    ood = served.out_of_distribution(xv)
    val = blocks(probs, lv, ood)
    t3 = U.results()["classifiers"]["validation"]
    for row in ("lightgbm", "random_forest", "logistic", "lightgbm_served"):
        keys = ["macro_f1_pure", "log_loss", "ece_top"]
        proofs.check(
            f"{row}: validation metrics against those saved with T3",
            [val[row][m] for m in keys],
            [t3[row][m] for m in keys],
            1e-6,
        )
    inference = {r: time_inference(fn, xv) for r, fn in predictors(models).items()}
    grid_table = [{k2: v for k2, v in r.items() if k2 != "model"} for r in grid_rows]
    return {
        "statement": t4["preregistration"]["statement"],
        "shared_data": {
            "dataset_id": t4["shared_data"]["dataset_id"],
            "sha256": data["sha256"],
            "counts": data["counts"],
            "matches_preregistration": True,
        },
        "mlp": {
            "settings": mlp_settings(t4),
            "random_state": seed,
            "grid": grid_table,
            "selected_index": k,
            "selected": chosen,
            "curves": curves(mlp),
            "seed_stability": {
                "rows": seeds,
                "macro_f1_mean": float(f1s.mean()),
                "macro_f1_sd": float(f1s.std(ddof=1)),
                "log_loss_mean": float(lls.mean()),
                "log_loss_sd": float(lls.std(ddof=1)),
            },
            "preprocessing": {
                "fitted_on": "fitting part",
                "traders": int(len(fit_idx)),
                "medians": int(len(mlp.prep.medians)),
                "scaled_columns": int(mlp.prep.scaler.n_features_in_),
                "unscaled_columns": int(x.shape[1] - mlp.prep.scaler.n_features_in_),
            },
        },
        "comparators": {"chosen": fam, "lightgbm_rounds": LGBM},
        "validation": {
            "classifiable": int(len(lv)),
            "pure": int(lv.pure.sum()),
            "blends": int((~lv.pure).sum()),
            "out_of_distribution": int(ood.sum()),
            "rows": val,
        },
        "timing": {
            "training_seconds": train_seconds,
            "inference_seconds_per_1000_validation": inference,
            "machine": "one machine, 12 logical CPUs; random forest n_jobs 4",
        },
        "model_files": files,
        "models_sha256": models_sha,
        "lightgbm_rounds": LGBM,
        "proofs": list(proofs),
    }


LGBM = 111  # the served LightGBM's rounds (mean of the folds' best iterations, as T3)


def load_models(folder: Path, saved: dict) -> dict:
    """The saved models of experiment A, each checked against its recorded SHA-256, and the served
    classifier (hash-checked by its loader)."""
    import joblib
    import lightgbm as lgb

    from app.trader.classifier import TraderClassifier

    files = saved.get("model_files") or {
        "mlp": "mlp.joblib",
        "mlp_calibrators": "mlp_calibrators.joblib",
        "lightgbm": "lightgbm.txt",
        "random_forest": "random_forest.joblib",
        "logistic": "logistic.joblib",
    }
    for name, f in files.items():
        if file_sha256(folder / f) != saved["models_sha256"][name]:
            raise SystemExit(f"the saved model {name} differs from its recorded SHA-256")
    return {
        "mlp": joblib.load(folder / files["mlp"]),
        "mlp_calibrators": joblib.load(folder / files["mlp_calibrators"]),
        "lightgbm": lgb.Booster(model_file=str(folder / files["lightgbm"])),
        "rounds": int(saved.get("lightgbm_rounds", LGBM)),
        "random_forest": joblib.load(folder / files["random_forest"]),
        "logistic": joblib.load(folder / files["logistic"]),
        "served": TraderClassifier.load(),
    }


# --- weighted metrics (bootstrap resample weights; weight 1 gives the T3 definitions) ------------


def per_class_f1(y: np.ndarray, pred: np.ndarray, w: np.ndarray, k: int = 8) -> np.ndarray:
    cm = np.zeros((k, k))
    np.add.at(cm, (y, pred), w)
    tp, col, row = np.diag(cm), cm.sum(axis=0), cm.sum(axis=1)
    prec = np.divide(tp, col, out=np.zeros(k), where=col > 0)
    rec = np.divide(tp, row, out=np.zeros(k), where=row > 0)
    return np.divide(2 * prec * rec, prec + rec, out=np.zeros(k), where=(prec + rec) > 0)


def macro_f1_w(y, pred, w) -> float:
    """Macro F1 over the eight types (a type with no weight in truth or prediction scores 0, as
    sklearn's f1_score(labels=range(8), zero_division=0))."""
    return float(per_class_f1(np.asarray(y), np.asarray(pred), np.asarray(w, dtype=float)).mean())


def trader_losses(probs: np.ndarray, lab) -> np.ndarray:
    """Per trader: -sum(w log p) over its rows (its weights sum to 1), so the mean is
    classifier.log_loss_soft."""
    from tools.trader_synth import classifier as C

    rows, y, w = C.expand(np.arange(len(lab)), lab)
    p = np.clip(probs[rows, y], 1e-15, 1.0)
    return np.bincount(rows, weights=-w * np.log(p), minlength=len(lab))


def percentile_ci(values) -> list[float]:
    v = np.asarray(values, dtype=float)
    v = v[~np.isnan(v)]
    return [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] if len(v) else [None, None]


def paired_bootstrap(p1: np.ndarray, p2: np.ndarray, lab, resamples: int, seed: int) -> dict:
    """Experiment A: delta = model 1 minus model 2 on the same resampled traders."""
    from tools.trader_synth import classifier as C

    n, pure, y = len(lab), lab.pure, lab.a
    pred1, pred2 = p1.argmax(axis=1), p2.argmax(axis=1)
    l1, l2 = trader_losses(p1, lab), trader_losses(p2, lab)
    point_f1 = macro_f1_w(y[pure], pred1[pure], np.ones(pure.sum())) - macro_f1_w(
        y[pure], pred2[pure], np.ones(pure.sum())
    )
    if abs(macro_f1_w(y[pure], pred1[pure], np.ones(pure.sum())) - C.macro_f1(p1, lab)) > 1e-12:
        raise AssertionError("the weighted macro F1 differs from classifier.macro_f1")
    if abs(l1.mean() - C.log_loss_soft(p1, lab)) > 1e-12:
        raise AssertionError("the per-trader losses differ from classifier.log_loss_soft")
    rng = np.random.default_rng(seed)
    d_f1, d_ll = np.empty(resamples), np.empty(resamples)
    for r in range(resamples):
        w = np.bincount(rng.integers(0, n, n), minlength=n).astype(float)
        wp = w[pure]
        d_f1[r] = macro_f1_w(y[pure], pred1[pure], wp) - macro_f1_w(y[pure], pred2[pure], wp)
        d_ll[r] = (w @ l1 - w @ l2) / w.sum()
    return {
        "traders": int(n),
        "pure": int(pure.sum()),
        "resamples": resamples,
        "seed": seed,
        "delta_macro_f1": float(point_f1),
        "delta_macro_f1_ci95": percentile_ci(d_f1),
        "delta_log_loss": float(l1.mean() - l2.mean()),
        "delta_log_loss_ci95": percentile_ci(d_ll),
        "share_resamples_delta_f1_above_0": float((d_f1 > 0).mean()),
        "share_resamples_delta_log_loss_below_0": float((d_ll < 0).mean()),
    }


# --- experiment B ---------------------------------------------------------------------------------


def level_arrays(records: list[dict], meta: pd.DataFrame, key: str, keep=None) -> dict:
    """Arrays of the eligible traders at one level (``keep``: an extra trader filter)."""
    from tools.trader_synth.classifier import CLASS_INDEX

    idx = [
        i
        for i, r in enumerate(records)
        if key in r["levels"]
        and r["levels"][key]["status"] == "classified"
        and (keep is None or keep[i])
    ]
    lv = [records[i]["levels"][key] for i in idx]
    full = [records[i]["levels"]["full"] for i in idx]
    m = meta.iloc[idx]
    top = np.array([CLASS_INDEX[r["top_class"]] for r in lv], dtype=int)
    return {
        "idx": np.array(idx, dtype=int),
        "pure": (m["kind"] == "pure").to_numpy(),
        "a": m["first"].map(CLASS_INDEX).to_numpy().astype(int),
        "top": top,
        "unclear": np.array([bool(r["unclear"]) for r in lv]),
        "withheld": np.array([r["withheld"] for r in lv]),
        "p_good": np.array([np.nan if r["p_good"] is None else r["p_good"] for r in lv]),
        "good": m["good"].astype(int).to_numpy(),
        "final": np.array([np.nan if r["final"] is None else r["final"] for r in lv]),
        "final_full": np.array([np.nan if r["final"] is None else r["final"] for r in full]),
    }


def level_metrics(a: dict, w: np.ndarray) -> dict:
    from sklearn.metrics import roc_auc_score

    pure = a["pure"]
    conf_pure = pure & ~a["unclear"]
    correct = a["top"] == a["a"]
    out = {
        "macro_f1": macro_f1_w(a["a"][pure], a["top"][pure], w[pure]),
        "accuracy_not_unclear": float((w * conf_pure * correct).sum() / (w * conf_pure).sum())
        if (w * conf_pure).sum() > 0
        else float("nan"),
        "unclear_rate": float((w * a["unclear"]).sum() / w.sum()),
    }
    ok = ~a["withheld"] & ~np.isnan(a["p_good"]) & (w > 0)
    y = a["good"][ok]
    out["layer_b_auc"] = (
        float(roc_auc_score(y, a["p_good"][ok], sample_weight=w[ok]))
        if len(set(y.tolist())) == 2
        else float("nan")
    )
    both = ~np.isnan(a["final"]) & ~np.isnan(a["final_full"]) & (w > 0)
    out["mean_abs_final_shift"] = (
        float((w[both] * np.abs(a["final"][both] - a["final_full"][both])).sum() / w[both].sum())
        if both.any()
        else float("nan")
    )
    return out


def level_block(a: dict, resamples: int, seed: int) -> dict:
    n = len(a["idx"])
    point = level_metrics(a, np.ones(n))
    rng = np.random.default_rng(seed)
    boot = {k: np.empty(resamples) for k in point}
    for r in range(resamples):
        w = np.bincount(rng.integers(0, n, n), minlength=n).astype(float)
        for k, v in level_metrics(a, w).items():
            boot[k][r] = v
    both = ~np.isnan(a["final"]) & ~np.isnan(a["final_full"])
    return {
        "counts": {
            "traders": int(n),
            "pure": int(a["pure"].sum()),
            "blends": int((~a["pure"]).sum()),
            "withheld": int(a["withheld"].sum()),
            "with_final_score_at_n_and_full": int(both.sum()),
        },
        **{k: {"value": v, "ci95": percentile_ci(boot[k])} for k, v in point.items()},
    }


def reliability_n(levels: dict, n_values, f1_min: float, lower_min: float) -> dict:
    meets = {
        str(n): bool(
            levels[str(n)]["macro_f1"]["value"] >= f1_min
            and levels[str(n)]["macro_f1"]["ci95"][0] >= lower_min
        )
        for n in n_values
        if str(n) in levels
    }
    first = next((int(n) for n in n_values if meets.get(str(n))), None)
    full = levels["full"]
    return {
        "rule": f"smallest N with macro F1 >= {f1_min} and 95% lower bound >= {lower_min}",
        "meets": meets,
        "smallest_n": first if first is not None else "none",
        "full_meets": bool(
            full["macro_f1"]["value"] >= f1_min and full["macro_f1"]["ci95"][0] >= lower_min
        ),
    }


def experiment_b(records: list[dict], meta: pd.DataFrame, t4: dict) -> dict:
    b = t4["experiment_b"]
    keys = [str(n) for n in b["n_values"]] + ["full"]
    rs, seed = int(b["bootstrap_resamples"]), int(b["bootstrap_seed"])
    rows_n = np.array([r["rows"] for r in records])
    levels = {k: level_block(level_arrays(records, meta, k), rs, seed) for k in keys}
    cohort_min = int(b["fixed_cohort_min_trades"])
    keep = rows_n >= cohort_min
    ckeys = [str(n) for n in b["n_values"] if n <= cohort_min] + ["full"]
    cohort = {k: level_block(level_arrays(records, meta, k, keep), rs, seed) for k in ckeys}
    return {
        "n_values": b["n_values"],
        "levels": levels,
        "fixed_cohort": {"min_trades": cohort_min, "levels": cohort},
        "reliability_threshold": reliability_n(
            levels, b["n_values"], b["threshold_macro_f1"], b["threshold_lower_bound"]
        ),
        "history_trades": {
            "median": float(np.median(rows_n)),
            "max": int(rows_n.max()),
            "at_least": {str(n): int((rows_n >= n).sum()) for n in [10, *b["n_values"]]},
        },
    }


# --- one split, both experiments -----------------------------------------------------------------


def evaluate_records(
    records: list[dict], traders: pd.DataFrame, models: dict, t4: dict
) -> tuple[dict, pd.DataFrame]:
    """Experiments A and B from the engine records of one split (aligned with ``traders``)."""
    from app.trader.classifier import CLASSES
    from tools.trader_synth import classifier as C

    meta = traders.reset_index(drop=True)
    proofs = Proofs()
    keep = np.array([r["levels"]["full"]["status"] == "classified" for r in records])
    m = meta[keep].reset_index(drop=True)
    lab = C.Labels.from_meta(m)
    x = np.array([r["levels"]["full"]["x"] for r, k in zip(records, keep, strict=True) if k])
    probs = predict_rows(models, x)
    served = models["served"]
    ood = served.out_of_distribution(x)
    per_trader = np.array(
        [r["levels"]["full"]["probs"] for r, k in zip(records, keep, strict=True) if k]
    )
    proofs.check(
        "served pipeline per trader (classify) against the batch served probabilities",
        per_trader,
        probs["lightgbm_served"],
        1e-12,
    )
    proofs.check(
        "LightGBM (T3 refit) against the served run time's raw probabilities",
        probs["lightgbm"],
        served.raw_probabilities(x),
        1e-9,
    )
    a = t4["experiment_a"]
    rs, seed = int(a["bootstrap_resamples"]), int(a["bootstrap_seed"])
    res_a = {
        "rows": blocks(probs, lab, ood),
        "bootstrap": {
            "primary_mlp_calibrated_minus_lightgbm_served": paired_bootstrap(
                probs["mlp_calibrated"], probs["lightgbm_served"], lab, rs, seed
            ),
            "secondary_mlp_minus_lightgbm": paired_bootstrap(
                probs["mlp"], probs["lightgbm"], lab, rs, seed
            ),
        },
        "inference_seconds_per_1000": {
            r: time_inference(fn, x) for r, fn in predictors(models).items()
        },
    }
    res_b = experiment_b(records, meta, t4)
    if (
        abs(
            res_b["levels"]["full"]["macro_f1"]["value"]
            - res_a["rows"]["lightgbm_served"]["macro_f1_pure"]
        )
        > 1e-12
    ):
        raise AssertionError(
            "experiment B at full history differs from the served row of experiment A"
        )
    proofs.append(
        {
            "what": "experiment B at full history equals experiment A's served row (macro F1)",
            "largest_difference": 0.0,
            "tolerance": 1e-12,
            "ok": True,
        }
    )
    pred = m[["trader_id", "kind", "first", "second", "weight", "good"]].assign(ood=ood)
    for name, p in probs.items():
        for k, c in enumerate(CLASSES):
            pred[f"p_{name}_{c}"] = p[:, k]
    kept_records = [r for r, k in zip(records, keep, strict=True) if k]
    for key in [str(n) for n in t4["experiment_b"]["n_values"]] + ["full"]:
        for f in ("label", "unclear", "p_good", "final"):
            pred[f"{f}_{key}"] = [r["levels"].get(key, {}).get(f) for r in kept_records]
    res = {
        "traders": {
            "total": int(len(meta)),
            "classifiable": int(keep.sum()),
            "insufficient": int((~keep).sum()),
            "pure": int(lab.pure.sum()),
            "blends": int((~lab.pure).sum()),
            "out_of_distribution": int(ood.sum()),
            "price_guard_withheld": int(sum(r["levels"]["full"]["withheld"] for r in kept_records)),
        },
        "inputs_sha256": matrix_sha256(x),
        "experiment_a": res_a,
        "experiment_b": res_b,
        "proofs": list(proofs),
    }
    return res, pred


# --- reading saved results (notebooks) ------------------------------------------------------------


def validation_results() -> dict:
    return json.loads(VALIDATION_PATH.read_text(encoding="utf-8"))


def results() -> dict:
    """The saved test4 results (aggregates only)."""
    return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))


def opening_lines() -> list[dict]:
    if not OPENING_LOG.exists():
        return []
    return [
        json.loads(x) for x in OPENING_LOG.read_text(encoding="utf-8").splitlines() if x.strip()
    ]


# --- figures --------------------------------------------------------------------------------------


def training_curves(c: dict, title: str):
    import matplotlib.pyplot as plt

    fig, (ax1, ax2) = S.figure("pair", ncols=2)
    ep = np.arange(1, len(c["loss_curve"]) + 1)
    ax1.plot(
        ep, c["loss_curve"], color=S.BLUE, lw=1.4, label="training loss (weighted, with L2 penalty)"
    )
    ax1.set_xlabel("epoch")
    ax1.set_ylabel("loss")
    ax1.set_title("Training loss per epoch")
    ax1.legend(loc="upper right")
    ax2.plot(
        ep,
        c["validation_scores"],
        color=S.ORANGE,
        lw=1.4,
        label="accuracy on the internal 10% early-stopping rows",
    )
    best = int(np.argmax(c["validation_scores"]))
    ax2.axvline(best + 1, color=S.GREY, ls=":", lw=1, label=f"best epoch {best + 1}")
    ax2.set_xlabel("epoch")
    ax2.set_ylabel("accuracy")
    ax2.set_title("Early-stopping score per epoch")
    ax2.legend(loc="lower right")
    fig.suptitle(title, fontsize=10, fontweight="bold")
    plt.show()


def ci_lines(
    levels: dict,
    keys: list[str],
    metric: str,
    ylabel: str,
    title: str,
    ax=None,
    label: str | None = None,
    colour=None,
    show: bool = True,
):
    """A metric against the number of trades with its bootstrap 95% band ('full' at the right)."""
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = S.figure("wide")
    xs = np.arange(len(keys))
    v = np.array([levels[k][metric]["value"] for k in keys], dtype=float)
    lo = np.array([levels[k][metric]["ci95"][0] for k in keys], dtype=float)
    hi = np.array([levels[k][metric]["ci95"][1] for k in keys], dtype=float)
    colour = colour or S.BLUE
    ax.fill_between(
        xs,
        lo,
        hi,
        color=colour,
        alpha=0.18,
        lw=0,
        label=None if label else "95% bootstrap interval",
    )
    ax.plot(xs, v, marker="o", ms=4, lw=1.6, color=colour, label=label or "point estimate")
    ax.set_xticks(xs, [k if k == "full" else f"first {k}" for k in keys])
    ax.set_xlabel("closed trades per trader used")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    if show:
        ax.legend(loc="best")
        plt.show()
    return ax


def per_class_f1_bars(rows: dict[str, dict], title: str):
    import matplotlib.pyplot as plt

    from app.trader.classifier import CLASSES

    fig, ax = S.figure("wide")
    w = 0.8 / len(rows)
    for k, (label, b) in enumerate(rows.items()):
        vals = [b["per_class"][c]["f1"] for c in CLASSES]
        ax.bar(
            np.arange(8) + (k - (len(rows) - 1) / 2) * w, vals, w, label=label, color=S.PALETTE[k]
        )
    ax.set_xticks(range(8), CLASSES, rotation=20)
    ax.set_ylim(0.6, 1.0)
    ax.set_xlabel("trader type (pure traders)")
    ax.set_ylabel("F1")
    ax.set_title(title)
    ax.legend(ncols=3, loc="upper center", bbox_to_anchor=(0.5, -0.32), fontsize=7)
    plt.show()
