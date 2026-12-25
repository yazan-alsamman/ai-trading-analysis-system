"""Figures of step E8a (notebook 09_final_test): every E4 evaluation figure redrawn on the test
split next to validation, the detector confusion matrices, style change, weak points and the
with-price vs no-price bars. Inputs are the private labelled per-trader tables written by
``tools.trader_synth.e8 run``; each function returns (figure, aggregate rows, caption) and the
rows hold aggregates only, never a trader.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tools.trader_synth import classifier as C
from tools.trader_synth import layer_b as LB
from tools.trader_synth import reporting

SPLITS = ("validation", "test")
COLOR = {"validation": "#9ca3af", "test": "#2563eb"}
DETECTORS = ("revenge", "martingale", "grid", "overtrading", "tilt", "no_stop", "stop_moved_away")
GRADES = ("A", "B", "C", "D", "E")
DATA = (
    "Dataset e3a3-b39bbd64962b: validation (2023-01 to 2024-06, seen during development, grey)"
    " and test (2024-07 to 2025-06, opened once, blue), traders with 10+ trades; frozen"
    " artifacts of freeze_E8.md, preregistration E8a-final-test-v1; nothing fitted."
)


def classifiable(df: pd.DataFrame) -> pd.DataFrame:
    return df[df.trades >= 10].reset_index(drop=True)


def parts(df: pd.DataFrame, prefix: str = ""):
    """(labels, calibrated probabilities, OOD flags, strata names) of the classifiable traders."""
    m = classifiable(df)
    lab = C.Labels.from_meta(m)
    probs = m[[f"{prefix}prob_{c}" for c in C.CLASSES]].to_numpy(float)
    ood = m[f"{prefix}ood"].astype(bool).to_numpy()
    strata = np.array([C.CLASSES[k] for k in lab.strata()], dtype=object)
    return m, lab, probs, ood, strata


def r4(v):
    return None if v is None or v != v else round(float(v), 4)


# --- classifier -----------------------------------------------------------------------------------


def confusion_figure(data: dict[str, pd.DataFrame]):
    fig, axes = reporting.figure(2, 2, figsize=(11, 10))
    rows = []
    short = [c[:5] for c in C.CLASSES]
    for j, split in enumerate(SPLITS):
        _, lab, probs, _, _ = parts(data[split])
        conf = C.confusion(probs, lab)
        share = conf / np.maximum(conf.sum(axis=1, keepdims=True), 1)
        for i, (mat, kind) in enumerate(((conf, "count"), (share, "row share"))):
            ax = axes[i, j]
            ax.imshow(share, cmap="Blues", vmin=0, vmax=1)
            for a in range(len(C.CLASSES)):
                for b in range(len(C.CLASSES)):
                    v = mat[a, b]
                    ax.text(b, a, f"{v:.2f}" if kind == "row share" else str(int(v)),
                            ha="center", va="center", fontsize=7,
                            color="white" if share[a, b] > 0.5 else "black")  # fmt: skip
            ax.set_xticks(range(8), short, rotation=45)
            ax.set_yticks(range(8), short)
            ax.grid(False)
            ax.set_title(f"{split}: {kind} (true row, predicted column)")
        for a, t in enumerate(C.CLASSES):
            for b, p in enumerate(C.CLASSES):
                rows.append({"split": split, "true": t, "predicted": p, "count": int(conf[a, b]),
                             "row_share": r4(share[a, b])})  # fmt: skip
    return (
        fig,
        rows,
        (
            "Confusion matrices of the frozen calibrated classifier on pure traders, validation"
            " (left) and test (right): counts (top) and shares of the true row (bottom);"
            " predicted ="
            " the top class before the unclear rule.",
            DATA,
        ),
    )


def confusion_by_length_figure(data: dict[str, pd.DataFrame]):
    order = [b[0] for b in C.LENGTH_BUCKETS]
    fig, axes = reporting.figure(1, len(order), figsize=(16, 4.5))
    rows = []
    m, lab, probs, _, _ = parts(data["test"])
    length = C.length_bucket(m.trades)
    for ax, g in zip(axes, order, strict=True):
        sel = length == g
        conf = C.confusion(probs[sel], lab.subset(sel))
        share = conf / np.maximum(conf.sum(axis=1, keepdims=True), 1)
        ax.imshow(share, cmap="Blues", vmin=0, vmax=1)
        for a in range(8):
            for b in range(8):
                ax.text(b, a, str(int(conf[a, b])), ha="center", va="center", fontsize=6,
                        color="white" if share[a, b] > 0.5 else "black")  # fmt: skip
        ax.set_xticks(range(8), [c[:4] for c in C.CLASSES], rotation=60, fontsize=7)
        ax.set_yticks(range(8), [c[:4] for c in C.CLASSES], fontsize=7)
        ax.grid(False)
        ax.set_title(f"test, {g} trades (n pure = {int(lab.subset(sel).pure.sum())})")
        for a, t in enumerate(C.CLASSES):
            for b, p in enumerate(C.CLASSES):
                rows.append({"length": g, "true": t, "predicted": p, "count": int(conf[a, b])})
    return (
        fig,
        rows,
        (
            "Test-split confusion matrices of the frozen calibrated classifier by history length"
            " (pure traders): counts in the cells, shading = share of the true row.",
            DATA,
        ),
    )


def by_length_figure(data: dict[str, pd.DataFrame]):
    order = [b[0] for b in C.LENGTH_BUCKETS]
    fig, axes = reporting.figure(1, 3, figsize=(14, 4))
    rows = []
    for split in SPLITS:
        m, lab, probs, ood, _ = parts(data[split])
        length = C.length_bucket(m.trades)
        for g in order:
            sel = length == g
            s = C.summary_metrics(probs[sel], lab.subset(sel))
            c = C.confident_stats(probs[sel], ood[sel], lab.subset(sel))
            rows.append({"split": split, "length": g, "traders": int(sel.sum()),
                         "macro_f1_pure": r4(s["macro_f1_pure"]),
                         "blend_top2": r4(s["blend_top2_match"]), "log_loss": r4(s["log_loss"]),
                         "coverage": r4(c["coverage"]),
                         "confident_accuracy_pure": r4(c["confident_accuracy_pure"])})  # fmt: skip
        sub = [r for r in rows if r["split"] == split]
        x = np.arange(len(order))
        kw = {"color": COLOR[split], "marker": "o"}
        axes[0].plot(x, [r["macro_f1_pure"] for r in sub], label=f"{split} macro F1", **kw)
        axes[0].plot(x, [r["blend_top2"] for r in sub], ls="--", label=f"{split} blend top-2",
                     **kw)  # fmt: skip
        axes[1].plot(x, [r["log_loss"] for r in sub], label=split, **kw)
        axes[2].plot(x, [r["coverage"] for r in sub], label=f"{split} coverage", **kw)
        axes[2].plot(x, [r["confident_accuracy_pure"] for r in sub], ls="--",
                     label=f"{split} confident accuracy", **kw)  # fmt: skip
    for ax, t in zip(axes, ("macro F1 (pure) / blend top-2 match", "weighted log loss",
                            "coverage / accuracy of confident (pure)"), strict=True):  # fmt: skip
        ax.set_xticks(range(len(order)), order)
        ax.set_xlabel("trades in the history")
        ax.set_title(t)
        ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Frozen classifier by history length on validation (grey) and test (blue): macro F1 of"
            " pure traders and the blends' top-2 match (left), weighted log loss with the floor"
            " (middle), the unclear rule's coverage and the accuracy of confident pure predictions"
            " (right).",
            DATA,
        ),
    )


def reliability_figure(data: dict[str, pd.DataFrame]):
    fig, ax = reporting.figure(figsize=(5, 5))
    rows = []
    ax.plot([0, 1], [0, 1], color="black", lw=0.8, ls=":")
    for split in SPLITS:
        _, lab, probs, _, _ = parts(data[split])
        rel = [r for r in C.reliability_rows(probs, lab, split) if r["series"] == "top"]
        ece = C.ece_top(probs, lab)
        ax.plot([r["mean_predicted"] for r in rel], [r["observed"] for r in rel], marker="o",
                color=COLOR[split], label=f"{split} (top-label ECE {ece:.3f})")  # fmt: skip
        rows += [{"split": split, **{k: r[k] for k in ("bin", "n", "mean_predicted",
                  "observed")}, "ece_top": r4(ece)} for r in rel]  # fmt: skip
    ax.set_xlabel("mean top-class probability")
    ax.set_ylabel("label mass of the top class")
    ax.legend()
    return (
        fig,
        rows,
        (
            "Reliability of the frozen calibrated classifier's top label, 10 equal-width bins,"
            " validation (grey) and test (blue); empty bins are not drawn.",
            DATA,
        ),
    )


def unclear_figure(data: dict[str, pd.DataFrame]):
    fig, ax = reporting.figure(figsize=(6, 4))
    rows = []
    for split in SPLITS:
        _, lab, probs, ood, _ = parts(data[split])
        curve = C.unclear_curve(probs, ood, lab)
        t = [r["threshold"] for r in curve]
        ax.plot(t, [r["coverage"] for r in curve], color=COLOR[split], label=f"{split} coverage")
        ax.plot(t, [r["confident_accuracy_pure"] for r in curve], color=COLOR[split], ls="--",
                label=f"{split} accuracy (pure)")  # fmt: skip
        rows += [{"split": split, **{k: r4(v) for k, v in r.items()}} for r in curve]
    ax.axvline(0.4, color="black", lw=0.8, ls=":")
    ax.set_xlabel("probability threshold of the unclear rule")
    ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "The unclear rule as the threshold varies: coverage and accuracy of confident pure"
            " predictions, validation (grey) and test (blue); dotted: the fixed 0.40, not tuned.",
            DATA,
        ),
    )


def bias_figure(data: dict[str, pd.DataFrame]):
    groups = ("start_year", "regime", "account_size", "sizing")
    fig, axes = reporting.figure(1, 4, figsize=(16, 4))
    rows = []
    for ax, name in zip(axes, groups, strict=True):
        for k, split in enumerate(SPLITS):
            m, lab, probs, _, _ = parts(data[split])
            if name == "account_size":
                g, order = C.account_bucket(m.account_size), [b[0] for b in C.ACCOUNT_BUCKETS]
            else:
                g, order = m[name].astype(str).to_numpy(), None
            res = C.by_group(probs, lab, g, order)
            x = np.arange(len(res)) + (k - 0.5) * 0.4
            ax.bar(x, [r["macro_f1_pure"] for r in res], width=0.4, color=COLOR[split],
                   label=split)  # fmt: skip
            ax.set_xticks(np.arange(len(res)), [str(r["group"]) for r in res], rotation=30,
                          fontsize=7)  # fmt: skip
            rows += [{"split": split, "check": name, "group": str(r["group"]),
                      "traders": r["traders"], "macro_f1_pure": r4(r["macro_f1_pure"]),
                      "log_loss": r4(r["log_loss"])} for r in res]  # fmt: skip
        ax.set_title(f"macro F1 (pure) by {name}")
        ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Bias checks of the frozen classifier: macro F1 of pure traders by start year, market"
            " regime, account size and sizing mode (evaluation groups, never inputs), validation"
            " (grey) and test (blue).",
            DATA,
        ),
    )


def blend_top2_figure(data: dict[str, pd.DataFrame]):
    fig, ax = reporting.figure(figsize=(6, 4))
    rows = []
    for split in SPLITS:
        _, lab, probs, _, _ = parts(data[split])
        res = C.blend_by_weight(probs, lab)
        ax.plot([r["weight_bin"] for r in res],
                [r.get("top2_match") for r in res], marker="o", color=COLOR[split],
                label=split)  # fmt: skip
        rows += [{"split": split, **{k: (r4(v) if isinstance(v, float) else v)
                                     for k, v in r.items()}} for r in res]  # fmt: skip
    ax.set_xlabel("larger blend weight")
    ax.set_ylabel("share whose top-2 classes are its two archetypes")
    ax.legend()
    return fig, rows, ("Blended traders: share whose two most probable classes are exactly their"
                       " two archetypes, by the larger blend weight.", DATA)  # fmt: skip


# --- Layer B and the final score ------------------------------------------------------------------


def layer_b_calibration_figure(data: dict[str, pd.DataFrame]):
    from tools.trader_synth.e8 import calibration_equal_width

    fig, axes = reporting.figure(1, 2, figsize=(11, 4.5))
    rows = []
    axes[0].plot([0, 1], [0, 1], color="black", lw=0.8, ls=":")
    for split in SPLITS:
        m = classifiable(data[split])
        p, y = m.p_good.to_numpy(float), m.good.astype(int).to_numpy()
        cal = calibration_equal_width(p, y)
        met = LB.binary_metrics(p, y)
        axes[0].plot(
            [r["predicted"] for r in cal],
            [r["observed"] for r in cal],
            marker="o",
            color=COLOR[split],
            label=f"{split}: Brier {met['brier']:.3f}, log loss {met['log_loss']:.3f}",
        )
        rows += [{"split": split, "table": "calibration", **{k: r4(v) for k, v in r.items()}}
                 for r in cal]  # fmt: skip
        rows.append({"split": split, "table": "metrics", **{k: r4(v) for k, v in met.items()}})
    x = np.arange(2)
    for k, split in enumerate(SPLITS):
        met = [r for r in rows if r["split"] == split and r["table"] == "metrics"][0]
        axes[1].bar(x + (k - 0.5) * 0.35, [met["base_rate"], met["mean_p"]], width=0.35,
                    color=COLOR[split], label=split)  # fmt: skip
    axes[1].set_xticks(x, ["observed share good", "mean predicted P(good)"])
    axes[0].set_xlabel("predicted P(good)")
    axes[0].set_ylabel("observed share good")
    for ax in axes:
        ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Layer B v1.1 (with the E4c offset) calibration in 10 equal-width bins (left) and the"
            " observed share against the mean prediction (right), validation (grey; in-sample for"
            " the offset) and test (blue; the honest check of the offset).",
            DATA,
        ),
    )


def layer_b_groups_figure(data: dict[str, pd.DataFrame]):
    fig, axes = reporting.figure(2, 3, figsize=(15, 8))
    rows = []
    for split in SPLITS:
        m, _, _, _, strata = parts(data[split])
        p, y = m.p_good.to_numpy(float), m.good.astype(int).to_numpy()
        length = C.length_bucket(m.trades)
        for name, g, order in (("archetype", strata, list(C.CLASSES)),
                               ("length", length, [b[0] for b in C.LENGTH_BUCKETS])):  # fmt: skip
            for r in LB.grouped(p, y, g, order):
                rows.append({"split": split, "by": name, **{a: (r4(b) if isinstance(b, float)
                             else b) for a, b in r.items()}})  # fmt: skip
    for i, name in enumerate(("archetype", "length")):
        for j, metric in enumerate(("auc", "brier", "log_loss")):
            ax = axes[i, j]
            for k, split in enumerate(SPLITS):
                sub = [r for r in rows if r["split"] == split and r["by"] == name]
                x = np.arange(len(sub)) + (k - 0.5) * 0.4
                ax.bar(x, [r[metric] or 0 for r in sub], width=0.4, color=COLOR[split],
                       label=split)  # fmt: skip
                ax.set_xticks(np.arange(len(sub)), [r["group"][:6] for r in sub], rotation=30,
                              fontsize=7)  # fmt: skip
            ax.set_title(f"{metric} by {name}")
            ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Layer B v1.1 AUC, Brier and log loss by archetype (larger-weight archetype for blends)"
            " and by history length, validation (grey) and test (blue). AUC is empty where a group"
            " has one class only.",
            DATA,
        ),
    )


def p_good_by_archetype_figure(data: dict[str, pd.DataFrame]):
    fig, ax = reporting.figure(figsize=(9, 4))
    rows = []
    for k, split in enumerate(SPLITS):
        m, _, _, _, strata = parts(data[split])
        for j, g in enumerate(C.CLASSES):
            sel = strata == g
            pred, obs = float(m.p_good[sel].mean()), float(m.good[sel].astype(int).mean())
            rows.append({"split": split, "archetype": g, "n": int(sel.sum()),
                         "mean_predicted": r4(pred), "observed": r4(obs)})  # fmt: skip
            x = j + (k - 0.5) * 0.4
            ax.bar(x, obs, width=0.4, color=COLOR[split], alpha=0.5,
                   label=f"{split} observed" if j == 0 else None)  # fmt: skip
            ax.plot([x - 0.18, x + 0.18], [pred, pred], color="black",
                    label="mean predicted" if j == 0 and k == 0 else None)  # fmt: skip
    ax.set_xticks(range(8), C.CLASSES, rotation=30)
    ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Layer B v1.1: observed share of good traders (bars) and mean predicted"
            " P(good) (black line) per archetype, validation and test.",
            DATA,
        ),
    )


def roc_figure(data: dict[str, pd.DataFrame]):
    from sklearn.metrics import precision_recall_curve, roc_curve

    fig, axes = reporting.figure(1, 2, figsize=(10, 4.5))
    rows = []
    grid = np.linspace(0, 1, 101)
    for split in SPLITS:
        m = classifiable(data[split])
        p, y = m.p_good.to_numpy(float), m.good.astype(int).to_numpy()
        fpr, tpr, _ = roc_curve(y, p)
        prec, rec, _ = precision_recall_curve(y, p)
        tpr_i = np.interp(grid, fpr, tpr)
        prec_i = np.interp(grid, rec[::-1], prec[::-1])
        auc = LB.auc(p, y)
        axes[0].plot(grid, tpr_i, color=COLOR[split], label=f"{split} AUC {auc:.3f}")
        axes[1].plot(grid, prec_i, color=COLOR[split], label=split)
        rows += [{"split": split, "x": r4(g), "tpr": r4(a), "precision": r4(b)}
                 for g, a, b in zip(grid, tpr_i, prec_i, strict=True)]  # fmt: skip
    axes[0].plot([0, 1], [0, 1], color="black", lw=0.8, ls=":")
    axes[0].set_xlabel("false-positive rate")
    axes[0].set_ylabel("true-positive rate")
    axes[1].set_xlabel("recall")
    axes[1].set_ylabel("precision")
    for ax in axes:
        ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Layer B v1.1: ROC (left) and precision-recall (right) of P(good),"
            " validation (grey) and test (blue); interpolated on 101 points.",
            DATA,
        ),
    )


def final_score_figure(data: dict[str, pd.DataFrame]):
    fig, axes = reporting.figure(1, 2, figsize=(13, 4.5))
    rows = []
    for k, split in enumerate(SPLITS):
        m, _, _, _, strata = parts(data[split])
        ok = m.final.notna().to_numpy()
        for j, g in enumerate(C.CLASSES):
            sel = ok & (strata == g)
            vals = m.final[sel].astype(float)
            grades = m.grade[sel].value_counts()
            rows.append({"split": split, "archetype": g, "n": int(sel.sum()),
                         "mean": r4(vals.mean()), "median": r4(vals.median()),
                         "q25": r4(vals.quantile(0.25)), "q75": r4(vals.quantile(0.75)),
                         **{f"share_{gr}": r4(grades.get(gr, 0) / max(int(sel.sum()), 1))
                            for gr in GRADES}})  # fmt: skip
            x = j + (k - 0.5) * 0.4
            axes[0].plot([x, x], [vals.quantile(0.25), vals.quantile(0.75)], color=COLOR[split],
                         lw=5, label=split if j == 0 else None)  # fmt: skip
            axes[0].plot([x - 0.15, x + 0.15], [vals.median()] * 2, color="black")
    for line in (80, 65, 50, 35):
        axes[0].axhline(line, color="black", lw=0.6, ls=":")
    axes[0].set_xticks(range(8), C.CLASSES, rotation=30)
    axes[0].set_ylabel("final score (box 25-75%, line median)")
    axes[0].legend(fontsize=7)
    test = [r for r in rows if r["split"] == "test"]
    bottom = np.zeros(len(test))
    for gr, color in zip(GRADES, ("#059669", "#65a30d", "#d97706", "#ea580c", "#dc2626"),
                         strict=True):  # fmt: skip
        vals = np.array([r[f"share_{gr}"] or 0 for r in test])
        axes[1].bar(range(len(test)), vals, bottom=bottom, color=color, label=gr)
        bottom += vals
    axes[1].set_xticks(range(len(test)), [r["archetype"] for r in test], rotation=30)
    axes[1].set_title("test: share of each grade")
    axes[1].legend(fontsize=7, ncol=5)
    return (
        fig,
        rows,
        (
            "Final score (0.5 x Score_A + 0.5 x Score_B) per archetype, validation (grey) and test"
            " (blue), dotted lines the grade boundaries 80 / 65 / 50 / 35 (left); grade shares on"
            " the test split (right).",
            DATA,
        ),
    )


def score_scatter_figure(data: dict[str, pd.DataFrame]):
    fig, axes = reporting.figure(1, 2, figsize=(10, 4.5))
    rows = []
    edges = np.linspace(0, 100, 11)
    for ax, split in zip(axes, SPLITS, strict=True):
        m = classifiable(data[split])
        m = m[m.final.notna()]
        a, b = m.score_a.astype(float), m.score_b.astype(float)
        h, _, _ = np.histogram2d(a, b, bins=[edges, edges])
        ax.imshow(h.T, origin="lower", extent=(0, 100, 0, 100), cmap="Blues", aspect="auto")
        ax.grid(False)
        ax.set_xlabel("Score_A (rules)")
        ax.set_ylabel("Score_B (100 x P(good))")
        ax.set_title(f"{split}: Pearson {np.corrcoef(a, b)[0, 1]:.2f}")
        for i in range(10):
            for j in range(10):
                rows.append({"split": split, "score_a_bin": int(edges[i]),
                             "score_b_bin": int(edges[j]), "count": int(h[i, j])})  # fmt: skip
    return fig, rows, ("Score_A against Score_B: trader counts on a 10 x 10 grid (darker = more),"
                       " validation and test; CSV holds the grid counts only.", DATA)  # fmt: skip


def band_width_figure(data: dict[str, pd.DataFrame]):
    order = [b[0] for b in C.LENGTH_BUCKETS]
    fig, axes = reporting.figure(1, 2, figsize=(11, 4))
    rows = []
    for k, split in enumerate(SPLITS):
        m = classifiable(data[split])
        banded = m[m.band_low.notna()]
        width = banded.band_high - banded.band_low
        inside = (banded.final >= banded.band_low) & (banded.final <= banded.band_high)
        length = C.length_bucket(banded.trades)
        all_len = C.length_bucket(m.trades)
        for j, g in enumerate(order):
            w = width[length == g]
            rows.append({"split": split, "length": g, "traders": int((all_len == g).sum()),
                         "banded": int(len(w)), "median": r4(w.median()),
                         "q25": r4(w.quantile(0.25)), "q75": r4(w.quantile(0.75)),
                         "share_point_inside": r4(inside[length == g].mean())})  # fmt: skip
            x = j + (k - 0.5) * 0.4
            axes[0].plot([x, x], [w.quantile(0.25), w.quantile(0.75)], color=COLOR[split], lw=5,
                         label=split if j == 0 else None)  # fmt: skip
            axes[0].plot([x - 0.15, x + 0.15], [w.median()] * 2, color="black")
            axes[1].bar(x, (len(w) / max(int((all_len == g).sum()), 1)), width=0.4,
                        color=COLOR[split], label=split if j == 0 else None)  # fmt: skip
    for ax, t in zip(axes, ("band width in points (box 25-75%, line median)",
                            "share of traders with a band"), strict=True):  # fmt: skip
        ax.set_xticks(range(len(order)), order)
        ax.set_xlabel("trades in the history")
        ax.set_title(t)
        ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Final-score bootstrap band (500 resamples, E4c rule; no band under 3 trading days):"
            " width by history length (left) and share of traders with a band (right), validation"
            " (grey) and test (blue).",
            DATA,
        ),
    )


# --- detectors, style change, weak points, no price ----------------------------------------------


def detector_figure(data: dict[str, pd.DataFrame]):
    from tools.trader_synth import calibrate_detectors as cd

    fig, axes = reporting.figure(2, 7, figsize=(18, 5.5))
    rows = []
    for i, split in enumerate(SPLITS):
        df = data[split]
        for j, d in enumerate(DETECTORS):
            met = cd.metrics(df[f"truth_{d}"].astype(bool), df[f"flag_{d}"].fillna(False))
            mat = np.array([[met["tp"], met["fn"]], [met["fp"], met["tn"]]])
            ax = axes[i, j]
            ax.imshow(mat / max(mat.sum(), 1), cmap="Blues", vmin=0, vmax=0.5)
            for a in range(2):
                for b in range(2):
                    ax.text(b, a, str(int(mat[a, b])), ha="center", va="center", fontsize=8)
            ax.set_xticks([0, 1], ["flag", "no flag"], fontsize=7)
            ax.set_yticks([0, 1], ["truth", "no truth"], fontsize=7)
            ax.grid(False)
            ax.set_title(f"{split} {d}\nP {met['precision']:.2f} R {met['recall']:.2f}"
                         f" FPR {met['fpr']:.3f}", fontsize=7)  # fmt: skip
            rows.append({"split": split, "detector": d, **{k: r4(v) if isinstance(v, float)
                         else v for k, v in met.items()}})  # fmt: skip
    return (
        fig,
        rows,
        (
            "Detector confusion matrices against the generator's ground truth (E3b rules on the"
            " drawn parameters), every trader of the split: validation (top), test (bottom); P ="
            " precision, R = recall.",
            DATA.replace("traders with 10+ trades", "every trader"),
        ),
    )


def style_change_figure(data: dict[str, pd.DataFrame]):
    from tools.trader_synth.e8 import wilson

    fig, ax = reporting.figure(figsize=(7, 4))
    rows = []
    for k, split in enumerate(SPLITS):
        m = classifiable(data[split])
        groups = (("pure, 10+ trades", m.kind == "pure"),
                  ("pure, 60+ trades (as E4e)", (m.kind == "pure") & (m.trades >= 60)),
                  ("blend, 60+ trades", (m.kind == "blend") & (m.trades >= 60)))  # fmt: skip
        for j, (name, sel) in enumerate(groups):
            w = wilson(int((m.style_status[sel] == "detected").sum()), int(sel.sum()))
            rows.append({"split": split, "group": name, **{a: r4(b) if isinstance(b, float)
                         else b for a, b in w.items()}})  # fmt: skip
            x = j + (k - 0.5) * 0.4
            ax.bar(x, w["rate"] or 0, width=0.4, color=COLOR[split],
                   label=split if j == 0 else None)  # fmt: skip
            if w["rate"] is not None:
                ax.plot([x, x], [w["low"], w["high"]], color="black")
    ax.set_xticks(range(3), [g for g, _ in groups], fontsize=8)
    ax.set_ylabel("share 'detected' (false positives)")
    ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Style-change false positives: share 'detected' among pure traders (no drift) and"
            " blends (a stable mixture), Wilson 95% intervals; the 60+ pure group is not"
            " pre-registered and is shown for comparison with E4e.",
            DATA,
        ),
    )


def weak_points_figure(data: dict[str, pd.DataFrame]):
    fig, axes = reporting.figure(1, 2, figsize=(13, 4.5))
    rows = []
    for k, split in enumerate(SPLITS):
        m, _, _, _, strata = parts(data[split])
        for j, g in enumerate(C.CLASSES):
            sel = strata == g
            rows.append({"split": split, "archetype": g, "n": int(sel.sum()),
                         "mean_items": r4(m.wp_items[sel].mean()),
                         "share_none": r4((m.wp_items[sel] == 0).mean()),
                         "share_money": r4((m.wp_money[sel] > 0).mean()),
                         "share_model": r4((m.wp_model[sel] > 0).mean())})  # fmt: skip
            x = j + (k - 0.5) * 0.4
            axes[0].bar(x, rows[-1]["mean_items"], width=0.4, color=COLOR[split],
                        label=split if j == 0 else None)  # fmt: skip
            axes[1].bar(x, rows[-1]["share_none"], width=0.4, color=COLOR[split],
                        label=split if j == 0 else None)  # fmt: skip
        t = m[m.segments_status == "tested"]
        steps = ("eligible", "below_rest", "raw_significant", "bh_significant", "kept",
                 "kept_large")  # fmt: skip
        rows += [{"split": split, "funnel_step": s, "segments": int(t[s].sum()),
                  "traders_tested": int(len(t))} for s in steps]  # fmt: skip
    for ax, t in zip(axes, ("weak points per trader (mean)", "share with no weak point"),
                     strict=True):  # fmt: skip
        ax.set_xticks(range(8), C.CLASSES, rotation=30)
        ax.set_title(t)
        ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "Weak points (E5d rules) per trader by archetype (left) and share with none (right),"
            " validation (grey) and test (blue); CSV also holds the segment funnel.",
            DATA,
        ),
    )


def no_price_figure(data: dict[str, pd.DataFrame]):
    metrics = (("macro F1 (pure)", "f1"), ("classifier log loss", "ll"), ("unclear rate", "unc"),
               ("Layer B AUC", "auc"), ("Layer B Brier", "brier"))  # fmt: skip
    fig, axes = reporting.figure(1, len(metrics), figsize=(17, 3.8))
    rows = []
    for split in SPLITS:
        for source, prefix in (("with prices", ""), ("no prices", "np_")):
            m, lab, probs, ood, _ = parts(data[split], prefix)
            s = C.summary_metrics(probs, lab)
            c = C.confident_stats(probs, ood, lab)
            p = m[f"{prefix}p_good"].to_numpy(float)
            b = LB.binary_metrics(p, m.good.astype(int).to_numpy())
            rows.append({"split": split, "source": source, "f1": r4(s["macro_f1_pure"]),
                         "ll": r4(s["log_loss"]), "unc": r4(c["unclear_share"]),
                         "auc": r4(b["auc"]), "brier": r4(b["brier"]),
                         "layer_b_log_loss": r4(b["log_loss"]), "mean_p": r4(b["mean_p"]),
                         "base_rate": r4(b["base_rate"])})  # fmt: skip
    for ax, (title, key) in zip(axes, metrics, strict=True):
        for k, split in enumerate(SPLITS):
            sub = [r for r in rows if r["split"] == split]
            x = np.arange(2) + (k - 0.5) * 0.4
            ax.bar(x, [r[key] for r in sub], width=0.4, color=COLOR[split], label=split)
        ax.set_xticks(range(2), ["with prices", "no prices"])
        ax.set_title(title)
        ax.legend(fontsize=7)
    return (
        fig,
        rows,
        (
            "The frozen classifier and Layer B with the price source removed (evaluate without"
            " candles; price features missing and imputed) next to the with-price numbers,"
            " validation (grey) and test (blue).",
            DATA,
        ),
    )


FIGURES = {
    "confusion": confusion_figure,
    "confusion_by_length": confusion_by_length_figure,
    "classifier_by_length": by_length_figure,
    "reliability": reliability_figure,
    "unclear_coverage": unclear_figure,
    "bias_check": bias_figure,
    "blend_top2": blend_top2_figure,
    "layer_b_calibration": layer_b_calibration_figure,
    "layer_b_by_group": layer_b_groups_figure,
    "layer_b_p_good_by_archetype": p_good_by_archetype_figure,
    "layer_b_roc_pr": roc_figure,
    "final_score_by_archetype": final_score_figure,
    "final_score_scatter": score_scatter_figure,
    "band_width_by_length": band_width_figure,
    "detector_confusion": detector_figure,
    "style_change_false_positives": style_change_figure,
    "weak_points_summary": weak_points_figure,
    "with_vs_without_prices": no_price_figure,
}
