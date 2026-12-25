"""Step E4b figures (docs/trader/reporting.md): row builders for notebook
05_layer_b_and_final_score.ipynb. Every committed CSV holds aggregates only (no trader id, no
per-trader row)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.trader.classifier import CLASSES

STEP = "E4b"
REQUIRED = (
    "layer_b_roc_pr",
    "layer_b_calibration",
    "layer_b_coefficients",
    "layer_b_comparison",
    "layer_b_by_group",
    "layer_b_p_good_by_archetype",
    "final_score_scatter",
    "final_score_by_archetype",
    "band_width_by_length",
    "classifier_floor",
    "equivalence",
)
LENGTHS = ("10-29", "30-99", "100-299", "300+")
GRADES = ("A", "B", "C", "D", "E")
SCATTER_BINS = 10  # 10 x 10 cells of 10 points each on Score_A x Score_B


def _round(row: dict, digits: int = 4) -> dict:
    return {k: (round(v, digits) if isinstance(v, float) else v) for k, v in row.items()}


def roc_rows(results: dict) -> list[dict]:
    rows = []
    for model, curves in results["roc"].items():
        for kind, (xs, ys) in (
            ("roc", ("fpr", "tpr")),
            ("precision_recall", ("recall", "precision")),
        ):
            for x, y in zip(curves[xs], curves[ys], strict=True):
                rows.append(_round({"model": model, "curve": kind, "x": x, "y": y}))
    return rows


def calibration_rows(results: dict) -> list[dict]:
    rows = []
    for part, block in (("validation, logistic", results["validation"]["logistic"]),
                        ("validation, lightgbm", results["validation"]["lightgbm"]),
                        ("hold-out, logistic", results["hold_out"])):  # fmt: skip
        for c in block["calibration"]:
            rows.append(_round({"part": part, **c, "brier": block["brier"],
                                "log_loss": block["log_loss"]}))  # fmt: skip
    return rows


def coefficient_rows(results: dict) -> list[dict]:
    coef = results["standardised_coefficients"]
    order = sorted(coef, key=lambda k: -abs(coef[k]))
    return [_round({"rank": i + 1, "input": k, "coefficient": coef[k]}, 5)
            for i, k in enumerate(order)]  # fmt: skip


def comparison_rows(results: dict) -> list[dict]:
    rows = []
    for r in results["cv_logistic"]:
        rows.append(
            _round(
                {
                    "model": "logistic",
                    "config": f"C={r['C']}",
                    "cv_log_loss": r["mean"],
                    "cv_se": r["se"],
                    "chosen": r["C"] == results["chosen_C"],
                }
            )
        )
    for r in results["cv_lightgbm"]:
        cfg = r["config"]
        rows.append(_round({
            "model": "lightgbm",
            "config": f"leaves={cfg['num_leaves']} mcs={cfg['min_child_samples']} "
                      f"ff={cfg['feature_fraction']}",
            "cv_log_loss": r["mean"], "cv_se": r["se"],
            "chosen": cfg == results["lightgbm_chosen"]}))  # fmt: skip
    for model in ("logistic", "lightgbm"):
        v = results["validation"][model]
        rows.append(_round({"model": model, "config": "validation", "auc": v["auc"],
                            "brier": v["brier"], "log_loss": v["log_loss"]}))  # fmt: skip
    return rows


def group_rows(results: dict) -> list[dict]:
    rows = []
    for by in ("by_archetype", "by_length", "by_period"):
        for model in ("logistic", "lightgbm"):
            for g in results[by][model]:
                rows.append(_round({"by": by.removeprefix("by_"), "model": model, **g}))
    return rows


def scatter_rows(pred: pd.DataFrame) -> list[dict]:
    """Per archetype: counts on a 10 x 10 grid of Score_A x Score_B (0-100), and the means."""
    rows = []
    edges = np.linspace(0, 100, SCATTER_BINS + 1)
    for c in CLASSES:
        t = pred[(pred.archetype == c) & pred.score_a.notna()]
        h, _, _ = np.histogram2d(
            t.score_a.clip(0, 100), t.score_b.clip(0, 100), bins=[edges, edges]
        )
        rows.append(
            {
                "archetype": c,
                "traders": int(len(t)),
                "score_a_mean": round(float(t.score_a.mean()), 3),
                "score_b_mean": round(float(t.score_b.mean()), 3),
                "correlation": round(float(np.corrcoef(t.score_a, t.score_b)[0, 1]), 4),
                "histogram_10x10_a_rows": " ".join(str(int(v)) for v in h.ravel()),
            }
        )
    return rows


def final_rows(pred: pd.DataFrame) -> list[dict]:
    rows = []
    for c in CLASSES:
        t = pred[(pred.archetype == c) & pred.final.notna()]
        q = np.percentile(t.final, [5, 25, 50, 75, 95])
        counts = t.grade.value_counts()
        rows.append(
            _round(
                {
                    "archetype": c,
                    "traders": int(len(t)),
                    **{
                        f"final_p{p}": float(v) for p, v in zip((5, 25, 50, 75, 95), q, strict=True)
                    },
                    **{f"grade_{g}": int(counts.get(g, 0)) for g in GRADES},
                },
                3,
            )
        )
    return rows


def band_rows(bands: pd.DataFrame, length: pd.Series) -> list[dict]:
    t = bands.assign(width=bands.high - bands.low, length=length.to_numpy())
    rows = []
    for g in LENGTHS:
        w = t.loc[(t.length == g) & t.width.notna(), "width"]
        if len(w):
            q = np.percentile(w, [5, 25, 50, 75, 95])
            rows.append(_round({"length": g, "traders": int(len(w)),
                                **{f"width_p{p}": float(v) for p, v in zip((5, 25, 50, 75, 95), q,
                                                                            strict=True)},
                                "seconds_median": float(t.loc[t.length == g, "seconds"].median())},
                               3))  # fmt: skip
    return rows


def floor_rows(results: dict) -> list[dict]:
    f = results["floor"]
    rows = []
    for name in ("without_floor", "with_floor"):
        m = f[name]
        rows.append(_round({"probabilities": name.replace("_", " "), "log_loss": m["log_loss"],
                            "blend_log_loss": m["blend_log_loss"],
                            "macro_f1_pure": m["macro_f1_pure"], "ece_top": m["ece_top"],
                            "unclear_share": m["unclear_share"],
                            "zero_probabilities": m["zero_probabilities"],
                            "label": "post-hoc"}))  # fmt: skip
    return rows


def equivalence_rows(runtime: dict, results: dict) -> list[dict]:
    rows = []
    proof = runtime["equivalence"]
    for split in ("train", "validation"):
        for output, value in proof[split]["max_abs_diff"].items():
            rows.append({"model": "classifier (LightGBM, isotonic, isolation forest)",
                         "output": output, "split": split, "rows": proof[split]["rows"],
                         "max_abs_diff": value,
                         "decisions_identical": proof[split]["decisions_identical"]})  # fmt: skip
    n = {
        "train": results["traders"]["fitting_part"] + results["traders"]["hold_out"],
        "validation": results["traders"]["validation"],
    }
    for split, value in results["equivalence_numpy_vs_sklearn"].items():
        rows.append({"model": "Layer B (logistic regression)", "output": "P(good)",
                     "split": split, "rows": n[split], "max_abs_diff": value,
                     "decisions_identical": None})  # fmt: skip
    return rows
