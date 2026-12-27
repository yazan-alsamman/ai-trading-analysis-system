"""Step E8a: the frozen engine on the test split, the no-price check, the real trader and the
revenge persona (preregistration E8a-final-test-v1).

THE TEST SPLIT IS OPENED ONLY THROUGH ``open_test_split``: it checks every frozen hash of
docs/trader/freeze_E8.md and the pre-registration's hash, logs the opening (UTC time and commit)
in the private results folder, then reads the two test tables directly. ``classifier.read_table``
still refuses the split. Nothing else in the project reads it.

    python -m tools.trader_synth.e8 run [--processes 12]   # validation + test, then aggregates
    python -m tools.trader_synth.e8 reports                # real trader + revenge persona

Committed: aggregates only (docs/trader/results/E8a_aggregates.json). Private
(TRADER_ANALYSIS_PRIVATE_DIR/results/E8a/): per-trader tables, the reports, the verification.
Nothing prints a trade, a price, an account detail or a file's contents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from multiprocessing import Pool
from pathlib import Path
from statistics import median

import numpy as np
import pandas as pd

from app.trader.engine.config import file_hash

ROOT = Path(__file__).resolve().parents[2]
PREREG_E8A_PATH = ROOT / "tools" / "trader_synth" / "config" / "preregistration_E8a.toml"
PREREG_E8A_SHA256 = "c7e5d32eb9ad052c2a5327b9391aa5e90f4ac968a5cd7c5219bf5e68b56d4408"
# 2026-12-27, before the branch was published: the private file and folder names in the
# pre-registration were replaced by placeholders (<real-trader-file>, <demo-persona-file>). That
# is the only change; PREREG_E8A_SHA256 stays the registered hash (opening record, E8a2,
# aggregates) and the file now hashes to the value below.
PREREG_E8A_REDACTED_SHA256 = "ece6e10da4b27e137c3a6d356a4cc3f781001065ea1ffd4baa4bff162a2262af"
PREREG_ID = "E8a-final-test-v1"
FREEZE_DOC = ROOT / "docs" / "trader" / "freeze_E8.md"
FREEZE_MANIFEST_SHA256 = "c032904abece2e94ca3dfc5a4e6890333514bbaadc680da863ca078eb488f990"
AGGREGATES = ROOT / "docs" / "trader" / "results" / "E8a_aggregates.json"
# File names only, resolved inside TRADER_ANALYSIS_PRIVATE_DIR; never written in the repository.
REAL_FILE_ENV = "TRADER_REAL_TRADER_FILE"
REVENGE_FILE_ENV = "TRADER_DEMO_PERSONA_FILE"
SPLITS = ("validation", "test")
MIN_TRADES = 10
BLEND_STYLE_MIN = 60
DETECTORS = ("revenge", "martingale", "grid", "overtrading", "tilt", "no_stop", "stop_moved_away")
ROW = re.compile(r"^\| [^|]+ \| `([^`]+)` \| `([0-9a-f]{64})` \|$")


class TestSplitClosed(PermissionError):
    """The test split is opened only through open_test_split with the pre-registration's id."""


# --- the frozen state -----------------------------------------------------------------------------


def freeze_rows(doc: Path = FREEZE_DOC) -> list[tuple[str, str]]:
    return [m.groups() for line in doc.read_text(encoding="utf-8").splitlines()
            if (m := ROW.match(line))]  # fmt: skip


def check_freeze(root: Path = ROOT, doc: Path = FREEZE_DOC) -> None:
    rows = freeze_rows(doc)
    text = "".join(f"{sha}  {p}\n" for p, sha in rows)
    if hashlib.sha256(text.encode()).hexdigest() != FREEZE_MANIFEST_SHA256:
        raise SystemExit("freeze_E8.md no longer has the recorded manifest hash.")
    changed = [p for p, sha in rows if file_hash((root / p).read_bytes()) != sha]
    if changed:
        raise SystemExit(f"frozen files changed after the freeze: {changed}")


