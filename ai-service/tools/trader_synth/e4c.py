"""Step E4c (preregistration E4c-corrections-v1): the Layer B intercept offset for the October
2023 cost shift (A1) and the validation bands under the short-history band rule (A2).

    python -m tools.trader_synth.e4c offset            fit the offset, write the served Layer B
    python -m tools.trader_synth.e4c bands [--processes 12]

Results go to <private>/synthetic/e3a3-b39bbd64962b/e4c/ (never committed); only the Layer B JSON
files go to app/trader/models/. Validation figures after the offset are in-sample. THE TEST SPLIT
IS NOT READ: the loader refuses it.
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

from app.trader.classifier import MODELS_DIR, inputs_sha256
from app.trader.final_score import combine, grade
from app.trader.inference import Logistic
from tools.trader_synth import classifier as C
from tools.trader_synth import layer_b as LB
from tools.trader_synth.layer_b import SYNTH_CONFIG_DIR

PREREG_E4C_PATH = SYNTH_CONFIG_DIR / "preregistration_E4c.toml"
PREREG_E4C_SHA256 = "e81b3080827a45a6233b8853064b69e49868334303e101cfec9e23dfd413713b"
UNCORRECTED_MODEL_SHA256 = "922e0ed10c33d23bed412ae15e0a4086bf1b42768080ab1fd2285110e1c929e6"
AFTER = "on or after 2023-10-01"
PERIODS = ["before 2023-10-01", AFTER]
MODEL_ID = "layer-b-v1.1"


def load_prereg(path: Path = PREREG_E4C_PATH) -> dict:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != PREREG_E4C_SHA256:
        raise ValueError("preregistration_E4c.toml differs from the registered file")
    return tomllib.loads(raw.decode("utf-8"))


def out_dir(private: Path) -> Path:
    path = C.dataset_dir(private) / "e4c"
    path.mkdir(parents=True, exist_ok=True)
    return path


def fit_offset(decision: np.ndarray, y: np.ndarray, tol: float = 1e-12) -> tuple[float, int]:
    """Maximum-likelihood additive offset d for P = sigmoid(decision + d): Newton's method from
    0 until the step is below ``tol``. Returns (d, iterations)."""
    d = 0.0
    for k in range(1, 101):
        p = 1.0 / (1.0 + np.exp(-(decision + d)))
        step = float((y - p).sum() / (p * (1.0 - p)).sum())
        d += step
        if abs(step) < tol:
            return d, k
    raise RuntimeError("the offset did not converge")


def uncorrected_spec(models_dir: Path) -> dict:
    """The E4b Layer B (layer-b-v1): from the served file if it has no offset yet, else the same
    file with the offset removed; either way checked against the registered hash."""
    spec = json.loads((models_dir / LB.MODEL_FILE).read_text(encoding="utf-8"))
    spec.pop("intercept_offset", None)
    spec.pop("intercept_offset_fit", None)
    body = json.dumps(spec, sort_keys=True, separators=(",", ":")) + "\n"
    if hashlib.sha256(body.encode("utf-8")).hexdigest() != UNCORRECTED_MODEL_SHA256:
        raise ValueError("the Layer B coefficients differ from the registered layer-b-v1")
    return spec


def cmd_offset(private: Path, models_dir: Path = MODELS_DIR, log=print) -> dict:
    prereg = load_prereg()
    spec = uncorrected_spec(models_dir)
    base = Logistic(spec)
    v = LB.load(private, "validation")
    mv, xv = v["meta"], v["X"]
    yv = mv.good.to_numpy()
    e4b = pd.read_parquet(LB.out_dir(private) / "validation_predictions.parquet").set_index(
        "trader_id"
    )
    period = e4b.loc[mv.trader_id, "period"].to_numpy()
    d0 = base.decision(xv)
    p0 = base.predict_proba(xv)
    stored = float(np.max(np.abs(p0 - e4b.loc[mv.trader_id, "p_good"].to_numpy())))
    rows = period == AFTER
    offset, iterations = fit_offset(d0[rows], yv[rows])
    log(f"offset fitted on {int(rows.sum())} validation traders after the break")

    from tools.trader_synth.export_runtime import write_json

    corrected = {
        **spec,
        "intercept_offset": offset,
        "intercept_offset_fit": {
            "preregistration": prereg["preregistration"]["id"],
            "rows": int(rows.sum()),
            "subset": "validation traders with history end on or after 2023-10-01",
            "iterations": iterations,
            "label": "in-sample on validation; the test split gives the honest numbers (E8)",
        },
    }
    digest = write_json(models_dir / LB.MODEL_FILE, corrected)
    old = json.loads((models_dir / LB.RUNTIME_FILE).read_text(encoding="utf-8"))
    runtime = {
        **{k: old[k] for k in ("C", "cv_log_loss", "dataset", "family", "fitting_part", "target")},
        "format": "trader-layer-b-runtime/1",
        "model_id": MODEL_ID,
        "preregistration": "E4b-final-v1",
        "preregistration_sha256": LB.PREREG_E4B_SHA256,
        "correction": {
            "preregistration": prereg["preregistration"]["id"],
            "preregistration_sha256": PREREG_E4C_SHA256,
            "intercept_offset": offset,
            "uncorrected_model_sha256": UNCORRECTED_MODEL_SHA256,
            "uncorrected_runtime_sha256": prereg["preregistration"][
                "uncorrected_layer_b_runtime_sha256"
            ],
        },
        "inputs_sha256": inputs_sha256(),
        "files": {LB.MODEL_FILE: digest},
        "roles": {"model": LB.MODEL_FILE},
        "versions": {**old["versions"], "python": platform.python_version()},
    }
    runtime_sha = write_json(models_dir / LB.RUNTIME_FILE, runtime)
    served = Logistic(json.loads((models_dir / LB.MODEL_FILE).read_text(encoding="utf-8")))
    p1 = served.predict_proba(xv)
    check = float(np.max(np.abs(p1 - 1.0 / (1.0 + np.exp(-(d0 + offset))))))

    table = []
    for name, p in (("before the correction", p0), ("after the correction (in-sample)", p1)):
        table.append({"model": name, "group": "all", **LB.binary_metrics(p, yv)})
        for g in LB.grouped(p, yv, period, PERIODS):
            table.append({"model": name, **g})
    calibration = {
        name: LB.calibration_curve(p[rows], yv[rows])
        for name, p in (("before the correction", p0), ("after the correction (in-sample)", p1))
    }
    score_a = mv.score_a.to_numpy()
    final1 = np.array([combine(a, 100 * b) if np.isfinite(a) else np.nan
                       for a, b in zip(score_a, p1, strict=True)])  # fmt: skip
    pd.DataFrame({
        "trader_id": mv.trader_id.to_numpy(), "archetype": e4b.loc[mv.trader_id, "archetype"],
        "trades": mv.trades.to_numpy(), "good": yv, "period": period,
        "p_good_before": p0, "p_good": p1, "score_a": score_a, "score_b": 100 * p1,
        "final": final1, "grade": [grade(f) if np.isfinite(f) else None for f in final1],
    }).to_parquet(out_dir(private) / "validation_predictions.parquet", index=False)  # fmt: skip
    results = {
        "preregistration": prereg["preregistration"]["id"],
        "offset": offset,
        "iterations": iterations,
        "rows": int(rows.sum()),
        "stored_e4b_p_good_max_diff": stored,
        "served_check_max_diff": check,
        "runtime_sha256": runtime_sha,
        "model_sha256": digest,
        "table": table,
        "calibration_after_break": calibration,
        "base_rate_after_break": float(yv[rows].mean()),
    }
    (out_dir(private) / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    return results


# --- bands under the A2 rule ----------------------------------------------------------------------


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
    point = scorer(cfg, LB.BAND["layer_b"])(ev.features, ev.detectors, len(history.trades))
    b = score_band(ev, cfg, LB.BAND["layer_b"])
    return {
        "trader_id": trader_id,
        "trades": len(history.trades),
        "days": len({t.open_time.date() for t in history.trades}),
        "final": point,
        "low": b.low,
        "high": b.high,
        "used": b.used,
        "method": b.method,
        "reason": b.reason,
        "seconds": time.perf_counter() - started,
    }


def cmd_bands(private: Path, processes: int = 12, log=print) -> pd.DataFrame:
    load_prereg()
    _, jobs = C.jobs_for(C.dataset_dir(private), "validation")
    jobs = [j for j in jobs if len(j[2]) >= 10]
    log(f"{len(jobs)} validation traders")
    rows = []
    with Pool(processes, initializer=LB.init_band_worker,
              initargs=(str(private), "validation")) as pool:  # fmt: skip
        for k, r in enumerate(pool.imap_unordered(band_job, jobs, chunksize=4)):
            rows.append(r)
            if k % 200 == 0:
                log(f"{k} done")
    table = pd.DataFrame(rows).sort_values("trader_id").reset_index(drop=True)
    table.to_parquet(out_dir(private) / "validation_bands.parquet", index=False)
    return table


def band_summary(bands: pd.DataFrame) -> list[dict]:
    """Per history length: traders, median and quartile widths, share under 1 point, share null."""
    t = bands.assign(width=bands.high - bands.low,
                     length=C.length_bucket(bands.trades.to_numpy()))  # fmt: skip
    out = []
    for g in [b[0] for b in C.LENGTH_BUCKETS]:
        s = t[t.length == g]
        if not len(s):
            continue
        w = s.width.dropna()
        q = np.percentile(w, [25, 50, 75]) if len(w) else [np.nan] * 3
        out.append({"length": g, "traders": int(len(s)), "width_p25": float(q[0]),
                    "width_p50": float(q[1]), "width_p75": float(q[2]),
                    "under_1_point": float((w < 1.0).sum() / len(s)),
                    "null_band": float(s.width.isna().mean()),
                    "pooled": float((s.get("method") == "pooled").mean())
                    if "method" in s else None})  # fmt: skip
    return out


# --- figure rows (aggregates only) ---------------------------------------------------------------

FIGURES = ("layer_b_calibration_after_break", "band_width_before_after")


def calibration_rows(results: dict) -> list[dict]:
    rows = []
    for model, curve in results["calibration_after_break"].items():
        for c in curve:
            rows.append({"table": "calibration after 2023-10-01", "model": model, **c})
    for r in results["table"]:
        rows.append({"table": "metrics", **r})
    return rows


def band_compare_rows(before: pd.DataFrame, after: pd.DataFrame) -> list[dict]:
    rows = []
    for name, t in (("E4b rule (weekday-matched only)", before), ("E4c rule", after)):
        for r in band_summary(t):
            rows.append({"rule": name, **r})
    return rows


def main(argv: list[str] | None = None) -> int:
    from tools.trader_synth.build_dataset import private_dir

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["offset", "bands"])
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    if args.command == "offset":
        r = cmd_offset(private_dir())
        print(f"offset {r['offset']:.6f} on {r['rows']} traders; runtime {r['runtime_sha256']}")
    else:
        cmd_bands(private_dir(), args.processes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
