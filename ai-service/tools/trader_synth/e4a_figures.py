"""Step E4a figures (docs/trader/reporting.md): the rows behind each figure, from the classifier's
results (``<private>/synthetic/<dataset>/e4a/results.json``) and the unsupervised check. Every
row is an aggregate: no trader's features, trades or prices."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.trader.classifier import CLASSES
from tools.trader_synth.classifier import FAMILIES, LENGTH_BUCKETS, load_prereg

STEP = "E4a"
PREREG = load_prereg()
LENGTHS = [b[0] for b in LENGTH_BUCKETS]
MODEL_NAMES = {
    "lightgbm": "LightGBM",
    "logistic": "logistic regression",
    "random_forest": "random forest",
    "final_calibrated": "final, calibrated",
}


def projection_rows(points: np.ndarray, archetype: np.ndarray, method: str,
                    bins: int = 12) -> list[dict]:  # fmt: skip
    """Per archetype: centroid, quartiles of each axis and a coarse 2-D histogram (counts), the
    aggregate behind a projection scatter."""
    out = []
    lo, hi = points.min(axis=0), points.max(axis=0)
    for k, name in enumerate(CLASSES):
        p = points[archetype == k]
        if not len(p):
            continue
        h, _, _ = np.histogram2d(p[:, 0], p[:, 1], bins=bins, range=[[lo[0], hi[0]],
                                                                       [lo[1], hi[1]]])  # fmt: skip
        out.append({
            "method": method, "archetype": name, "traders": int(len(p)),
            "x_mean": round(float(p[:, 0].mean()), 4), "y_mean": round(float(p[:, 1].mean()), 4),
            "x_q25": round(float(np.percentile(p[:, 0], 25)), 4),
            "x_q75": round(float(np.percentile(p[:, 0], 75)), 4),
            "y_q25": round(float(np.percentile(p[:, 1], 25)), 4),
            "y_q75": round(float(np.percentile(p[:, 1], 75)), 4),
            "histogram_12x12": " ".join(str(int(v)) for v in h.ravel()),
        })  # fmt: skip
    return out


def cluster_rows(table: pd.DataFrame, ari: float, silhouette: float) -> list[dict]:
    rows = []
    for cluster, row in table.iterrows():
        rows.append({"cluster": int(cluster), **{a: int(row[a]) for a in CLASSES},
                     "traders": int(row.sum()), "largest_archetype": row.idxmax(),
                     "largest_share": round(float(row.max() / row.sum()), 4),
                     "ari": round(ari, 4), "silhouette": round(silhouette, 4)})  # fmt: skip
    return rows


def confusion_rows(results: dict) -> list[dict]:
    """Every model's validation confusion matrix (pure traders), counts and row shares."""
    rows = []
    for model, m in results["confusion"].items():
        m = np.asarray(m)
        share = m / np.maximum(m.sum(axis=1, keepdims=True), 1)
        for i, true in enumerate(CLASSES):
            for j, pred in enumerate(CLASSES):
                rows.append({"model": model, "true": true, "predicted": pred, "count": int(m[i, j]),
                             "row_share": round(float(share[i, j]), 4)})  # fmt: skip
    return rows


def confusion_length_rows(results: dict) -> list[dict]:
    rows = []
    for bucket, m in results["confusion_by_length"].items():
        m = np.asarray(m)
        share = m / np.maximum(m.sum(axis=1, keepdims=True), 1)
        for i, true in enumerate(CLASSES):
            for j, pred in enumerate(CLASSES):
                rows.append(
                    {
                        "length": bucket,
                        "true": true,
                        "predicted": pred,
                        "count": int(m[i, j]),
                        "row_share": round(float(share[i, j]), 4),
                    }
                )
    return rows


def length_rows(results: dict) -> list[dict]:
    rows = []
    for model, items in results["by_length"].items():
        for r in items:
            rows.append({"model": model, "length": r["group"], **_round(r, skip=("group",))})
    for r in results["confident_by_length"]:
        rows.append({"model": "final_calibrated_confident", "length": r["group"],
                     **_round(r, skip=("group",))})  # fmt: skip
    return rows


def comparison_rows(results: dict) -> list[dict]:
    rows = []
    for f in FAMILIES:
        best = min(results["cv"][f], key=lambda r: r["mean"])
        v = results["validation"][f]
        rows.append({"model": f, "config": str(best["config"]), "cv_log_loss": best["mean"],
                     "cv_log_loss_se": best["se"], "validation_log_loss": v["log_loss"],
                     "validation_macro_f1": v["macro_f1_pure"], "final": f == results["final"],
                     "calibrated": False})  # fmt: skip
    v = results["validation_final_calibrated"]
    rows.append({"model": f"{results['final']} (calibrated)", "config": "",
                 "cv_log_loss": None, "cv_log_loss_se": None, "validation_log_loss": v["log_loss"],
                 "validation_macro_f1": v["macro_f1_pure"], "final": True,
                 "calibrated": True})  # fmt: skip
    return [_round(r) for r in rows]


def grid_rows(results: dict) -> list[dict]:
    """Every configuration's CV log loss (the selection table)."""
    return [_round({"model": f, "config": str(r["config"]), "cv_log_loss": r["mean"],
                    "cv_log_loss_se": r["se"], "chosen": r["config"] == results["chosen"][f]})
            for f in FAMILIES for r in results["cv"][f]]  # fmt: skip


def importance_rows(results: dict, top: int = 20) -> list[dict]:
    imp = results["importance"]
    gain = pd.Series(imp["gain"])
    shap = pd.DataFrame(imp["shap"])
    order = shap.sum(axis=1).sort_values(ascending=False).index[:top]
    rows = []
    for name in order:
        rows.append(
            {
                "input": name,
                "gain": round(float(gain[name]), 2),
                "gain_share": round(float(gain[name] / gain.sum()), 4),
                **{f"shap_{c}": round(float(shap.loc[name, c]), 5) for c in CLASSES},
            }
        )
    return rows


def bias_rows(results: dict) -> list[dict]:
    rows = []
    for kind, items in results["bias"].items():
        for r in items:
            rows.append({"check": kind, "group": str(r["group"]), **_round(r, skip=("group",))})
    return rows


def ablation_rows(results: dict) -> list[dict]:
    ab = results["ablation"]
    rows = [{"part": "overall", "model": "main (no detector inputs)",
             "cv_log_loss": ab["cv_log_loss_main"],
             "validation_log_loss": ab["validation_main"]["log_loss"],
             "validation_macro_f1": ab["validation_main"]["macro_f1_pure"]},
            {"part": "overall", "model": "ablation (with detector inputs)",
             "cv_log_loss": ab["cv_log_loss"], "validation_log_loss": ab["validation"]["log_loss"],
             "validation_macro_f1": ab["validation"]["macro_f1_pure"]}]  # fmt: skip
    for c in CLASSES:
        rows.append(
            {
                "part": c,
                "model": "main (no detector inputs)",
                "validation_f1": ab["per_class_f1_main"][c],
            }
        )
        rows.append(
            {
                "part": c,
                "model": "ablation (with detector inputs)",
                "validation_f1": ab["per_class_f1"][c],
            }
        )
    return [_round(r) for r in rows]


def _round(row: dict, skip=()) -> dict:
    out = {}
    for k, v in row.items():
        if k in skip:
            continue
        out[k] = round(v, 4) if isinstance(v, float) and not np.isnan(v) else v
    return out
