"""Metrics and figures shared by the comparison notebooks (tools/trader_synth/notebooks/
comparisons/), step T3 (preregistration T3-comparisons-v1). New code for this step only.

The metric functions are the ones the third-test evaluation (notebook 01) used, so a notebook's
validation numbers and the saved third-test numbers share one definition. Every definition is
the original experiment's (classifier: tools.trader_synth.classifier; calibration:
tools.trader_synth.q2; outcome model: tools.trader_synth.layer_b; detectors:
tools.trader_synth.calibrate_detectors); this module only gathers them and adds the curve points
the figures need (aggregates only).

Nothing here reads a test split or writes a file.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from tools.trader_synth import committee_style as S

ROOT = Path(__file__).resolve().parents[2]
RESULTS_PATH = ROOT / "docs" / "trader" / "results" / "T3_comparisons.json"
E8A_PATH = ROOT / "docs" / "trader" / "results" / "E8a_aggregates.json"
Q2_PATH = ROOT / "docs" / "trader" / "results" / "Q2_calibration_comparison.json"
FPR_GRID = np.round(np.linspace(0.0, 1.0, 21), 2)
BINS = 10
STEP_CODE = r"\b(?:[EePQq]\d+[a-z0-9]*|T3)\b"


def plain(text: str) -> str:
    """A registered sentence without internal step codes: drops a bracketed or parenthesised part
    that names one, then any remaining code and its trailing colon (for the visible output)."""
    import re

    text = re.sub(r"\s*\[[^\[\]]*\]", "", text)
    inner = r"(?:[^()]|\([^()]*\))*?"
    text = re.sub(r"\s*\(" + inner + STEP_CODE + inner + r"\)", "", text)
    text = re.sub(STEP_CODE + r"(?:-[\w.-]+)?:?\s*", "", text)
    return re.sub(r"\s{2,}", " ", text).strip()


# --- saved results -------------------------------------------------------------------------------


def results() -> dict:
    """The saved third-test comparison (aggregates only)."""
    return json.loads(RESULTS_PATH.read_text(encoding="utf-8"))


def original_test() -> dict:
    """The original test's saved numbers (opened once; quoted, never recomputed)."""
    return json.loads(E8A_PATH.read_text(encoding="utf-8"))["test"]


def calibration_comparison() -> dict:
    """The earlier calibration comparison's saved numbers (validation and hold-out)."""
    return json.loads(Q2_PATH.read_text(encoding="utf-8"))


# --- curve points --------------------------------------------------------------------------------


def roc_grid(score: np.ndarray, y: np.ndarray) -> dict:
    """AUC and the true-positive rate at 21 fixed false-positive rates (0, 0.05, ..., 1)."""
    from sklearn.metrics import roc_auc_score, roc_curve

    y = np.asarray(y).astype(int)
    if y.min() == y.max():
        return {"auc": None, "fpr": FPR_GRID.tolist(), "tpr": None}
    fpr, tpr, _ = roc_curve(y, score)
    return {"auc": float(roc_auc_score(y, score)), "fpr": FPR_GRID.tolist(),
            "tpr": np.interp(FPR_GRID, fpr, tpr).tolist()}  # fmt: skip


def top_reliability(probs: np.ndarray, lab) -> list[dict]:
    """Ten equal-width bins of the top-class probability: n, mean predicted, observed label mass
    (the bins of the top-label ECE)."""
    from tools.trader_synth import classifier as tc

    return [
        {k: r[k] for k in ("bin", "n", "mean_predicted", "observed")}
        for r in tc.reliability_rows(probs, lab, "x", BINS)
        if r["series"] == "top"
    ]


# --- blocks of metrics ---------------------------------------------------------------------------


def per_class(counts: np.ndarray, classes) -> dict:
    """Precision, recall and F1 per class from a confusion matrix (rows true, columns predicted)."""
    m = np.asarray(counts, dtype=float)
    tp = np.diag(m)
    col, row = m.sum(axis=0), m.sum(axis=1)
    prec = np.divide(tp, col, out=np.zeros_like(tp), where=col > 0)
    rec = np.divide(tp, row, out=np.zeros_like(tp), where=row > 0)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros_like(tp), where=(prec + rec) > 0)
    return {c: {"precision": float(prec[k]), "recall": float(rec[k]), "f1": float(f1[k])}
            for k, c in enumerate(classes)}  # fmt: skip


def classifier_block(probs: np.ndarray, lab, ood: np.ndarray | None = None) -> dict:
    """Every classifier metric of the pre-registration on one set of probabilities."""
    from app.trader.classifier import CLASSES, UNCLEAR_BELOW
    from tools.trader_synth import classifier as tc
    from tools.trader_synth import q2

    s = tc.summary_metrics(probs, lab)
    cm = tc.confusion(probs, lab)
    pure = lab.pure
    out = {
        "traders": s["traders"], "pure": s["pure"], "blends": s["blends"],
        "macro_f1_pure": s["macro_f1_pure"], "log_loss": s["log_loss"],
        "brier": q2.brier(probs, lab), "ece_top": tc.ece_top(probs, lab),
        "blend_top2_match": s["blend_top2_match"], "per_class": per_class(cm, CLASSES),
        "confusion_counts": cm.tolist(), "reliability_top": top_reliability(probs, lab),
        "roc": {c: roc_grid(probs[pure, k], lab.a[pure] == k) for k, c in enumerate(CLASSES)},
    }  # fmt: skip
    if ood is not None:
        out["confident"] = tc.confident_stats(probs, ood, lab, UNCLEAR_BELOW)
    return out


