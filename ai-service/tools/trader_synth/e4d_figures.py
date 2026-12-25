"""Step E4d metrics and figure rows (preregistration E4d-robustness-v1, A3 and A4), for notebook
06_robustness.ipynb. Inputs are the robustness set's private tables (variants, features,
trades); every row returned is an aggregate (no trader id, no per-trader value)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.trader.classifier import CLASSES
from tools.trader_synth.calibrate_detectors import DETECTORS

STEP = "E4d"
SEVERITIES = ("clean", "light", "medium", "heavy")
REQUIRED = (
    "classifier_vs_severity",
    "confusion_by_severity",
    "drift_traders",
    "layer_b_by_severity",
    "final_score_shift",
    "detectors_by_severity",
    "feature_shift",
    "ood_by_severity",
)
PER_TRADE_CODES = ("H3o", "H3m", "H3e", "H4o", "H5r", "H5f")  # the guide's touched share
ALL_CODES = PER_TRADE_CODES + ("H2", "H6t", "H6f")


def _r(row: dict, digits: int = 4) -> dict:
    return {k: (round(v, digits) if isinstance(v, float) else v) for k, v in row.items()}


def macro_f1(true: np.ndarray, pred: np.ndarray) -> float:
    scores = []
    for c in CLASSES:
        tp = np.sum((pred == c) & (true == c))
        fp = np.sum((pred == c) & (true != c))
        fn = np.sum((pred != c) & (true == c))
        scores.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(scores))


def auc(p: np.ndarray, y: np.ndarray) -> float | None:
    pos, neg = p[y == 1], p[y == 0]
    if not len(pos) or not len(neg):
        return None
    ranks = pd.Series(np.concatenate([pos, neg])).rank().to_numpy()
    return float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def log_loss(p: np.ndarray, y: np.ndarray) -> float:
    q = np.clip(p, 1e-15, 1 - 1e-15)
    return float(-np.mean(y * np.log(q) + (1 - y) * np.log(1 - q)))


def classifiable(v: pd.DataFrame) -> pd.DataFrame:
    return v[v.classifiable & (v.status == "classified")]


# --- the severity table -------------------------------------------------------------------------


def severity_rows(v: pd.DataFrame, trades: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = v[v.severity == sev]
        t = trades[trades.severity == sev]
        codes = t.h.fillna("").str.split(",")
        per_trade = codes.apply(lambda c: any(x in PER_TRADE_CODES for x in c))
        any_code = codes.apply(lambda c: any(x in ALL_CODES for x in c))
        rows.append(_r({
            "severity": sev, "variants": int(len(s)), "classifiable": int(s.classifiable.sum()),
            "drift": int(s.drift.sum()), "drift_drawn": int(s.drift_drawn.sum()),
            "history_trades": int(len(t)),
            "share_trades_h3_h4_h5": float(per_trade.mean()) if len(t) else 0.0,
            "share_trades_any_h": float(any_code.mean()) if len(t) else 0.0,
            **{f"share_{c}": float(codes.apply(lambda x, c=c: c in x).mean()) if len(t) else 0.0
               for c in ALL_CODES},
            "traders_with_burst_in_history": int((s.burst_trades_in_history > 0).sum()),
            "median_trades": float(s.trades.median()),
        }))  # fmt: skip
    return rows


# --- classifier ----------------------------------------------------------------------------------


def classifier_rows(v: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = classifiable(v[v.severity == sev])
        nd = s[~s.drift]
        conf = nd[~nd.unclear.astype(bool)]
        reasons = s.reasons.fillna("")
        rows.append(_r({
            "severity": sev, "traders": int(len(s)), "non_drift": int(len(nd)),
            "macro_f1": macro_f1(nd.archetype.to_numpy(), nd.top.to_numpy()),
            "accuracy_top": float((nd.top == nd.archetype).mean()),
            "confident": int(len(conf)),
            "confident_accuracy": float((conf.top == conf.archetype).mean()) if len(conf) else None,
            "unclear_rate": float(s.unclear.astype(bool).mean()),
            "unclear_low_probability": float(reasons.str.contains("low_probability").mean()),
            "unclear_out_of_distribution": float(
                reasons.str.contains("out_of_distribution").mean()),
            "unclear_rate_non_drift": float(nd.unclear.astype(bool).mean()),
        }))  # fmt: skip
    return rows


def confusion_rows(v: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = classifiable(v[v.severity == sev])
        nd = s[~s.drift]
        for a in CLASSES:
            t = nd[nd.archetype == a]
            for b in CLASSES:
                c = int((t.top == b).sum())
                rows.append(_r({"severity": sev, "true": a, "predicted": b, "count": c,
                                "row_share": c / len(t) if len(t) else 0.0}))  # fmt: skip
    return rows


def drift_rows(v: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = classifiable(v[v.severity == sev])
        d = s[s.drift]
        if not len(d):
            rows.append({"severity": sev, "drift_traders": 0})
            continue
        top2 = [{a, b} for a, b in zip(d.top, d.second_top, strict=True)]
        both = np.mean([{x, y} <= t for x, y, t in zip(d.archetype, d.second, top2, strict=True)])
        rows.append(_r({
            "severity": sev, "drift_traders": int(len(d)),
            "top_two_contain_both": float(both),
            "top_one_is_later": float((d.top == d.second).mean()),
            "top_one_is_first": float((d.top == d.archetype).mean()),
            "unclear_rate": float(d.unclear.astype(bool).mean()),
            "switched_by_drawdown": float((d.switch_reason == "drawdown").mean()),
        }))  # fmt: skip
    return rows


# --- Layer B -------------------------------------------------------------------------------------


def layer_b_rows(v: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = v[(v.severity == sev) & v.p_good.notna()]
        p, y = s.p_good.to_numpy(float), s.good.to_numpy(int)
        rows.append(
            _r(
                {
                    "severity": sev,
                    "traders": int(len(s)),
                    "auc": auc(p, y),
                    "brier": float(np.mean((p - y) ** 2)),
                    "log_loss": log_loss(p, y),
                    "mean_predicted": float(p.mean()),
                    "observed": float(y.mean()),
                }
            )
        )
    return rows


def roc_points(v: pd.DataFrame, grid: int = 51) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = v[(v.severity == sev) & v.p_good.notna()]
        p, y = s.p_good.to_numpy(float), s.good.to_numpy(int)
        for thr in np.linspace(1, 0, grid):
            pred = p >= thr
            rows.append(
                _r(
                    {
                        "severity": sev,
                        "threshold": float(thr),
                        "fpr": float(pred[y == 0].mean()) if (y == 0).any() else None,
                        "tpr": float(pred[y == 1].mean()) if (y == 1).any() else None,
                    }
                )
            )
    return rows


def calibration_points(v: pd.DataFrame, bins: int = 10) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = v[(v.severity == sev) & v.p_good.notna()].sort_values("p_good")
        for k, idx in enumerate(np.array_split(np.arange(len(s)), bins)):
            part = s.iloc[idx]
            if len(part):
                rows.append(
                    _r(
                        {
                            "severity": sev,
                            "bin": k,
                            "n": int(len(part)),
                            "predicted": float(part.p_good.mean()),
                            "observed": float(part.good.mean()),
                        }
                    )
                )
    return rows


# --- final score ---------------------------------------------------------------------------------


def paired(v: pd.DataFrame, column: str) -> pd.DataFrame:
    base = v[v.severity == "clean"].set_index("index")[column]
    out = []
    for sev in SEVERITIES[1:]:
        s = v[v.severity == sev].set_index("index")
        both = s[column].notna() & base.reindex(s.index).notna()
        out.append(
            pd.DataFrame(
                {
                    "severity": sev,
                    "archetype": s.archetype[both],
                    "drift": s.drift[both],
                    "shift": s[column][both] - base.reindex(s.index)[both],
                }
            )
        )
    return pd.concat(out)


def final_shift_rows(v: pd.DataFrame) -> list[dict]:
    d = paired(v, "final")
    rows = []
    for sev in SEVERITIES[1:]:
        for a in ("all", *CLASSES):
            t = d[(d.severity == sev) & ((d.archetype == a) if a != "all" else True)]
            if not len(t):
                continue
            q = np.percentile(t["shift"], [10, 25, 50, 75, 90])
            rows.append(_r({"severity": sev, "archetype": a, "pairs": int(len(t)),
                            "mean": float(t["shift"].mean()),
                            **{f"p{p}": float(x) for p, x in zip((10, 25, 50, 75, 90), q,
                                                                strict=True)},
                            "share_lower": float((t["shift"] < 0).mean())}, 3))  # fmt: skip
    return rows


def band_rows(v: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = v[(v.severity == sev) & v.final.notna()]
        w = (s.band_high - s.band_low).dropna()
        rows.append(_r({"severity": sev, "scored": int(len(s)),
                        "band_width_median": float(w.median()) if len(w) else None,
                        "band_width_p25": float(w.quantile(0.25)) if len(w) else None,
                        "band_width_p75": float(w.quantile(0.75)) if len(w) else None,
                        "null_band": float(s.band_low.isna().mean()),
                        "pooled": float((s.band_method == "pooled").mean())}, 3))  # fmt: skip
    return rows


# --- detectors -----------------------------------------------------------------------------------


def detector_rows(v: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = v[(v.severity == sev) & (v.trades >= 10) & ~v.drift]
        for d in DETECTORS:
            truth, flag = s[f"truth_{d}"].astype(bool), s[f"flag_{d}"].astype(bool)
            rows.append(_r({"severity": sev, "detector": d, "traders": int(len(s)),
                            "positives": int(truth.sum()),
                            "recall": float(flag[truth].mean()) if truth.any() else None,
                            "fpr": float(flag[~truth].mean()) if (~truth).any() else None,
                            "flag_rate": float(flag.mean())}))  # fmt: skip
        h2 = s[s.burst_trades_in_history > 0]
        neither = s[~s.truth_tilt.astype(bool)]
        only_h2 = h2[~h2.truth_tilt_param.astype(bool)]
        rows.append(_r({"severity": sev, "detector": "tilt (H2 bursts only)",
                        "traders": int(len(only_h2)), "positives": int(len(only_h2)),
                        "recall": float(only_h2.flag_tilt.mean()) if len(only_h2) else None,
                        "fpr": float(neither.flag_tilt.mean()) if len(neither) else None,
                        "flag_rate": float(s.flag_tilt.mean())}))  # fmt: skip
    return rows


# --- features and OOD ----------------------------------------------------------------------------


def feature_shift_rows(features: pd.DataFrame, top: list[str], v: pd.DataFrame) -> list[dict]:
    """Paired heavy minus clean, standardised by the clean standard deviation (classifiable
    non-drift traders in both)."""
    keep = v[v.classifiable & ~v.drift][["trader_id", "severity"]]
    f = features.merge(keep, on=["trader_id", "severity"])
    clean = f[f.severity == "clean"].set_index("trader_id")
    heavy = f[f.severity == "heavy"].set_index("trader_id")
    ids = clean.index.intersection(heavy.index)
    rows = []
    for rank, name in enumerate(top, 1):
        col = f"f_{name}"
        a = pd.to_numeric(clean.loc[ids, col], errors="coerce")
        b = pd.to_numeric(heavy.loc[ids, col], errors="coerce")
        ok = a.notna() & b.notna()
        sd = float(a[ok].std())
        z = (b[ok] - a[ok]) / sd if sd > 0 else (b[ok] - a[ok]) * 0
        rows.append(_r({"rank": rank, "feature": name, "pairs": int(ok.sum()),
                        "clean_median": float(a[ok].median()),
                        "heavy_median": float(b[ok].median()),
                        "shift_mean_sd": float(z.mean()), "shift_median_sd": float(z.median()),
                        "shift_p10_sd": float(z.quantile(0.1)),
                        "shift_p90_sd": float(z.quantile(0.9))}))  # fmt: skip
    return rows


def ood_rows(v: pd.DataFrame) -> list[dict]:
    rows = []
    for sev in SEVERITIES:
        s = classifiable(v[v.severity == sev])
        ood = s.reasons.fillna("").str.contains("out_of_distribution")
        rows.append(
            _r(
                {
                    "severity": sev,
                    "traders": int(len(s)),
                    "ood_rate": float(ood.mean()),
                    **{f"ood_{a}": float(ood[s.archetype == a].mean()) for a in CLASSES},
                }
            )
        )
    return rows


# --- A4 ------------------------------------------------------------------------------------------


def expectations(cls: list[dict], lb: list[dict]) -> list[dict]:
    c = {r["severity"]: r for r in cls}
    b = {r["severity"]: r for r in lb}
    drop = c["clean"]["macro_f1"] - c["light"]["macro_f1"]
    unclear = [c[s]["unclear_rate"] for s in SEVERITIES]
    return [
        {"expectation": "light macro F1 drop <= 0.05 vs clean", "value": round(drop, 4),
         "met": bool(drop <= 0.05)},
        {"expectation": "medium accuracy of confident predictions >= 0.85",
         "value": c["medium"]["confident_accuracy"],
         "met": bool(c["medium"]["confident_accuracy"] >= 0.85)},
        {"expectation": "unclear rate non-decreasing with severity",
         "value": " <= ".join(f"{u:.3f}" for u in unclear),
         "met": bool(all(a <= b_ for a, b_ in zip(unclear, unclear[1:], strict=False)))},
        {"expectation": "Layer B AUC >= 0.80 at medium", "value": b["medium"]["auc"],
         "met": bool(b["medium"]["auc"] >= 0.80)},
    ]  # fmt: skip
