"""Step E4b: the Layer B outcome model, the classifier's probability floor and the final score,
under preregistration E4b-final-v1 (tools/trader_synth/config/preregistration_E4b.toml).

    python -m tools.trader_synth.layer_b fit     # CV, refit, JSON export, every validation metric
    python -m tools.trader_synth.layer_b bands   # the bootstrap band of validation traders

Needs TRADER_ANALYSIS_PRIVATE_DIR and the trader-train extra (scikit-learn, lightgbm). Results go
to <private>/synthetic/e3a3-b39bbd64962b/e4b/ (never committed); only the Layer B JSON files go to
app/trader/models/. THE TEST SPLIT IS NOT READ: every table is read through
tools.trader_synth.classifier.read_table, which refuses it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
import tomllib
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from app.trader.classifier import (
    CLASSES,
    MODELS_DIR,
    NUMERIC,
    TraderClassifier,
    calibrate,
    decide,
    input_columns,
    inputs_sha256,
)
from app.trader.final_score import (
    GRADES,
    combine,
    floor_probabilities,
    grade,
)
from app.trader.inference import Logistic
from tools.trader_synth import classifier as C

SYNTH_CONFIG_DIR = Path(__file__).resolve().parent / "config"
PREREG_E4B_PATH = SYNTH_CONFIG_DIR / "preregistration_E4b.toml"
PREREG_E4B_SHA256 = "45cebe46df6842c740f4de25ee40c20fb159682e10128fa1359384ff0302876c"
SPREAD_BREAK = pd.Timestamp("2023-10-01")
MODEL_FILE = "layer_b_logistic.json"
RUNTIME_FILE = "layer_b_runtime.json"


def load_prereg(path: Path = PREREG_E4B_PATH) -> dict:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != PREREG_E4B_SHA256:
        raise ValueError("preregistration_E4b.toml differs from the registered file")
    return tomllib.loads(raw.decode("utf-8"))


def out_dir(private: Path) -> Path:
    path = C.dataset_dir(private) / "e4b"
    path.mkdir(parents=True, exist_ok=True)
    return path


# --- data ----------------------------------------------------------------------------------------


def load(private: Path, split: str) -> dict:
    """Classifiable traders of a split: meta (with good and the Layer A total), inputs X."""
    d = C.load_split(private, split)
    folder = C.dataset_dir(private)
    traders = C.read_table(folder, split, "traders").set_index("trader_id")
    v3 = C.read_table(folder, split, "e4a/v3").set_index("trader_id")
    meta = d["meta"].copy()
    meta["good"] = traders.loc[meta.trader_id, "good"].astype(int).to_numpy()
    meta["score_a"] = v3.loc[meta.trader_id, "rule_total"].astype(float).to_numpy()
    meta["stratum"] = C.Labels.from_meta(meta).strata()
    return {"meta": meta, "X": d["X"].to_numpy()}


def e4a_split(private: Path, meta: pd.DataFrame, prereg_e4a: dict):
    """The E4a fitting part and hold-out, reproduced and checked against the stored split."""
    lab = C.Labels.from_meta(meta)
    fit_idx, hold_idx = C.holdout_split(lab, prereg_e4a["holdout"]["share"],
                                        prereg_e4a["holdout"]["seed"])  # fmt: skip
    stored = C.read_table(C.dataset_dir(private), "train", "e4a/split")
    hold_ids = set(stored.loc[stored.part == "hold_out", "trader_id"])
    if set(meta.trader_id.iloc[hold_idx]) != hold_ids:
        raise ValueError("the reproduced E4a hold-out differs from the stored one")
    return fit_idx, hold_idx


# --- metrics -------------------------------------------------------------------------------------


def log_loss(p: np.ndarray, y: np.ndarray) -> float:
    q = np.clip(p, 1e-15, 1 - 1e-15)
    return float(-np.mean(y * np.log(q) + (1 - y) * np.log(1 - q)))


def brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def auc(p: np.ndarray, y: np.ndarray) -> float | None:
    if y.min() == y.max():
        return None
    from sklearn.metrics import roc_auc_score

    return float(roc_auc_score(y, p))


def calibration_curve(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    """Equal-mass bins of the predicted probability."""
    order = np.argsort(p, kind="stable")
    out = []
    for k, part in enumerate(np.array_split(order, bins)):
        if len(part):
            out.append({"bin": k, "n": int(len(part)), "predicted": float(p[part].mean()),
                        "observed": float(y[part].mean())})  # fmt: skip
    return out


def binary_metrics(p: np.ndarray, y: np.ndarray) -> dict:
    return {"n": int(len(y)), "base_rate": float(y.mean()) if len(y) else None,
            "mean_p": float(p.mean()) if len(y) else None, "auc": auc(p, y),
            "brier": brier(p, y), "log_loss": log_loss(p, y)}  # fmt: skip


def grouped(p: np.ndarray, y: np.ndarray, groups, order) -> list[dict]:
    groups = np.asarray(groups)
    return [{"group": str(g), **binary_metrics(p[groups == g], y[groups == g])}
            for g in order if (groups == g).any()]  # fmt: skip


# --- Layer B models ------------------------------------------------------------------------------


def folds(meta: pd.DataFrame, idx: np.ndarray, prereg: dict) -> list[tuple[np.ndarray, np.ndarray]]:
    """Stratified by label x archetype; one row per trader, so grouping by trader holds."""
    from sklearn.model_selection import StratifiedKFold

    s = prereg["selection"]
    strata = meta.good.to_numpy()[idx] * len(CLASSES) + meta.stratum.to_numpy()[idx]
    kf = StratifiedKFold(n_splits=s["folds"], shuffle=True, random_state=s["fold_seed"])
    return [(idx[a], idx[b]) for a, b in kf.split(idx, strata)]


def fit_logistic(x: np.ndarray, y: np.ndarray, idx: np.ndarray, c: float, prereg: dict) -> dict:
    """Preprocessing and model fitted on the rows ``idx`` only."""
    from sklearn.linear_model import LogisticRegression

    prep = C.Prep.fit(x[idx], scaled=True)
    model = LogisticRegression(alpha=1.0 / c, **prereg["model"]["fixed"])
    model.fit(prep.transform(x[idx]), y[idx])
    return {"prep": prep, "model": model, "c": c, "audit": {"prep_rows": np.sort(idx)}}


def predict_logistic(fitted: dict, x: np.ndarray) -> np.ndarray:
    return fitted["model"].predict_proba(fitted["prep"].transform(x))[:, 1]


def lgbm_fit(x, y, idx, cfg: dict, prereg: dict, rounds: int | None = None) -> dict:
    import lightgbm as lgb
    from sklearn.model_selection import train_test_split

    fixed = dict(prereg["comparison"]["fixed"])
    max_rounds = fixed.pop("max_rounds")
    stop = fixed.pop("early_stopping_rounds")
    params = {**fixed, **cfg}
    if rounds is None:
        tr, va = train_test_split(idx, test_size=0.15, stratify=y[idx],
                                  random_state=fixed["seed"])  # fmt: skip
        dtr = lgb.Dataset(x[tr], y[tr], free_raw_data=False)
        dva = lgb.Dataset(x[va], y[va], reference=dtr, free_raw_data=False)
        booster = lgb.train(params, dtr, num_boost_round=max_rounds, valid_sets=[dva],
                            callbacks=[lgb.early_stopping(stop, verbose=False)])  # fmt: skip
        return {"model": booster, "rounds": booster.best_iteration,
                "audit": {"fit_rows": np.sort(tr), "early_stopping_rows": np.sort(va)}}  # fmt: skip
    booster = lgb.train(params, lgb.Dataset(x[idx], y[idx]), num_boost_round=rounds)
    return {"model": booster, "rounds": rounds, "audit": {"fit_rows": np.sort(idx)}}


def lgbm_grid(prereg: dict) -> list[dict]:
    g = prereg["comparison"]["grid"]
    return [{"num_leaves": a, "min_child_samples": b, "feature_fraction": c}
            for a in g["num_leaves"] for b in g["min_child_samples"]
            for c in g["feature_fraction"]]  # fmt: skip


def cv_logistic(x, y, fold_list, prereg, log=print) -> list[dict]:
    out = []
    for c in prereg["model"]["grid"]["C"]:
        losses = []
        for tr, va in fold_list:
            losses.append(log_loss(predict_logistic(fit_logistic(x, y, tr, c, prereg), x[va]),
                                   y[va]))  # fmt: skip
        out.append({"C": c, "losses": losses, "mean": float(np.mean(losses)),
                    "se": float(np.std(losses, ddof=1) / np.sqrt(len(losses)))})  # fmt: skip
        log(f"logistic C={c}: {out[-1]['mean']:.4f}")
    return out


def choose_c(rows: list[dict]) -> float:
    """Lowest mean CV log loss; a tie goes to the smaller C."""
    best = min(r["mean"] for r in rows)
    return min(r["C"] for r in rows if r["mean"] == best)


def cv_lgbm(x, y, fold_list, prereg, log=print) -> list[dict]:
    out = []
    for cfg in lgbm_grid(prereg):
        losses, rounds = [], []
        for tr, va in fold_list:
            f = lgbm_fit(x, y, tr, cfg, prereg)
            losses.append(log_loss(f["model"].predict(x[va], num_iteration=f["rounds"]), y[va]))
            rounds.append(f["rounds"])
        out.append({"config": cfg, "losses": losses, "mean": float(np.mean(losses)),
                    "se": float(np.std(losses, ddof=1) / np.sqrt(len(losses))),
                    "rounds": rounds})  # fmt: skip
        log(f"lightgbm {cfg}: {out[-1]['mean']:.4f}")
    return out


# --- export --------------------------------------------------------------------------------------


def export_logistic(fitted: dict) -> dict:
    prep, model = fitted["prep"], fitted["model"]
    return {
        "format": "trader-logistic/1",
        "target": "good",
        "numeric": len(NUMERIC),
        "inputs": input_columns(),
        "medians": prep.medians.tolist(),
        "clip_low": np.asarray(prep.clip_low).tolist(),
        "clip_high": np.asarray(prep.clip_high).tolist(),
        "mean": np.asarray(prep.mean).tolist(),
        "scale": np.asarray(prep.scale).tolist(),
        "coef": model.coef_[0].tolist(),
        "intercept": float(model.intercept_[0]),
        "C": fitted["c"],
    }


def save_layer_b(folder: Path, fitted: dict, info: dict) -> dict:
    import sklearn

    from tools.trader_synth.export_runtime import write_json

    digest = write_json(folder / MODEL_FILE, export_logistic(fitted))
    runtime = {
        "format": "trader-layer-b-runtime/1",
        "model_id": "layer-b-v1",
        "preregistration": "E4b-final-v1",
        "preregistration_sha256": PREREG_E4B_SHA256,
        "dataset": C.DATASET,
        "target": "good",
        "family": "logistic",
        "inputs_sha256": inputs_sha256(),
        "files": {MODEL_FILE: digest},
        "roles": {"model": MODEL_FILE},
        "versions": {
            "python": platform.python_version(),
            "scikit-learn": sklearn.__version__,
            "numpy": np.__version__,
        },  # fmt: skip
        **info,
    }
    return {"runtime_sha256": write_json(folder / RUNTIME_FILE, runtime), "model_sha256": digest}


# --- the classifier's floor (A1, post-hoc) -------------------------------------------------------


def floor_check(x_val: np.ndarray, lab_val) -> dict:
    clf = TraderClassifier.load()
    cal = calibrate(clf.raw_probabilities(x_val), clf.calibrators)
    floored = floor_probabilities(cal)
    ood = clf.out_of_distribution(x_val)
    out = {}
    for name, p in (("without_floor", cal), ("with_floor", floored)):
        dec = decide(p, ood)
        out[name] = {**C.summary_metrics(p, lab_val), "ece_top": C.ece_top(p, lab_val),
                     "unclear_share": float(np.mean([d["unclear"] for d in dec])),
                     "zero_probabilities": int((p == 0).sum())}  # fmt: skip
    out["changed_labels"] = int(
        sum(
            a["label"] != b["label"]
            for a, b in zip(decide(cal, ood), decide(floored, ood), strict=True)
        )
    )
    out["label"] = "post-hoc: the floor was chosen after seeing the E4a validation result"
    return out


# --- fit -----------------------------------------------------------------------------------------


def cmd_fit(private: Path, models_dir: Path = MODELS_DIR, log=print) -> dict:
    prereg = load_prereg()
    prereg_e4a = C.load_prereg()
    tr, va = load(private, "train"), load(private, "validation")
    x, y, meta = tr["X"], tr["meta"].good.to_numpy(), tr["meta"]
    xv, yv, mv = va["X"], va["meta"].good.to_numpy(), va["meta"]
    fit_idx, hold_idx = e4a_split(private, meta, prereg_e4a)
    fold_list = folds(meta, fit_idx, prereg)
    log(f"fitting part {len(fit_idx)}, hold-out {len(hold_idx)}, validation {len(yv)}")

    cv_lr = cv_logistic(x, y, fold_list, prereg, log)
    c = choose_c(cv_lr)
    final = fit_logistic(x, y, fit_idx, c, prereg)
    cv_gb = cv_lgbm(x, y, fold_list, prereg, log)
    best = min(cv_gb, key=lambda r: r["mean"])
    gb = lgbm_fit(x, y, fit_idx, best["config"], prereg, rounds=int(round(np.mean(best["rounds"]))))

    p_hold = predict_logistic(final, x[hold_idx])
    p_val = predict_logistic(final, xv)
    g_val = gb["model"].predict(xv)
    saved = save_layer_b(models_dir, final, {
        "C": c, "fitting_part": int(len(fit_idx)),
        "cv_log_loss": next(r["mean"] for r in cv_lr if r["C"] == c)})  # fmt: skip
    rt = Logistic(json.loads((models_dir / MODEL_FILE).read_text(encoding="utf-8")))
    equivalence = {
        "train": float(np.max(np.abs(rt.predict_proba(x) - predict_logistic(final, x)))),
        "validation": float(np.max(np.abs(rt.predict_proba(xv) - p_val))),
    }

    length = C.length_bucket(mv.trades.to_numpy())
    order_len = [b[0] for b in C.LENGTH_BUCKETS]
    period = np.where(pd.to_datetime(mv.history_end) < SPREAD_BREAK, "before 2023-10-01",
                      "on or after 2023-10-01")  # fmt: skip
    archetype = np.asarray(CLASSES)[mv.stratum.to_numpy()]
    score_b = 100.0 * p_val
    final_scores = np.array(
        [
            combine(a, b) if np.isfinite(a) else np.nan
            for a, b in zip(mv.score_a.to_numpy(), score_b, strict=True)
        ]
    )
    grades = [grade(v) if np.isfinite(v) else None for v in final_scores]
    lab_val = C.Labels.from_meta(mv)
    std_coef = dict(zip(input_columns(), final["model"].coef_[0].tolist(), strict=True))

    results = {
        "preregistration_sha256": PREREG_E4B_SHA256,
        "traders": {
            "fitting_part": int(len(fit_idx)),
            "hold_out": int(len(hold_idx)),
            "validation": int(len(yv)),
        },  # fmt: skip
        "base_rate": {
            "train": float(y.mean()),
            "fitting_part": float(y[fit_idx].mean()),
            "hold_out": float(y[hold_idx].mean()),
            "validation": float(yv.mean()),
        },
        "cv_logistic": cv_lr,
        "chosen_C": c,
        "cv_lightgbm": cv_gb,
        "lightgbm_chosen": best["config"],
        "lightgbm_rounds": gb["rounds"],
        "equivalence_numpy_vs_sklearn": equivalence,
        "saved": saved,
        "hold_out": {
            **binary_metrics(p_hold, y[hold_idx]),
            "calibration": calibration_curve(p_hold, y[hold_idx]),
        },
        "validation": {
            "logistic": {**binary_metrics(p_val, yv), "calibration": calibration_curve(p_val, yv)},
            "lightgbm": {**binary_metrics(g_val, yv), "calibration": calibration_curve(g_val, yv)},
        },
        "roc": roc_rows(p_val, yv, g_val),
        "by_archetype": {
            "logistic": grouped(p_val, yv, archetype, CLASSES),
            "lightgbm": grouped(g_val, yv, archetype, CLASSES),
        },
        "by_length": {
            "logistic": grouped(p_val, yv, length, order_len),
            "lightgbm": grouped(g_val, yv, length, order_len),
        },
        "by_period": {
            "logistic": grouped(p_val, yv, period, ["before 2023-10-01", "on or after 2023-10-01"]),
            "lightgbm": grouped(g_val, yv, period, ["before 2023-10-01", "on or after 2023-10-01"]),
        },
        "standardised_coefficients": std_coef,
        "floor": floor_check(xv, lab_val),
        "final_score": final_score_summary(mv, score_b, final_scores, grades, archetype),
    }
    out = out_dir(private)
    (out / "results.json").write_text(json.dumps(results, indent=1, default=C._jsonable) + "\n",
                                      encoding="utf-8")  # fmt: skip
    pd.DataFrame({"trader_id": mv.trader_id, "archetype": archetype, "length": length,
                  "trades": mv.trades, "good": yv, "p_good": p_val, "p_good_lightgbm": g_val,
                  "score_a": mv.score_a, "score_b": score_b, "final": final_scores,
                  "grade": grades, "period": period}).to_parquet(
        out / "validation_predictions.parquet", index=False)  # fmt: skip
    log(
        json.dumps(
            {
                "chosen_C": c,
                "validation": results["validation"]["logistic"] | {"calibration": None},
            },
            default=C._jsonable,
        )
    )
    return results


def roc_rows(p: np.ndarray, y: np.ndarray, g: np.ndarray) -> dict:
    from sklearn.metrics import precision_recall_curve, roc_curve

    out = {}
    for name, q in (("logistic", p), ("lightgbm", g)):
        fpr, tpr, _ = roc_curve(y, q)
        prec, rec, _ = precision_recall_curve(y, q)
        grid = np.linspace(0, 1, 101)
        out[name] = {"fpr": grid.tolist(), "tpr": np.interp(grid, fpr, tpr).tolist(),
                     "recall": grid.tolist(),
                     "precision": np.interp(grid, rec[::-1], prec[::-1]).tolist()}  # fmt: skip
    return out


def final_score_summary(mv, score_b, final_scores, grades, archetype) -> dict:
    letters = [g for g, _ in GRADES]
    out = {"grades": letters, "by_archetype": []}
    for c in CLASSES:
        m = archetype == c
        fs = final_scores[m]
        out["by_archetype"].append({
            "archetype": c, "n": int(m.sum()),
            "score_a_mean": float(np.nanmean(mv.score_a.to_numpy()[m])),
            "score_b_mean": float(score_b[m].mean()),
            "final_quartiles": np.nanpercentile(fs, [5, 25, 50, 75, 95]).tolist(),
            "grade_counts": {g: int(sum(x == g for x, k in zip(grades, m, strict=True) if k))
                             for g in letters},
        })  # fmt: skip
    a, b = mv.score_a.to_numpy(), score_b
    ok = np.isfinite(a)
    out["score_a_vs_b_correlation"] = float(np.corrcoef(a[ok], b[ok])[0, 1])
    return out


# --- bands ---------------------------------------------------------------------------------------

BAND: dict = {}


def init_band_worker(private: str, split: str) -> None:
    C.init_worker(private, split)
    from app.trader.final_score import LayerB

    BAND["layer_b"] = LayerB.load()


def band_job(job: tuple) -> dict:
    from app.trader.engine import evaluate
    from app.trader.final_score import score_band, scorer
    from tools.trader_synth import calibrate_detectors as cd
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows, _ = job
    started = time.perf_counter()
    cfg = cd.CTX["v3"]
    history = history_from_trades(rows, balance, cd.CTX["prices"], cd.CTX["gcfg"])
    ev = evaluate(history, cd.CTX["prices"], cd.CTX["calendar"], cfg)
    point = scorer(cfg, BAND["layer_b"])(ev.features, ev.detectors, len(history.trades))
    b = score_band(ev, cfg, BAND["layer_b"])
    return {
        "trader_id": trader_id,
        "trades": len(history.trades),
        "final": point,
        "low": b.low,
        "high": b.high,
        "used": b.used,
        "seconds": time.perf_counter() - started,
    }


def cmd_bands(private: Path, processes: int = 12, log=print) -> pd.DataFrame:
    traders, jobs = C.jobs_for(C.dataset_dir(private), "validation")
    jobs = [j for j in jobs if len(j[2]) >= 10]
    log(f"{len(jobs)} validation traders")
    rows = []
    with Pool(processes, initializer=init_band_worker,
              initargs=(str(private), "validation")) as pool:  # fmt: skip
        for k, r in enumerate(pool.imap_unordered(band_job, jobs, chunksize=4)):
            rows.append(r)
            if k % 100 == 0:
                log(f"{k} done")
    table = pd.DataFrame(rows).sort_values("trader_id").reset_index(drop=True)
    table.to_parquet(out_dir(private) / "validation_bands.parquet", index=False)
    return table


def main(argv: list[str] | None = None) -> int:
    from tools.trader_synth.build_dataset import private_dir

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["fit", "bands"])
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    load_prereg()
    if args.command == "fit":
        cmd_fit(private_dir())
    else:
        cmd_bands(private_dir(), args.processes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