def calibration_block(probs: np.ndarray, lab, ood: np.ndarray) -> dict:
    """The calibration comparison's metrics (log loss, Brier, ECE top and per class, coverage,
    confident accuracy, macro F1) plus the reliability points of the top class."""
    from tools.trader_synth import q2

    return {**q2.metrics(probs, lab, ood), "reliability_top": top_reliability(probs, lab)}


def binary_block(p: np.ndarray, y: np.ndarray) -> dict:
    """The outcome model's metrics: n, observed share, mean predicted, AUC, Brier, log loss, the
    10 equal-mass calibration bins and ROC points."""
    from tools.trader_synth import layer_b as LB

    return {**LB.binary_metrics(p, y), "calibration": LB.calibration_curve(p, y),
            "roc": roc_grid(p, y)}  # fmt: skip


def detector_block(truth, flags) -> dict:
    """Precision, recall, F1, false-alarm rate and counts per detector (generator truth)."""
    from tools.trader_synth import calibrate_detectors as cd

    return {n: cd.metrics(np.asarray(truth[n], bool), np.asarray(flags[n], bool))
            for n in cd.DETECTORS}  # fmt: skip


# --- the detector selection rule, with and without the cap ---------------------------------------


def select_settings(prereg: dict, flags, truth, fpr_max: float) -> dict:
    """The registered selection, in the registered order, with the given false-alarm cap; tilt
    takes the burst values chosen for overtrading under the same cap. ``fpr_max = 1.0`` makes every
    candidate eligible (the uncapped rule)."""
    from tools.trader_synth import calibrate_detectors as cd

    chosen: dict = {}
    for name in prereg["selection"]["order"]:
        bursts = None
        if name == "tilt":
            bursts = [{k: chosen["overtrading"]["values"][k] for k in cd.BURST_KEYS}]
        rows = cd.grid_metrics(prereg, flags, truth, name, bursts)
        k, how = cd.select(rows, fpr_max)
        chosen[name] = {"values": dict(rows[k]["values"]), "how": how,
                        **{m: rows[k][m] for m in ("precision", "recall", "f1", "fpr", "tp",
                                                  "fp", "fn", "tn", "flagged")}}  # fmt: skip
    return chosen


def engine_settings(chosen: dict) -> dict:
    """detector -> settings for the engine run (tilt keeps its burst values)."""
    return {n: dict(c["values"]) for n, c in chosen.items()}


def public_values(chosen: dict) -> dict:
    """detector -> settings as reported (tilt without the shared burst values)."""
    from tools.trader_synth import calibrate_detectors as cd

    return {n: {k: v for k, v in c["values"].items() if not (n == "tilt" and k in cd.BURST_KEYS)}
            for n, c in chosen.items()}  # fmt: skip


# --- figures -------------------------------------------------------------------------------------


def confusion_pair(counts_left, counts_right, titles: tuple[str, str]):
    """Two confusion matrices as row shares, side by side (validation and third test)."""
    import matplotlib.pyplot as plt

    from app.trader.classifier import CLASSES

    fig, axes = S.figure("pair", ncols=2)
    S.confusion(axes[0], counts_left, CLASSES, shares=True, title=titles[0])
    S.confusion(axes[1], counts_right, CLASSES, shares=True, title=titles[1])
    plt.show()


def per_class_bars(blocks: dict[str, dict], metric: str, title: str):
    """One metric per class for several blocks (e.g. validation and third test)."""
    import matplotlib.pyplot as plt

    from app.trader.classifier import CLASSES

    fig, ax = S.figure("wide")
    w = 0.8 / len(blocks)
    for k, (label, b) in enumerate(blocks.items()):
        vals = [b["per_class"][c][metric] for c in CLASSES]
        ax.bar(np.arange(8) + (k - (len(blocks) - 1) / 2) * w, vals, w, label=label,
               color=S.PALETTE[k])  # fmt: skip
    ax.set_xticks(range(8), CLASSES, rotation=20)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel(metric)
    ax.set_title(title)
    ax.legend(ncols=len(blocks), loc="lower right")
    plt.show()


def reliability_plot(series: dict[str, list[dict]], title: str, keys=("mean_predicted",
                     "observed")):  # fmt: skip
    """Reliability curves from saved bins (predicted against observed)."""
    import matplotlib.pyplot as plt

    fig, ax = S.figure("square")
    for k, (label, rows) in enumerate(series.items()):
        S.reliability(ax, [r[keys[0]] for r in rows], [r[keys[1]] for r in rows], label=label,
                      colour=S.PALETTE[k])  # fmt: skip
    ax.set_title(title)
    ax.legend(loc="upper left")
    plt.show()


def roc_plot(series: dict[str, dict], title: str):
    """ROC curves from saved grid points (AUC in the legend)."""
    import matplotlib.pyplot as plt

    fig, ax = S.figure("square")
    ax.plot([0, 1], [0, 1], color=S.GREY, ls=":", lw=0.8)
    for k, (label, r) in enumerate(series.items()):
        if r["tpr"] is not None:
            ax.plot(r["fpr"], r["tpr"], lw=1.4, color=S.PALETTE[k % 8],
                    label=f"{label} (AUC {r['auc']:.3f})")  # fmt: skip
    ax.set_xlabel("false positive rate")
    ax.set_ylabel("true positive rate")
    ax.set_title(title)
    ax.legend(loc="lower right", fontsize=7)
    plt.show()
