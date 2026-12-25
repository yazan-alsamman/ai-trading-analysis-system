"""Step E4e (preregistration E4e-style-change-v1): the style-change check evaluated on the E4d
robustness set and the E3a3 validation split, and the Layer B gap breakdown. Evaluation only:
nothing is fitted or changed.

    python -m tools.trader_synth.e4e run [--processes 12]

The E4d set is read as stored (its committed manifest and its private files are hash-checked);
nothing is regenerated. Each variant's history is rebuilt from its stored trades and its trader's
drawn account size (the generator's Trader constructor on the stored seed; no trade is simulated),
and accepted only if the engine reproduces the stored E4d classifier features. Per-trader results
go to <private>/synthetic/e4e/ (never committed); only aggregates leave this module.
THE TEST SPLIT IS NOT READ.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
import tomllib
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from app.trader.classifier import CATEGORICAL, NUMERIC
from app.trader.final_score import feature_values
from app.trader.style_change import MIN_TRADES, SIMILAR_PAIRS, style_change
from tools.trader_synth import classifier as C
from tools.trader_synth import robustness as R

CONFIG = Path(__file__).resolve().parent / "config"
PREREG_E4E_PATH = CONFIG / "preregistration_E4e.toml"
PREREG_E4E_SHA256 = "3d71a746c88404c12108515f8d91e7be12cf14fed8df244c0b004c0d6689934a"
SPLIT = "validation"
Z = 1.959964
BREAK = datetime(2023, 10, 1)
POSITIONS = (("0-40%", 0.0, 0.4), ("40-60%", 0.4, 0.6), ("60-100%", 0.6, 1.0 + 1e-9))
FIGURES = ("style_change_recall", "style_change_false_positives", "layer_b_gap")
INPUTS = tuple(NUMERIC) + tuple(CATEGORICAL)


def _lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def load_prereg(path: Path = PREREG_E4E_PATH) -> dict:
    if _lf_sha256(path) != PREREG_E4E_SHA256:
        raise ValueError("preregistration_E4e.toml differs from the registered file")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def robustness_folder(private: Path, prereg: dict) -> Path:
    """The stored E4d set, its committed manifest and its private files hash-checked."""
    pre = prereg["preregistration"]
    ds = pre["robustness_dataset"]
    committed = R.REPO_DATASETS / ds / "manifest.json"
    if _lf_sha256(committed) != pre["robustness_manifest_sha256"]:
        raise ValueError("the E4d robustness manifest differs from the registered one")
    manifest = json.loads(committed.read_text(encoding="utf-8"))
    folder = private / "synthetic" / ds
    for name, digest in manifest["files"].items():
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"the stored robustness file {name} differs from its manifest")
    return folder


def out_dir(private: Path) -> Path:
    path = private / "synthetic" / "e4e"
    path.mkdir(parents=True, exist_ok=True)
    return path


# --- statistics -------------------------------------------------------------------------------


def wilson(k: int, n: int, z: float = Z) -> tuple[float | None, float | None, float | None]:
    """(rate, low, high) of k successes in n with the Wilson score interval."""
    if n == 0:
        return None, None, None
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, max(0.0, centre - half), min(1.0, centre + half)


def rate_row(k: int, n: int, **labels) -> dict:
    p, lo, hi = wilson(int(k), int(n))
    return {**labels, "k": int(k), "n": int(n), "rate": p, "low": lo, "high": hi}


def similar(a, b) -> bool:
    return frozenset({a, b}) in SIMILAR_PAIRS


# --- jobs ---------------------------------------------------------------------------------------


def _check(history, rows_label: dict) -> dict:
    from app.trader.engine import evaluate

    ctx = R.CTX
    started = time.perf_counter()
    ev = evaluate(history, ctx["market"].prices, ctx["calendar"], ctx["engine"])
    sc = style_change(ev, ctx["engine"].features, ctx["classifier"])
    whole = feature_values(ev.features)
    out = {**rows_label, "trades": len(history.trades), "status": sc["status"],
           "reason": sc["reason"],
           "early_top": sc["early"] and sc["early"]["top_type"],
           "early_p": sc["early"] and sc["early"]["top_probability"],
           "recent_top": sc["recent"] and sc["recent"]["top_type"],
           "recent_p": sc["recent"] and sc["recent"]["top_probability"],
           "seconds": time.perf_counter() - started}  # fmt: skip
    return out, whole


def robustness_job(job: tuple) -> dict:
    """One stored E4d variant: rebuild, check its features against the stored ones, assess."""
    from tools.trader_synth.generator import Trader, history_from_trades, rng_for

    spec, label, rows, stored = job
    ctx = R.CTX
    balance = Trader(spec, ctx["gcfg"], ctx["market"], rng_for(spec)).start_balance
    history = history_from_trades(rows, balance, ctx["market"].prices, ctx["gcfg"])
    out, whole = _check(history, label)
    out["features_match"] = same_features(whole, stored)
    return out


def validation_job(job: tuple) -> dict:
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows, label = job
    history = history_from_trades(rows, balance, R.CTX["market"].prices, R.CTX["gcfg"])
    return _check(history, {"trader_id": trader_id, **label})[0]


def same_features(whole: dict, stored: dict) -> bool:
    for name in INPUTS:
        a, b = whole.get(name), stored.get(f"f_{name}")
        a_missing = a is None or (isinstance(a, float) and a != a)
        b_missing = b is None or (isinstance(b, float) and b != b)
        if a_missing or b_missing:
            if a_missing != b_missing:
                return False
        elif isinstance(a, str) or isinstance(b, str):
            if str(a) != str(b):
                return False
        elif float(a) != float(b):
            return False
    return True


def robustness_jobs(folder: Path) -> list[tuple]:
    prereg_d = R.load_prereg()
    specs = {s.index: s for s in R.plan(prereg_d)}
    v = pd.read_parquet(folder / "variants.parquet")
    f = pd.read_parquet(folder / "features.parquet").set_index(["trader_id", "severity"])
    trades = pd.read_parquet(folder / "trades.parquet")
    groups = {k: g.drop(columns=["trader_id", "severity", "h"]).to_dict("records")
              for k, g in trades.groupby(["trader_id", "severity"], sort=False)}  # fmt: skip
    jobs = []
    for r in v[v.trades >= MIN_TRADES].itertuples():
        label = {"trader_id": r.trader_id, "index": int(r.index), "severity": r.severity,
                 "archetype": r.archetype, "second": r.second, "drift": bool(r.drift),
                 "switched_after_closes": r.switched_after_closes}  # fmt: skip
        stored = f.loc[(r.trader_id, r.severity)].to_dict()
        jobs.append((specs[int(r.index)], label, groups[(r.trader_id, r.severity)], stored))
    jobs.sort(key=lambda j: -len(j[2]))
    return jobs


def validation_jobs(private: Path) -> list[tuple]:
    folder = C.dataset_dir(private)
    traders = C.read_table(folder, SPLIT, "traders").set_index("trader_id")
    _, jobs = C.jobs_for(folder, SPLIT)
    out = []
    for trader_id, balance, rows, _ in jobs:
        if len(rows) >= MIN_TRADES:
            t = traders.loc[trader_id]
            second = t["second"] if isinstance(t["second"], str) else None
            out.append((trader_id, balance, rows,
                        {"kind": t["kind"], "first": t["first"], "second": second}))  # fmt: skip
    return out


def run_pool(fn, jobs, private: Path, processes: int, log=print) -> pd.DataFrame:
    rows = []
    with Pool(processes, initializer=R.init_worker, initargs=(str(private),)) as pool:
        for k, r in enumerate(pool.imap_unordered(fn, jobs, chunksize=2)):
            rows.append(r)
            if k % 200 == 0:
                log(f"{fn.__name__}: {k}/{len(jobs)}")
    return pd.DataFrame(rows)


def cmd_run(private: Path, processes: int = 12, log=print) -> dict:
    prereg = load_prereg()
    folder = robustness_folder(private, prereg)
    started = time.perf_counter()
    rob = run_pool(robustness_job, robustness_jobs(folder), private, processes, log)
    rob = rob.sort_values(["index", "severity"]).reset_index(drop=True)
    val = run_pool(validation_job, validation_jobs(private), private, processes, log)
    val = val.sort_values("trader_id").reset_index(drop=True)
    out = out_dir(private)
    rob.to_parquet(out / "style_robustness.parquet", index=False)
    val.to_parquet(out / "style_validation.parquet", index=False)
    return {"robustness_assessed": len(rob), "validation_assessed": len(val),
            "features_match": int(rob.features_match.sum()),
            "minutes": round((time.perf_counter() - started) / 60, 1)}  # fmt: skip


# --- metrics (aggregates only) --------------------------------------------------------------------


def position_of(row) -> str:
    share = row.switched_after_closes / row.trades
    return next(name for name, lo, hi in POSITIONS if lo <= share < hi)


def recall_rows(rob: pd.DataFrame) -> list[dict]:
    d = rob[rob.drift & rob.severity.isin(["medium", "heavy"])].copy()
    d["position"] = [position_of(r) for r in d.itertuples()]
    d["similar"] = [similar(a, b) for a, b in zip(d.archetype, d.second, strict=True)]
    d["hit"] = d.status == "detected"
    rows = []
    for sev in ("medium", "heavy", "medium+heavy"):
        s = d if sev == "medium+heavy" else d[d.severity == sev]
        for pos in ("all", *(p[0] for p in POSITIONS)):
            t = s if pos == "all" else s[s.position == pos]
            rows.append(rate_row(t.hit.sum(), len(t), severity=sev, position=pos,
                                 definition="all drift"))  # fmt: skip
            u = t[~t.similar]
            rows.append(rate_row(u.hit.sum(), len(u), severity=sev, position=pos,
                                 definition="excluding similar pairs"))  # fmt: skip
    return rows


def order_row(rob: pd.DataFrame) -> dict:
    d = rob[rob.drift & rob.severity.isin(["medium", "heavy"]) & (rob.status == "detected")]
    k = ((d.early_top == d.archetype) & (d.recent_top == d.second)).sum()
    return rate_row(k, len(d), group="detected drift traders, medium+heavy")


def false_positive_rows(rob: pd.DataFrame, val: pd.DataFrame) -> list[dict]:
    rows = []
    nd = rob[~rob.drift]
    for sev in R.SEVERITIES:
        s = nd[nd.severity == sev]
        rows.append(rate_row((s.status == "detected").sum(), len(s), group=f"robustness {sev}"))
    for kind in ("pure", "blend"):
        s = val[val.kind == kind]
        rows.append(rate_row((s.status == "detected").sum(), len(s), group=f"validation {kind}"))
    return rows


def assessed_rows(variants: pd.DataFrame, val_traders: pd.DataFrame) -> list[dict]:
    rows = []
    v = variants[variants.trades >= 10]
    for sev in R.SEVERITIES:
        s = v[v.severity == sev]
        for drift in (False, True):
            t = s[s.drift == drift]
            if len(t):
                rows.append(
                    rate_row(
                        (t.trades >= MIN_TRADES).sum(),
                        len(t),
                        group=f"robustness {sev} {'drift' if drift else 'non-drift'}",
                    )
                )
    vt = val_traders[val_traders.trades >= 10]
    for kind in ("pure", "blend"):
        t = vt[vt.kind == kind]
        rows.append(rate_row((t.trades >= MIN_TRADES).sum(), len(t), group=f"validation {kind}"))
    return rows


def reason_rows(rob: pd.DataFrame, val: pd.DataFrame) -> list[dict]:
    rows = []
    groups = [("robustness drift medium+heavy",
               rob[rob.drift & rob.severity.isin(["medium", "heavy"])]),
              ("robustness non-drift", rob[~rob.drift])]  # fmt: skip
    groups += [(f"validation {k}", val[val.kind == k]) for k in ("pure", "blend")]
    for name, s in groups:
        counts = s.reason.fillna("detected").value_counts()
        rows.append({"group": name, "n": int(len(s)),
                     **{r: int(counts.get(r, 0)) for r in
                        ("detected", "half_unclear", "top_below_0_5", "same_type",
                         "similar_pair")}})  # fmt: skip
    return rows


def gap_rows(variants: pd.DataFrame) -> list[dict]:
    """Layer B: mean predicted minus observed, by severity and by history end vs the break."""
    v = variants[variants.p_good.notna()].copy()
    v["part"] = np.where(v.history_end < pd.Timestamp(BREAK), "before 2023-10-01",
                         "on/after 2023-10-01")  # fmt: skip
    rows = []
    clean = {}
    for sev in R.SEVERITIES:
        for part in ("all", "before 2023-10-01", "on/after 2023-10-01"):
            s = v[v.severity == sev]
            s = s if part == "all" else s[s.part == part]
            gap = float(s.p_good.mean() - s.good.mean()) if len(s) else None
            if sev == "clean":
                clean[part] = gap
            added = None if gap is None or clean.get(part) is None else gap - clean[part]
            rows.append(
                {
                    "severity": sev,
                    "part": part,
                    "n": int(len(s)),
                    "mean_predicted": float(s.p_good.mean()) if len(s) else None,
                    "observed": float(s.good.mean()) if len(s) else None,
                    "gap": gap,
                    "clean_gap": clean.get(part),
                    "added_by_h": added,
                    "final_points_gap": None if gap is None else 50.0 * gap,
                    "final_points_added": None if added is None else 50.0 * added,
                }
            )
    return rows


def expectation(fp: list[dict]) -> dict:
    row = next(r for r in fp if r["group"] == "validation pure")
    return {
        "expectation": "false-positive rate <= 10% on validation pure traders",
        "value": row["rate"],
        "n": row["n"],
        "met": bool(row["rate"] <= 0.10),
    }


def main(argv: list[str] | None = None) -> int:
    from tools.trader_synth.build_dataset import private_dir

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--processes", type=int, default=min(12, os.cpu_count() or 1))
    args = parser.parse_args(argv)
    print(json.dumps(cmd_run(private_dir(), args.processes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