def load_prereg(path: Path = PREREG_E8A_PATH) -> dict:
    import tomllib

    raw = path.read_bytes()
    if file_hash(raw) != PREREG_E8A_REDACTED_SHA256:
        raise SystemExit("preregistration_E8a.toml changed: its hash is not the registered one.")
    return tomllib.loads(raw.decode("utf-8"))


def private_file_name(env: str) -> str:
    """The private file's name from ``env`` (a file name, not a path); a clear error if unset."""
    import os

    name = os.environ.get(env, "").strip()
    if not name:
        raise SystemExit(f"set {env} to the file's name inside TRADER_ANALYSIS_PRIVATE_DIR")
    if Path(name).name != name:
        raise SystemExit(f"{env} must be a file name only, not a path")
    return name


def commit() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout.strip()  # fmt: skip
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        return out + ("+uncommitted" if dirty.strip() else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def results_dir(private: Path) -> Path:
    path = private / "results" / "E8a"
    path.mkdir(parents=True, exist_ok=True)
    return path


def open_test_split(private: Path, confirm: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """THE ONE PATH THAT READS THE TEST SPLIT: (traders, trades) of dataset e3a3's test split."""
    from tools.trader_synth import classifier as C

    if confirm != PREREG_ID:
        raise TestSplitClosed("the test split opens only for preregistration E8a-final-test-v1")
    check_freeze()
    load_prereg()
    record = {"opened_utc": datetime.now(UTC).isoformat(timespec="seconds"), "commit": commit(),
              "preregistration_sha256": PREREG_E8A_SHA256,
              "freeze_manifest_sha256": FREEZE_MANIFEST_SHA256,
              "tool_sha256": file_hash(Path(__file__).read_bytes())}  # fmt: skip
    with (results_dir(private) / "openings.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")
    folder = C.dataset_dir(private)
    return (pd.read_parquet(folder / "test_traders.parquet"),
            pd.read_parquet(folder / "test_trades.parquet"))  # fmt: skip


def split_tables(private: Path, split: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    from tools.trader_synth import classifier as C

    if split == "test":
        return open_test_split(private, PREREG_ID)
    folder = C.dataset_dir(private)
    return C.read_table(folder, split, "traders"), C.read_table(folder, split, "trades")


# --- one trader -----------------------------------------------------------------------------------

CTX: dict = {}


def init_worker(private: str, split: str) -> None:
    from app.trader.classifier import TraderClassifier
    from app.trader.engine.config import CONFIG_DIR, load_engine_config
    from app.trader.final_score import LayerB
    from app.trader.ledger.config import load_config
    from app.trader.news import load_calendar
    from tools.trader_synth.build_dataset import split_dates
    from tools.trader_synth.generator import GENERATOR_V13_PATH, PREREG_E3A3_PATH, load_toml
    from tools.trader_synth.prices import cache_splits, load_split

    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    e3a3, _ = load_toml(PREREG_E3A3_PATH)
    start, end = split_dates(e3a3)[split]
    market = load_config().market
    paths = cache_splits(Path(private), market, {split: (start, end)},
                         Path(private) / "synthetic" / "cache")  # fmt: skip
    CTX.update(gcfg=gcfg, prices=load_split(paths[split], market, split, start, end),
               calendar=load_calendar(), engine=load_engine_config(CONFIG_DIR / "score_v3.toml"),
               classifier=TraderClassifier.load(), layer_b=LayerB.load())  # fmt: skip


def _probs(cls: dict, prefix: str) -> dict:
    from app.trader.classifier import CLASSES

    probs = cls.get("probabilities") or {}
    reasons = cls.get("reasons") or []
    return {f"{prefix}prob_{c}": probs.get(c) for c in CLASSES} | {
        f"{prefix}unclear": cls.get("unclear"),
        f"{prefix}ood": "out_of_distribution" in reasons,
        f"{prefix}low_probability": "low_probability" in reasons,
    }


def trader_job(job: tuple) -> dict:
    """The served chain for one stored trader, with prices and without them."""
    from app.trader.engine import evaluate
    from app.trader.engine.bootstrap import day_slots
    from app.trader.engine.report_v3 import VALIDATION_STATUS
    from app.trader.engine.score import rule_score
    from app.trader.final_score import combine, feature_values, grade, score_band
    from app.trader.style_change import style_change
    from app.trader.weak_points import BH_Q, analyse
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows = job
    started = time.perf_counter()
    ctx, cfg = CTX, CTX["engine"]
    history = history_from_trades(rows, balance, ctx["prices"], ctx["gcfg"])
    n = len(history.trades)
    ev = evaluate(history, ctx["prices"], ctx["calendar"], cfg)
    score = rule_score(ev.features, ev.detectors, n, cfg.score, cfg.minimum)
    out = {"trader_id": trader_id, "trades": n, "days": len(day_slots(history)[0]),
           "score_a": score.total, "rule_status": score.status,
           **{f"flag_{d}": bool(ev.detectors[d].flag) for d in DETECTORS}}  # fmt: skip
    if n < MIN_TRADES:
        return out | {"seconds": time.perf_counter() - started}
    feats = feature_values(ev.features)
    out |= _probs(ctx["classifier"].classify(feats, n), "")
    p_good = ctx["layer_b"].p_good(feats)
    final = combine(score.total, 100.0 * p_good)
    band = None
    if score.total is not None and n >= cfg.minimum["no_score_below"]:
        band = score_band(ev, cfg, ctx["layer_b"])
    sc = style_change(ev, cfg.features, ctx["classifier"])
    wp = analyse(ev, score if score.total is not None else None, cfg, VALIDATION_STATUS,
                 ctx["layer_b"])  # fmt: skip
    tested = wp.tested
    out |= {
        "p_good": p_good, "score_b": 100.0 * p_good, "final": final, "grade": grade(final),
        "band_low": None if band is None else band.low,
        "band_high": None if band is None else band.high,
        "band_method": None if band is None else band.method,
        "band_reason": None if band is None else band.reason,
        "style_status": sc["status"], "style_reason": sc["reason"],
        "wp_status": wp.status, "segments_status": wp.segments_status,
        "wp_items": len(wp.items), "wp_money": sum(w["kind"] != "model" for w in wp.items),
        "wp_model": sum(w["kind"] == "model" for w in wp.items),
        "eligible": len(tested), "below_rest": sum(s.below for s in tested),
        "raw_significant": sum(s.below and s.p_value <= BH_Q for s in tested),
        "bh_significant": sum(s.below and s.bh for s in tested),
        "kept": sum(s.status == "kept" for s in tested), "kept_large": wp.kept_segments_large,
    }  # fmt: skip
    ev0 = evaluate(history, None, ctx["calendar"], cfg)
    f0 = feature_values(ev0.features)
    out |= _probs(ctx["classifier"].classify(f0, n), "np_")
    out["np_p_good"] = ctx["layer_b"].p_good(f0)
    return out | {"seconds": time.perf_counter() - started}


def jobs_for(traders: pd.DataFrame, trades: pd.DataFrame) -> list[tuple]:
    by = {k: g.drop(columns="trader_id").to_dict("records")
          for k, g in trades.groupby("trader_id", sort=False)}  # fmt: skip
    jobs = [(r.trader_id, float(r.account_size), by.get(r.trader_id, []))
            for r in traders.itertuples()]  # fmt: skip
    jobs.sort(key=lambda j: -len(j[2]))
    return jobs


def run_split(private: Path, split: str, processes: int,
              log=print) -> tuple[pd.DataFrame, pd.DataFrame]:  # fmt: skip
    """(per-trader results, the split's trader table); the test split is opened here, once."""
    traders, trades = split_tables(private, split)
    jobs = jobs_for(traders, trades)
    rows, started = [], time.time()
    with Pool(processes, initializer=init_worker, initargs=(str(private), split)) as pool:
        for k, r in enumerate(pool.imap_unordered(trader_job, jobs, chunksize=2), 1):
            rows.append(r)
            if k % 200 == 0 or k == len(jobs):
                log(f"{split}: {k}/{len(jobs)}  {(time.time() - started) / 60:.1f} min")
    df = pd.DataFrame(rows).set_index("trader_id").loc[traders.trader_id].reset_index()
    labelled(df, traders).to_parquet(results_dir(private) / f"{split}_traders.parquet",
                                     index=False)  # fmt: skip
    return df, traders


LABELS = ("kind", "first", "second", "weight", "good", "regime", "sizing", "start_year",
          "account_size", "history_end")  # fmt: skip


def labelled(df: pd.DataFrame, traders: pd.DataFrame) -> pd.DataFrame:
    """Per-trader results with the labels and the detector ground truth (private only), so the
    figures need no second read of the split."""
    from tools.trader_synth import calibrate_detectors as cd

    truth = cd.truth_table(traders).add_prefix("truth_").reset_index()
    out = traders[["trader_id", *LABELS]].merge(df, on="trader_id", how="left")
    return out.merge(truth, on="trader_id", how="left")


# --- aggregates -----------------------------------------------------------------------------------


def wilson(k: int, n: int, z: float = 1.959964) -> dict:
    if not n:
        return {"k": k, "n": n, "rate": None, "low": None, "high": None}
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"k": int(k), "n": int(n), "rate": p, "low": float(c - h), "high": float(c + h)}


def calibration_equal_width(p: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    edges = np.linspace(0, 1, bins + 1)
    which = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    return [{"bin": b, "n": int((which == b).sum()), "predicted": float(p[which == b].mean()),
             "observed": float(y[which == b].mean())}
            for b in range(bins) if (which == b).any()]  # fmt: skip


def classifier_block(probs: np.ndarray, ood: np.ndarray, lab, meta: pd.DataFrame) -> dict:
    from tools.trader_synth import classifier as C

    length = C.length_bucket(meta.trades)
    order_len = [b[0] for b in C.LENGTH_BUCKETS]
    conf = C.confusion(probs, lab)
    rows = conf.sum(axis=1, keepdims=True)
    blend = ~lab.pure
    return {
        "summary": C.summary_metrics(probs, lab),
        "per_class_f1": C.per_class_f1(probs, lab),
        "confusion_counts": conf.tolist(),
        "confusion_row_share": np.where(rows > 0, conf / np.maximum(rows, 1), 0).tolist(),
        "confusion_by_length": {g: C.confusion(probs[length == g], lab.subset(length == g))
                                .tolist() for g in order_len if (length == g).any()},
        "by_length": C.by_group(probs, lab, length, order_len),
        "confident": C.confident_stats(probs, ood, lab),
        "confident_by_length": [{"group": g, **C.confident_stats(probs[length == g],
                                 ood[length == g], lab.subset(length == g))}
                                for g in order_len if (length == g).any()],
        "blend_top2_match": float(C.top2_match(probs, lab).mean()) if blend.any() else None,
        "ece_top": C.ece_top(probs, lab),
        "reliability": [r for r in C.reliability_rows(probs, lab, "frozen")
                        if r["series"] == "top"],
        "bias": {
            "start_year": C.by_group(probs, lab, meta.start_year.astype(str)),
            "regime": C.by_group(probs, lab, meta.regime),
            "account_size": C.by_group(probs, lab, C.account_bucket(meta.account_size),
                                       [b[0] for b in C.ACCOUNT_BUCKETS]),
            "sizing": C.by_group(probs, lab, meta.sizing),
        },
    }  # fmt: skip


def layer_b_block(p: np.ndarray, y: np.ndarray, meta: pd.DataFrame, strata) -> dict:
    from tools.trader_synth import classifier as C
    from tools.trader_synth import layer_b as LB

    length = C.length_bucket(meta.trades)
    return {"metrics": LB.binary_metrics(p, y), "calibration": calibration_equal_width(p, y),
            "by_archetype": LB.grouped(p, y, strata, list(C.CLASSES)),
            "by_length": LB.grouped(p, y, length, [b[0] for b in C.LENGTH_BUCKETS])}  # fmt: skip


def aggregate(df: pd.DataFrame, traders: pd.DataFrame) -> dict:
    from tools.trader_synth import calibrate_detectors as cd
    from tools.trader_synth import classifier as C

    meta_all = traders.merge(df, on="trader_id", how="left")
    truth = cd.truth_table(traders)
    detectors = {d: cd.metrics(truth.loc[meta_all.trader_id, d].to_numpy(),
                               meta_all[f"flag_{d}"].fillna(False).to_numpy())
                 for d in DETECTORS}  # fmt: skip
    meta = meta_all[meta_all.trades >= MIN_TRADES].reset_index(drop=True)
    lab = C.Labels.from_meta(meta)
    strata = np.array([C.CLASSES[k] for k in lab.strata()], dtype=object)
    probs = meta[[f"prob_{c}" for c in C.CLASSES]].to_numpy(float)
    probs0 = meta[[f"np_prob_{c}" for c in C.CLASSES]].to_numpy(float)
    ood, ood0 = meta.ood.astype(bool).to_numpy(), meta.np_ood.astype(bool).to_numpy()
    y = meta.good.astype(int).to_numpy()
    p, p0 = meta.p_good.to_numpy(float), meta.np_p_good.to_numpy(float)

    scored = meta[meta.final.notna()]
    a, b = scored.score_a.astype(float), scored.score_b.astype(float)
    sstrata = strata[meta.final.notna().to_numpy()]
    banded = meta[meta.band_low.notna()]
    width = banded.band_high - banded.band_low
    blen = C.length_bucket(banded.trades)
    inside = (banded.final >= banded.band_low) & (banded.final <= banded.band_high)
    final = {
        "scored": int(len(scored)),
        "score_a_mean": float(a.mean()), "score_b_mean": float(b.mean()),
        "pearson": float(np.corrcoef(a, b)[0, 1]),
        "spearman": float(a.rank().corr(b.rank())),
        "share_abs_diff_over_20": float(((a - b).abs() > 20).mean()),
        "by_archetype": [{"group": g, "n": int((sstrata == g).sum()),
                          "final_mean": float(scored.final[sstrata == g].mean()),
                          "final_median": float(scored.final[sstrata == g].median()),
                          "grades": scored.grade[sstrata == g].value_counts().to_dict()}
                         for g in C.CLASSES if (sstrata == g).any()],
        "band_width_by_length": [{"group": g, "n": int((blen == g).sum()),
                                  "median": float(width[blen == g].median()),
                                  "q25": float(width[blen == g].quantile(0.25)),
                                  "q75": float(width[blen == g].quantile(0.75))}
                                 for g, _, _ in C.LENGTH_BUCKETS if (blen == g).any()],
        "band_reasons": meta.band_reason.fillna("band").value_counts().to_dict(),
        "share_point_inside_band": float(inside.mean()) if len(banded) else None,
    }  # fmt: skip
    pure, blend60 = meta.kind == "pure", (meta.kind == "blend") & (meta.trades >= BLEND_STYLE_MIN)
    style = {"fpr_pure": wilson(int((meta.style_status[pure] == "detected").sum()),
                                int(pure.sum())),
             "fpr_blend_60": wilson(int((meta.style_status[blend60] == "detected").sum()),
                                    int(blend60.sum())),
             "status": meta.style_status.value_counts().to_dict(),
             # not pre-registered, added before the run for comparison with E4e (60+ trades)
             "fpr_pure_60_not_preregistered": wilson(
                 int((meta.style_status[pure & (meta.trades >= BLEND_STYLE_MIN)] == "detected")
                     .sum()), int((pure & (meta.trades >= BLEND_STYLE_MIN)).sum())),
             "reasons": meta.style_reason.fillna("none").value_counts().to_dict()}  # fmt: skip
    weak = {
        "by_archetype": [{"group": g, "n": int((strata == g).sum()),
                          "mean_items": float(meta.wp_items[strata == g].mean()),
                          "items": meta.wp_items[strata == g].value_counts().sort_index()
                          .to_dict(),
                          "share_none": float((meta.wp_items[strata == g] == 0).mean())}
                         for g in C.CLASSES if (strata == g).any()],
        "share_none": float((meta.wp_items == 0).mean()),
        "share_money": float((meta.wp_money > 0).mean()),
        "share_model": float((meta.wp_model > 0).mean()),
    }  # fmt: skip
    t = meta[meta.segments_status == "tested"]
    weak["funnel"] = {
        "traders_tested": int(len(t)),
        **{
            k: int(t[k].sum())
            for k in (
                "eligible",
                "below_rest",
                "raw_significant",
                "bh_significant",
                "kept",
                "kept_large",
            )
        },
    }
    return {
        "traders": int(len(traders)),
        "classifiable": int(len(meta)),
        "classifier": classifier_block(probs, ood, lab, meta),
        "layer_b": layer_b_block(p, y, meta, strata),
        "detectors": detectors,
        "final_score": final,
        "style_change": style,
        "weak_points": weak,
        "no_price": {
            "classifier": {
                "summary": C.summary_metrics(probs0, lab),
                "confident": C.confident_stats(probs0, ood0, lab),
            },
            "layer_b": layer_b_block(p0, y, meta, strata),
        },
    }


def jsonable(o):
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [jsonable(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating | float):
        return None if o != o else round(float(o), 6)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def cmd_run(private: Path, processes: int, log=print) -> dict:
    check_freeze()
    load_prereg()
    out = {"preregistration": PREREG_ID, "preregistration_sha256": PREREG_E8A_SHA256,
           "freeze_manifest_sha256": FREEZE_MANIFEST_SHA256,
        "tool_sha256": file_hash(Path(__file__).read_bytes()), "commit": commit(),
           "labels": {"validation": "validation (seen during development)",
                      "validation_layer_b": "validation, in-sample for the E4c offset",
                      "test": "test (opened once, frozen artifacts)"}}  # fmt: skip
    started = time.perf_counter()
    for split in SPLITS:
        df, traders = run_split(private, split, processes, log)
        out[split] = aggregate(df, traders)
    out["minutes"] = round((time.perf_counter() - started) / 60, 1)
    AGGREGATES.parent.mkdir(parents=True, exist_ok=True)
    AGGREGATES.write_text(json.dumps(jsonable(out), indent=1) + "\n", encoding="utf-8")
    return {"written": str(AGGREGATES.relative_to(ROOT)), "minutes": out["minutes"]}


# --- verification on a parsed report --------------------------------------------------------------


def independent_trades(parsed) -> dict[str, dict]:
    """Closed positions read straight from the parsed rows (not through History or the ledger)."""
    from app.trader.engine.convert import KNOWN_AT_ENTRY

    out = {}
    for p in parsed.positions:
        if p.ticket is None or p.close_time is None or p.profit is None:
            continue
        known = p.sl_status in KNOWN_AT_ENTRY
        out[str(p.ticket)] = {
            "net": float(p.profit) + float(p.swap or 0.0) + float(p.commission or 0.0)
            + float(p.fee or 0.0),
            "open": p.open_time, "close": p.close_time, "side": p.side, "volume": p.volume,
            "stop_at_entry": (p.initial_sl is not None) if known else None,
            "gold": bool(getattr(p, "is_gold", True)),
        }  # fmt: skip
    return out


def segment_members(trades: dict[str, dict], ids: list[str], segment: str,
                    weekend_hour: int) -> set[str] | None:  # fmt: skip
    """Separate code for the segments that are pure functions of the rows; None otherwise."""
    from app.trader.weak_points import WEEKDAYS

    rows = {i: trades[i] for i in ids if i in trades}
    if segment.startswith("weekday:"):
        k = WEEKDAYS.index(segment.split(":")[1])
        return {i for i, t in rows.items() if t["open"].weekday() == k}
    if segment in ("direction:long", "direction:short"):
        side = "buy" if segment.endswith("long") else "sell"
        return {i for i, t in rows.items() if t["side"] == side}
    if segment.startswith("hold:"):

        def bucket(t):
            m = (t["close"] - t["open"]).total_seconds() / 60
            return "scalper" if m < 15 else ("intraday" if m < 1440 else "swing")

        return {i for i, t in rows.items() if bucket(t) == segment.split(":")[1]}
    if segment.startswith("volume:"):
        mid = median(t["volume"] for t in rows.values())
        above = {i for i, t in rows.items() if t["volume"] > mid}
        return above if segment.endswith("above_median") else set(rows) - above
    if segment == "after_loss_15m":
        out = set()
        for i, t in rows.items():
            before = [(u["close"], j) for j, u in rows.items()
                      if j != i and u["close"] <= t["open"]]  # fmt: skip
            if before:
                close, j = max(before)
                if rows[j]["net"] < 0 and (t["open"] - close) <= timedelta(minutes=15):
                    out.add(i)
        return out
    if segment in ("with_initial_stop", "no_initial_stop"):
        want = segment == "with_initial_stop"
        return {i for i, t in rows.items() if t["stop_at_entry"] is want}
    if segment == "weekend_hold":
        out = set()
        for i, t in rows.items():
            day = t["open"].date()
            sat = day + timedelta(days=(5 - day.weekday()) % 7)
            probe = datetime(sat.year, sat.month, sat.day, weekend_hour)
            if probe < t["open"]:
                probe += timedelta(days=7)
            if probe <= t["close"]:
                out.add(i)
        return out
    return None


def verify(report: dict, parsed, history_ids: list[str], weekend_hour: int) -> dict:
    """Up to 3 reported weak points and every fired detector against the parsed rows."""
    trades = independent_trades(parsed)
    wp = report["weak_points"]
    start = wp.get("starting_balance")
    out = {"weak_points": [], "detectors": []}
    for w in [w for w in wp["items"] if w["kind"] != "model"][:3]:
        ev = w["evidence"]
        ids = list(ev["trade_ids"])
        exist = all(i in trades for i in ids) and len(set(ids)) == len(ids)
        net = sum(trades[i]["net"] for i in ids if i in trades)
        row = {"title": w["title"], "kind": w["kind"], "ids_exist_unique": exist,
               "count_matches": len(ids) == ev["trades"],
               "net_matches": abs(net - ev["net_pnl"]) <= 0.01,
               "net_difference": round(net - ev["net_pnl"], 4),
               "share_matches": None if not start or ev["net_pnl_share_of_start"] is None
               else abs(net / start - ev["net_pnl_share_of_start"]) <= 1e-6,
               "membership": []}  # fmt: skip
        single = len(ev.get("segments", [])) == 1 and not w.get("detectors")
        for seg in ev.get("segments", []):
            got = segment_members(trades, history_ids, seg["segment"], weekend_hour)
            # one segment alone: its members are the item's trades; merged with others: a subset
            ok = None if got is None else (got == set(ids) if single else got <= set(ids))
            row["membership"].append(
                {
                    "segment": seg["segment"],
                    "recomputed": got is not None,
                    "rule": "equal" if single else "subset",
                    "equal": ok,
                }
            )
        out["weak_points"].append(row)
    for name, d in report["detectors"].items():
        if d.get("flag") is not True:
            continue
        ids = list(d["trade_ids"])
        row = {
            "detector": name,
            "trades": len(ids),
            "ids_exist_unique": all(i in trades for i in ids) and len(set(ids)) == len(ids),
            "independent_net": round(sum(trades[i]["net"] for i in ids if i in trades), 2),
        }
        if name == "no_stop":
            row["ids_recomputed_equal"] = {
                i for i in history_ids if i in trades and trades[i]["stop_at_entry"] is False
            } == set(ids)
        out["detectors"].append(row)
    checks = [v for w in out["weak_points"] for k, v in w.items()
              if k in ("ids_exist_unique", "count_matches", "net_matches", "share_matches")
              and v is not None]  # fmt: skip
    checks += [m["equal"] for w in out["weak_points"] for m in w["membership"]
               if m["equal"] is not None]  # fmt: skip
    checks += [d["ids_exist_unique"] for d in out["detectors"]]
    checks += [d["ids_recomputed_equal"] for d in out["detectors"] if "ids_recomputed_equal" in d]
    out["checks"], out["passed"] = len(checks), int(sum(bool(c) for c in checks))
    return out


def summary_of(report: dict) -> dict:
    s, t = report["scores"], report["trader_type"]
    probs = t.get("probabilities") or {}
    top3 = sorted(probs.items(), key=lambda kv: -kv[1])[:3]
    band = s["final_score"].get("band")
    return {
        "trades": s["rule_score"].get("trades"),
        "score_a": s["rule_score"].get("total"), "score_b": s["outcome_score"].get("value"),
        "final": s["final_score"].get("value"), "final_status": s["final_score"].get("status"),
        "grade": s["final_score"].get("grade"),
        "band": band,
        "top_type": t.get("top_type"), "unclear": t.get("unclear"),
        "unclear_reasons": t.get("unclear_reasons"), "top3": top3,
        "style_change": (t.get("style_change") or {}).get("status"),
        "detectors_fired": [n for n, d in report["detectors"].items() if d.get("flag") is True],
        "weak_points": [w["title"] for w in report["weak_points"]["items"]],
        "weak_status": report["weak_points"]["status"],
        "segments_status": report["weak_points"]["segments"]["status"],
    }  # fmt: skip


def revenge_expectations(s: dict) -> dict:
    n = s["trades"] or 0
    r1 = None if n < MIN_TRADES else s["top_type"] in ("revenge", "martingale")
    r3 = None if n < MIN_TRADES or s["final"] is None else s["final"] < 50
    return {
        "R1": "not assessable" if r1 is None else r1,
        "R1_unclear_flag": s["unclear"],
        "R2": any(d in s["detectors_fired"] for d in ("revenge", "martingale")),
        "R3": "not assessable" if r3 is None else r3,
        "no_band_by_design": s["band"] is None or (s["band"] or {}).get("low") is None,
    }


def capture_report(parsed, sources, config) -> tuple[dict, list[str]]:
    """The v3 report, and the trade ids of the History the engine built (for membership)."""
    from app.trader.engine import report_v3

    seen: dict = {}
    original = report_v3.analyse_v2_report

    def spy(*args, **kwargs):
        result = original(*args, **kwargs)
        seen["history"] = kwargs["capture"]["history"]
        return result

    report_v3.analyse_v2_report = spy
    try:
        report = report_v3.analyse_v3_report(parsed, sources, config)
    finally:
        report_v3.analyse_v2_report = original
    return report, [t.trade_id for t in seen["history"].trades]


def cmd_reports(private: Path) -> dict:
    from app.trader import api
    from app.trader.report import parse_report
    from tools.trader_synth.portal_export import map_export

    check_freeze()
    load_prereg()
    sources, config = api.default_sources(), api.config()
    from app.trader.engine.config import CONFIG_DIR, load_engine_config

    hour = load_engine_config(CONFIG_DIR / "score_v3.toml").features["weekend_probe_hour"]
    out_dir = results_dir(private)
    result = {"commit": commit()}
    real_file, revenge_file = private_file_name(REAL_FILE_ENV), private_file_name(REVENGE_FILE_ENV)
    for name, file, parse in (("real_trader", real_file, map_export),
                              ("revenge", revenge_file,
                               lambda b: parse_report(b, config.upload))):  # fmt: skip
        failed = None
        try:
            parsed = parse((private / file).read_bytes())
            report, ids = capture_report(parsed, sources, config)
            summary = summary_of(report)
            check = verify(report, parsed, ids, hour)
        except Exception as error:  # a traceback could show rows
            failed = type(error).__name__
        if failed:
            result[name] = {"failed": failed}
            continue
        (out_dir / f"{name}_report.json").write_text(json.dumps(report, indent=1, default=str),
                                                     encoding="utf-8")  # fmt: skip
        (out_dir / f"{name}_verification.json").write_text(
            json.dumps(check, indent=1, default=str), encoding="utf-8"
        )
        result[name] = {
            "summary": summary,
            "verification": {"checks": check["checks"], "passed": check["passed"]},
        }
        if name == "revenge":
            result[name]["expectations"] = revenge_expectations(summary)
    (out_dir / "reports_summary.json").write_text(json.dumps(result, indent=1, default=str),
                                                  encoding="utf-8")  # fmt: skip
    return result


def main(argv: list[str] | None = None) -> int:
    from tools.trader_synth.build_dataset import private_dir

    parser = argparse.ArgumentParser(prog="python -m tools.trader_synth.e8")
    parser.add_argument("command", choices=("run", "reports"))
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    private = private_dir()
    if args.command == "run":
        print(json.dumps(cmd_run(private, args.processes)))
    else:
        cmd_reports(private)
        print("reports written to the private results folder")
    return 0


if __name__ == "__main__":
    sys.exit(main())
