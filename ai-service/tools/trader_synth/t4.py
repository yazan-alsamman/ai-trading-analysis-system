"""Step T4: two supplementary, post-freeze, supervisor-requested experiments (preregistration
T4-supplementary-v1): (A) an MLP trader-type classifier against the T3 classifiers, on exactly
their data; (B) the frozen served pipeline with only each trader's first N closed trades.

    python -m tools.trader_synth.t4 train      # train_and_select: grid, seeds, calibration
    python -m tools.trader_synth.t4 dry-run    # the whole evaluation path on the validation split
    python -m tools.trader_synth.t4 open       # open_test4: ONCE (generate, check, log, evaluate)

New code for this step only: no existing module, loader or file changes, nothing under app/ is
written. T3's code (t3.py, t3_support.py) and the engine are imported, never copied or changed;
the generation helpers below are T3's driver with the split, seed, price cache and dataset folder
given as arguments (t3.py fixes them to the third test).

``open_test4`` is the only reader of test4. It refuses if its opening log holds an entry or the
results file exists, if the pre-registration's SHA-256 differs from the registered one, or if a
saved model or a shared matrix changed. It generates test4, checks it, writes the opening log
(UTC) BEFORE any test4 label, feature or prediction is computed, then computes every test4 result
of both experiments in one go. The original test (E8a), the fresh test (Q2b) and the third test
(T3) are never read.

Nothing prints a trade, a price, an account detail, a private path or a file's contents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from datetime import UTC, date, datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from tools.trader_synth import build_dataset as bd
from tools.trader_synth import quota, t3
from tools.trader_synth.generator import (
    CONFIG_DIR,
    GENERATOR_V13_PATH,
    PREREG_E3A3_PATH,
    Market,
    Regimes,
    Trailing,
    group_of,
    load_toml,
    plan_candidates,
    plan_split,
)

ROOT = Path(__file__).resolve().parents[2]
PREREG_T4_PATH = CONFIG_DIR / "preregistration_T4.toml"
PREREG_T4_SHA256 = "d49723d4634af56cbf1712f3187747de93628630698bf3e9e5a3a7359f8f1e78"
PREREG_T4_COMMIT = "14a562c"
SPLIT = "test4"
EXPERIMENTAL_T4 = ROOT / "tools" / "trader_synth" / "experimental" / "t4"
OPENING_LOG = EXPERIMENTAL_T4 / "test4_opening.log"
RESULTS_PATH = ROOT / "docs" / "trader" / "results" / "T4_experiments.json"
VALIDATION_PATH = ROOT / "docs" / "trader" / "results" / "T4_validation.json"
CLOSED_ID_RULES = {
    "E8a original test": "test-",
    "Q2b fresh test": "fresh-",
    "T3 third test": "test3-",
}
PRICE_COVERAGE = (date(2016, 1, 19), date(2026, 12, 17))
MIN_BARS_PER_MONTH = 20_000
LGBM_ROUNDS = 111
GEN_PROOF_CANDIDATES = 24
GEN_PROOF_TRADERS = 8
WALL_CLOCK = ("sim_seconds", "eval_seconds", "seconds")  # run times, not data


class Test4Opened(PermissionError):
    """Test4 is opened once."""


# --- the pre-registration ------------------------------------------------------------------------


def load_prereg(path: Path | None = None) -> dict:
    """The T4 pre-registration, refused if its SHA-256 differs from the registered one."""
    data, sha = load_toml(path or PREREG_T4_PATH)
    if sha != PREREG_T4_SHA256:
        raise SystemExit(f"preregistration_T4.toml changed: {sha} is not the registered hash.")
    return data


def generator_prereg(t4: dict) -> dict:
    """E3a3's pre-registration with only the split replaced (as t3.generator_prereg): "train" kept
    for the regime thresholds (never generated), "test4" with its period, seed and counts."""
    e3a3, sha = load_toml(PREREG_E3A3_PATH)
    if sha != t3.PREREG_E3A3_SHA256:
        raise SystemExit("preregistration_E3a3.toml changed")
    s, c = t4["split"], t4["counts"]
    out = dict(e3a3)
    out["splits"] = {
        "train": e3a3["splits"]["train"],
        SPLIT: {"start": s["start"], "end": s["end"], "seed": int(s["seed"])},
    }
    counts = dict(e3a3["counts"])
    counts["pure_per_archetype"] = {SPLIT: int(c["pure_per_archetype"])}
    counts["blends_per_pair"] = {SPLIT: int(c["blends_per_pair"])}
    counts["totals"] = {SPLIT: int(c["total"])}
    out["counts"] = counts
    return out


def dataset_id() -> str:
    return bd.dataset_id(t3.GENERATOR_V13_SHA256, PREREG_T4_SHA256, "t4-")


def dataset_dir(private: Path) -> Path:
    ds = dataset_id()
    if not ds.startswith("t4-"):
        raise SystemExit("refusing to write outside a t4 dataset")
    return private / "synthetic" / ds


def cache_dir(private: Path) -> Path:
    return private / "synthetic" / "cache_t4"


def work_dir(private: Path) -> Path:
    """Fitted models and the dry-run file (never committed)."""
    return private / "synthetic" / "t4_work"


def e3a3_dates(names=("train", "validation")) -> dict[str, tuple[date, date]]:
    e3a3, _ = load_toml(PREREG_E3A3_PATH)
    return {k: v for k, v in bd.split_dates(e3a3).items() if k in names}


# --- generation (T3's driver with the split, cache and folder as arguments) ----------------------


def init_worker(
    private: str, thresholds: dict, trailing: dict, prereg: dict, split: str, cache: str
) -> None:
    """build_dataset.init_worker for one split from the given price cache (t3.init_worker with
    the split and cache as arguments)."""
    from app.trader.engine.config import load_engine_config
    from app.trader.ledger.config import load_config
    from app.trader.news import load_calendar
    from tools.trader_synth.prices import cache_splits, load_split

    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    market_cfg = load_config().market
    engine = load_engine_config(bd.SCORE_CONFIG_PATH)
    calendar = load_calendar()
    news = bd.counted_news(calendar, engine.features)
    dates = {k: v for k, v in bd.split_dates(prereg).items() if k in ("train", split)}
    paths = cache_splits(Path(private), market_cfg, dates, Path(cache))
    start, end = dates[split]
    markets, reference = {}, {}
    ref_spread = engine.features["reference_spread"]
    for override, store in ((None, markets), (ref_spread, reference)):
        prices = load_split(paths[split], market_cfg, split, start, end, override)
        days, logc = Regimes.daily(prices)
        regimes = Regimes(
            days, logc, thresholds["t_low"], thresholds["t_high"], thresholds["v_mid"]
        )
        tdays, tlogc = Trailing.daily(prices)
        trail = Trailing(
            tdays,
            tlogc,
            trailing["window_trading_days"],
            trailing["t_low"],
            trailing["t_high"],
            trailing["v_mid"],
        )
        store[split] = Market(prices, engine.features["sessions"], news, regimes, trail)
    bd.CTX.update(
        gcfg=gcfg,
        prereg=prereg,
        engine=engine,
        calendar=calendar,
        markets=markets,
        reference=reference,
    )


def training_thresholds(private: Path, prereg: dict, cache: Path) -> tuple[dict, dict]:
    from app.trader.ledger.config import load_config
    from tools.trader_synth.generator import regime_thresholds, trailing_thresholds
    from tools.trader_synth.prices import cache_splits, load_split

    market_cfg = load_config().market
    dates = {"train": bd.split_dates(prereg)["train"]}
    paths = cache_splits(private, market_cfg, dates, cache)
    train = load_split(paths["train"], market_cfg, "train", *dates["train"])
    window = int(prereg["regime"]["window_trading_days"])
    return regime_thresholds(train), trailing_thresholds(train, window)


def _pool(fn, specs, args, processes: int, progress) -> list[dict]:
    out = []
    with Pool(processes, initializer=init_worker, initargs=args) as pool:
        for r in pool.imap(fn, specs, chunksize=4):
            out.append(r)
            if progress is not None:
                progress.tick()
    return out


def price_coverage(private: Path, t4: dict) -> dict:
    """The coverage guard (registered, as T3): the period inside the pinned price coverage and at
    least MIN_BARS_PER_MONTH M1 bars in every calendar month of it (counts only)."""
    from app.trader.ledger.config import load_config
    from tools.trader_synth.prices import cache_splits, load_split

    start, end = date.fromisoformat(t4["split"]["start"]), date.fromisoformat(t4["split"]["end"])
    market_cfg = load_config().market
    paths = cache_splits(private, market_cfg, {SPLIT: (start, end)}, cache_dir(private))
    prices = load_split(paths[SPLIT], market_cfg, SPLIT, start, end)
    t = pd.to_datetime(np.asarray(prices.t).astype("int64"), unit="m")
    months = pd.Series(1, index=t).resample("MS").sum()
    expected = len(pd.period_range(start, end, freq="M"))
    ok = bool(
        PRICE_COVERAGE[0] <= start
        and end <= PRICE_COVERAGE[1]
        and len(months) == expected
        and int(months.min()) >= MIN_BARS_PER_MONTH
    )
    return {
        "months": int(len(months)),
        "expected_months": expected,
        "min_bars_per_month": int(months.min()),
        "max_bars_per_month": int(months.max()),
        "inside_coverage": bool(PRICE_COVERAGE[0] <= start and end <= PRICE_COVERAGE[1]),
        "ok": ok,
    }


def generate(private: Path, processes: int) -> dict:
    """Test4, generated exactly as T3 generated the third test (t3.generate) with the T4 split."""
    t4 = load_prereg()
    gcfg, gen_sha = load_toml(GENERATOR_V13_PATH)
    if gen_sha != t3.GENERATOR_V13_SHA256:
        raise SystemExit("generator_v1_3.toml changed")
    prereg = generator_prereg(t4)
    e3a3_manifest = json.loads(
        (bd.REPO_DATASETS / t3.E3A3_ID / "manifest.json").read_text(encoding="utf-8")
    )
    thresholds, trailing = training_thresholds(private, prereg, cache_dir(private))
    if trailing != e3a3_manifest["regime_thresholds"]:
        raise SystemExit("the training regime thresholds differ from the E3a3 manifest's; stop")
    ds = dataset_id()
    out = dataset_dir(private)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "progress.log"
    args = (str(private), thresholds, trailing, prereg, SPLIT, str(cache_dir(private)))
    started = time.perf_counter()
    specs = plan_candidates(prereg, SPLIT)
    cands = _pool(
        bd.run_candidate, specs, args, processes, bd.Progress(log, SPLIT, "candidates", len(specs))
    )
    planned = plan_split(prereg, SPLIT)
    need = {group_of(s): 0 for s in planned}
    for s in planned:
        need[group_of(s)] += 1
    kept = set(quota.select([c["view"] for c in cands], need))
    rows = [
        {
            **c["view"],
            "kind": c["kind"],
            "planned": c["planned"],
            "selected": c["view"]["candidate"] in kept,
        }
        for c in cands
    ]
    name = f"{SPLIT}_candidates.parquet"
    files = {name: bd.write_parquet(rows, out / name)}
    specs = [s for s in specs if s.index in kept]
    results = _pool(
        bd.run_one, specs, args, processes, bd.Progress(log, SPLIT, "evaluate", len(specs))
    )
    traders = [r["trader"] for r in results]
    tables = {
        f"{SPLIT}_traders.parquet": traders,
        f"{SPLIT}_features.parquet": [r["features"] for r in results],
        f"{SPLIT}_trades.parquet": [t for r in results for t in r["trades"]],
    }
    for name, rows_ in tables.items():
        files[name] = bd.write_parquet(rows_, out / name)
    manifest = {
        "dataset_id": ds,
        "generator": "tools/trader_synth/config/" + GENERATOR_V13_PATH.name,
        "generator_version": gcfg["generator"]["version"],
        "generator_sha256": gen_sha,
        "preregistration": "tools/trader_synth/config/" + PREREG_T4_PATH.name,
        "preregistration_sha256": PREREG_T4_SHA256,
        "pipeline_preregistration_sha256": t3.PREREG_E3A3_SHA256,
        "score_config_sha256": bd.load_engine_config(bd.SCORE_CONFIG_PATH).sha256,
        "seeds": {SPLIT: int(t4["split"]["seed"])},
        "period": {SPLIT: [t4["split"]["start"], t4["split"]["end"]]},
        "regime_thresholds": trailing,
        "candidates": {SPLIT: {"candidates": len(cands), "kept": len(specs)}},
        "counts": {
            SPLIT: {
                "traders": len(traders),
                "pure": sum(t["kind"] == "pure" for t in traders),
                "blend": sum(t["kind"] == "blend" for t in traders),
                "history_trades": len(tables[f"{SPLIT}_trades.parquet"]),
            }
        },
        "files": files,
        "processes": processes,
        "wall_seconds": round(time.perf_counter() - started, 1),
    }
    text = json.dumps(manifest, indent=2, default=str)
    (out / "manifest.json").write_text(text, encoding="utf-8")
    repo = bd.REPO_DATASETS / ds
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "manifest.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    return manifest


def generation_proof(private: Path, processes: int = 12) -> dict:
    """The dry run's check of the generation wrapper: the first GEN_PROOF_CANDIDATES candidates of
    the e3a3 VALIDATION split and its first GEN_PROOF_TRADERS selected traders, regenerated through
    init_worker / run_candidate / run_one above from the existing e3a3 price cache (read only),
    must equal the stored candidate views, trader rows and feature rows exactly."""
    from tools.trader_synth import classifier as tc

    e3a3, _ = load_toml(PREREG_E3A3_PATH)
    cache = private / "synthetic" / "cache"
    manifest = json.loads(
        (bd.REPO_DATASETS / t3.E3A3_ID / "manifest.json").read_text(encoding="utf-8")
    )
    thresholds, trailing = training_thresholds(private, e3a3, cache)
    folder = tc.dataset_dir(private)
    stored = pd.read_parquet(folder / "validation_candidates.parquet").set_index("candidate")
    specs = plan_candidates(e3a3, "validation")[:GEN_PROOF_CANDIDATES]
    args = (str(private), thresholds, trailing, e3a3, "validation", str(cache))
    cands = _pool(bd.run_candidate, specs, args, min(processes, len(specs)), None)
    views_equal = all(
        {**c["view"], "kind": c["kind"], "planned": c["planned"]}
        == {
            "candidate": c["view"]["candidate"],
            **{
                k: (v.item() if hasattr(v, "item") else v)
                for k, v in stored.loc[c["view"]["candidate"]].drop("selected").items()
            },
        }
        for c in cands
    )
    sel = set(stored.index[stored.selected])
    all_specs = plan_candidates(e3a3, "validation")
    kept = [s for s in all_specs if s.index in sel]
    half = GEN_PROOF_TRADERS // 2  # pure traders and blends (the blends carry pb_ columns)
    tspecs = [s for s in kept if s.kind == "pure"][:half] + [s for s in kept if s.kind == "blend"][
        :half
    ]
    res = _pool(bd.run_one, tspecs, args, min(processes, len(tspecs)), None)
    traders = tc.read_table(folder, "validation", "traders").set_index("trader_id")
    features = tc.read_table(folder, "validation", "features").set_index("trader_id")

    def same(new: dict, old: pd.Series) -> bool:
        """Every value run_one returns equals the stored one (wall-clock timing columns aside);
        a stored column run_one does not return (another kind's parameters) must be empty."""
        a = pd.Series(new).drop(["trader_id", *WALL_CLOCK], errors="ignore")
        b = old.reindex(a.index)
        rest = old.drop([*a.index, *WALL_CLOCK], errors="ignore")
        return bool(
            all(c in old.index for c in a.index)
            and rest.isna().all()
            and all(
                (pd.isna(x) and pd.isna(y)) or x == y
                for x, y in zip(a.tolist(), b.tolist(), strict=True)
            )
        )

    traders_equal = all(same(r["trader"], traders.loc[r["trader"]["trader_id"]]) for r in res)
    features_equal = all(same(r["features"], features.loc[r["trader"]["trader_id"]]) for r in res)
    return {
        "regime_thresholds_equal_e3a3": trailing == manifest["regime_thresholds"],
        "candidates_compared": len(cands),
        "candidate_views_equal": bool(views_equal),
        "traders_compared": len(res),
        "trader_rows_equal": traders_equal,
        "feature_rows_equal": features_equal,
    }


# --- the dataset checks --------------------------------------------------------------------------


def earlier_ids(private: Path) -> dict[str, set[str]]:
    """Trader ids of the earlier datasets that are not closed tests (the id column only). The
    closed tests (E8a, Q2b, T3) are NOT read: see closed_rules_ok."""
    from tools.trader_synth import classifier as tc

    syn = private / "synthetic"
    out: dict[str, set[str]] = {}
    for ds in ("e3a-22100375c9d9", "e3a2-ff9044b95252"):
        out[ds] = t3._ids(syn / ds / "train_traders.parquet") | t3._ids(
            syn / ds / "validation_traders.parquet"
        )
    out[t3.E3A3_ID] = set()
    for split in ("train", "validation"):
        out[t3.E3A3_ID] |= set(tc.read_table(tc.dataset_dir(private), split, "traders").trader_id)
    e4d = json.loads((bd.REPO_DATASETS / t3.E4D_ID / "manifest.json").read_text(encoding="utf-8"))
    out[t3.E4D_ID] = {r["trader_id"] for r in e4d["seeds"]}
    return out


def closed_rules_ok(ids) -> dict[str, bool]:
    """Per closed test: no id of ``ids`` can be one of its ids (they follow 'test-', 'fresh-' and
    'test3-' and every test4 id starts with 'test4-')."""
    ids = list(ids)
    return {
        name: not any(i.startswith(prefix) for i in ids) for name, prefix in CLOSED_ID_RULES.items()
    }


def id_overlap(ids, earlier: dict[str, set[str]]) -> dict[str, int]:
    ids = set(ids)
    return {ds: len(ids & old) for ds, old in earlier.items()}


def earlier_seeds() -> dict[str, set[int]]:
    """Split seeds of EVERY committed dataset manifest (the t3 one included) and every seed-like
    integer of every earlier pre-registration file (all but this step's)."""
    datasets: set[int] = set()
    for m in bd.REPO_DATASETS.glob("*/manifest.json"):
        if m.parent.name.startswith("t4-"):
            continue
        s = json.loads(m.read_text(encoding="utf-8")).get("seeds")
        if isinstance(s, dict):
            datasets |= {int(v) for v in s.values()}
        elif isinstance(s, list):
            datasets |= {int(r["seed"]) for r in s}
    other: set[int] = set()
    for p in CONFIG_DIR.glob("preregistration_*.toml"):
        if p.name != PREREG_T4_PATH.name:
            other |= {int(v) for v in re.findall(r"seed\w*\s*=\s*(\d+)", p.read_text("utf-8"))}
    return {"datasets": datasets, "other_settings": other}


def seed_unused(seed: int) -> bool:
    s = earlier_seeds()
    return seed not in s["datasets"] and seed not in s["other_settings"]


def read_test4(private: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    folder = dataset_dir(private)
    return (
        pd.read_parquet(folder / f"{SPLIT}_traders.parquet"),
        pd.read_parquet(folder / f"{SPLIT}_trades.parquet"),
    )


def checks(private: Path) -> dict:
    """As t3.checks (counts and dates only: no label, no feature, no model), with the closed tests
    checked by their id rules instead of being read."""
    t4 = load_prereg()
    folder = dataset_dir(private)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    files_ok = all(
        hashlib.sha256((folder / n).read_bytes()).hexdigest() == h
        for n, h in manifest["files"].items()
    )
    traders = pd.read_parquet(
        folder / f"{SPLIT}_traders.parquet",
        columns=[
            "trader_id",
            "kind",
            "first",
            "second",
            "history_start",
            "history_end",
            "future_end",
        ],
    )
    trades = pd.read_parquet(
        folder / f"{SPLIT}_trades.parquet", columns=["open_minute", "close_minute"]
    )
    ids = set(traders.trader_id)
    start = pd.Timestamp(t4["split"]["start"])
    end_excl = pd.Timestamp(t4["split"]["end"]) + pd.Timedelta(days=1)
    times = [
        pd.to_datetime(trades[c].astype("int64"), unit="m") for c in ("open_minute", "close_minute")
    ]
    c = t4["counts"]
    pure = traders[traders.kind == "pure"]
    blend = traders[traders.kind == "blend"]
    per_arch = pure["first"].value_counts().to_dict()
    per_pair = blend.groupby(["first", "second"]).size()
    seed = int(t4["split"]["seed"])
    shared = id_overlap(ids, earlier_ids(private))
    closed = closed_rules_ok(ids)
    out = {
        "dataset_id": manifest["dataset_id"],
        "files_match_manifest": files_ok,
        "traders": int(len(traders)),
        "history_trades": int(len(trades)),
        "ids_all_test4": bool(traders.trader_id.str.startswith(f"{SPLIT}-").all()),
        "ids_unique": bool(traders.trader_id.is_unique),
        "ids_shared_with_earlier": shared,
        "closed_tests_by_id_rule": closed,
        "seed": seed,
        "seed_unused": seed_unused(seed),
        "trades_inside_period": bool(all(((t >= start) & (t < end_excl)).all() for t in times)),
        "future_inside_period": bool((pd.to_datetime(traders.future_end) <= end_excl).all()),
        "history_start_min": str(pd.to_datetime(traders.history_start).min().date()),
        "future_end_max": str(pd.to_datetime(traders.future_end).max().date()),
        "pure": int(len(pure)),
        "blends": int(len(blend)),
        "pure_per_archetype_ok": bool(
            len(per_arch) == 8 and set(per_arch.values()) == {int(c["pure_per_archetype"])}
        ),
        "blends_per_pair_ok": bool(
            len(per_pair) == 28 and set(per_pair.tolist()) == {int(c["blends_per_pair"])}
        ),
        "counts_ok": bool(
            len(pure) == c["pure"] and len(blend) == c["blends"] and len(traders) == c["total"]
        ),
    }
    out["all_ok"] = bool(
        files_ok
        and out["ids_all_test4"]
        and out["ids_unique"]
        and not any(shared.values())
        and all(closed.values())
        and out["seed_unused"]
        and out["trades_inside_period"]
        and out["future_inside_period"]
        and out["pure_per_archetype_ok"]
        and out["blends_per_pair_ok"]
        and out["counts_ok"]
    )
    return out


# --- the opening log -----------------------------------------------------------------------------


def _entries(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def openings() -> int:
    return _entries(OPENING_LOG)


def guard() -> None:
    """Refuse a second opening: an entry in the log or an existing results file."""
    if openings() or RESULTS_PATH.exists():
        raise Test4Opened("test4 has already been opened (see test4_opening.log); nothing changed")


# --- the engine run (validation for the dry run, test4 once) -------------------------------------

CTX: dict = {}


def truncate(rows: list[dict], n: int | None) -> list[dict]:
    """The FIRST n closed trades in chronological order: rows sorted by (close time, open time,
    trade id), the first n kept. ``n=None``: the rows as stored (the full history, as T3)."""
    if n is None:
        return list(rows)
    ordered = sorted(
        rows, key=lambda t: (int(t["close_minute"]), int(t["open_minute"]), str(t["trade_id"]))
    )
    return ordered[:n]


def init_engine(private: str, split: str) -> None:
    """Prices of one split (validation from the existing e3a3 cache, read only; test4 from the T4
    cache), the calendar and score_v3; the served models load lazily (report_v3.models())."""
    from app.trader.engine.config import load_engine_config
    from app.trader.ledger.config import load_config
    from app.trader.news import load_calendar
    from tools.trader_synth import calibrate_detectors as cd
    from tools.trader_synth.prices import cache_splits, load_split

    if split not in ("validation", SPLIT):
        raise PermissionError(f"the T4 engine run does not read the {split!r} split")
    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    market = load_config().market
    if split == SPLIT:
        prereg = generator_prereg(load_prereg())
        dates = {SPLIT: bd.split_dates(prereg)[SPLIT]}
        paths = cache_splits(Path(private), market, dates, cache_dir(Path(private)))
    else:
        dates = e3a3_dates()
        paths = cache_splits(Path(private), market, dates, Path(private) / "synthetic" / "cache")
    CTX.update(
        gcfg=gcfg,
        prices=load_split(paths[split], market, split, *dates[split]),
        calendar=load_calendar(),
        v3=load_engine_config(cd.SCORE_V3_PATH),
    )


def served_chain(history) -> dict:
    """One history through the frozen served pipeline's public functions (read only): evaluate
    (score_v3), Layer A, classify (calibration, floor, unclear rule), the price guard, Layer B and
    the final score, as report_v3.v3_sections uses them (no band)."""
    from app.trader import price_guard
    from app.trader.classifier import CLASSES, input_row
    from app.trader.engine import evaluate
    from app.trader.engine.report_v3 import models
    from app.trader.engine.score import rule_score
    from app.trader.final_score import combine, feature_values

    classifier, layer_b = models()
    v3 = CTX["v3"]
    n = len(history.trades)
    ev = evaluate(history, CTX["prices"], CTX["calendar"], v3)
    score = rule_score(ev.features, ev.detectors, n, v3.score, v3.minimum)
    features = feature_values(ev.features)
    cls = classifier.classify(features, n)
    guard_ = price_guard.check(ev)
    p_good = None if guard_.withheld or n < 10 else layer_b.p_good(features)
    final = combine(score.total, None if p_good is None else 100.0 * p_good)
    probs = cls.get("probabilities")
    return {
        "trades": n,
        "status": cls["status"],
        "unclear": cls.get("unclear"),
        "top_class": cls.get("top_class"),
        "label": cls.get("label"),
        "probs": None if probs is None else [probs[c] for c in CLASSES],
        "withheld": bool(guard_.withheld),
        "p_good": p_good,
        "score_a": score.total,
        "final": final,
        "x": input_row(features).tolist(),
    }


def engine_job(job: tuple) -> dict:
    """One trader at every level: N of n_values with at least N history trades, and full."""
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows, n_values = job
    out = {"trader_id": trader_id, "rows": len(rows), "levels": {}}
    for n in [None, *n_values]:
        if n is not None and len(rows) < n:
            continue
        kept = truncate(rows, n)
        history = history_from_trades(kept, balance, CTX["prices"], CTX["gcfg"])
        if n is not None and len(history.trades) != n:
            raise AssertionError(f"truncated history holds {len(history.trades)} trades, not {n}")
        r = served_chain(history)
        if n is not None:
            r.pop("x")
        out["levels"]["full" if n is None else str(n)] = r
    return out


def run_engine(
    private: Path,
    split: str,
    traders: pd.DataFrame,
    trades: pd.DataFrame,
    n_values,
    processes: int = 12,
    log=print,
) -> list[dict]:
    """Every trader of ``split`` at every level, in the trader table's order. For test4 the
    tables must come after the opening log entry (open_test4)."""
    if split == SPLIT and not openings():
        raise PermissionError("test4 is read only through open_test4")
    jobs = [(*j, list(n_values)) for j in t3.jobs_from(traders, trades)]
    rows, started = [], time.time()
    with Pool(processes, initializer=init_engine, initargs=(str(private), split)) as pool:
        for k, r in enumerate(pool.imap_unordered(engine_job, jobs, chunksize=2), 1):
            rows.append(r)
            if k % 400 == 0 or k == len(jobs):
                log(f"{split}: {k}/{len(jobs)} traders, {(time.time() - started) / 60:.1f} min")
    by = {r["trader_id"]: r for r in rows}
    return [by[t] for t in traders.trader_id]


# --- the three steps ------------------------------------------------------------------------------


def train_and_select(private: Path, log=print) -> dict:
    """Experiment A before the opening: shared data (hash-checked), the MLP grid on validation,
    seed stability, calibration on the hold-out, the three T3 comparators (each proved against its
    saved original), validation metrics and timings; models saved with their SHA-256 to the work
    folder; validation aggregates to T4_validation.json."""
    from tools.trader_synth import t4_support as U4

    t4 = load_prereg()
    data = U4.shared_data(private, t4)
    out = U4.train_all(data, t4, work_dir(private) / "models", log=log)
    out.update(
        step="T4",
        preregistration=t4["preregistration"]["id"],
        preregistration_sha256=PREREG_T4_SHA256,
        preregistration_commit=PREREG_T4_COMMIT,
    )
    VALIDATION_PATH.write_text(
        json.dumps(out, indent=1, default=U4.jsonable) + "\n", encoding="utf-8", newline="\n"
    )
    return out


def evaluate_split(
    private: Path,
    split: str,
    traders: pd.DataFrame,
    trades: pd.DataFrame,
    t4: dict,
    models: dict,
    processes: int,
    log=print,
) -> tuple[dict, pd.DataFrame]:
    """Experiments A and B on one split (validation in the dry run, test4 once)."""
    from tools.trader_synth import t4_support as U4

    n_values = t4["experiment_b"]["n_values"]
    started = time.time()
    records = run_engine(private, split, traders, trades, n_values, processes, log)
    engine_minutes = (time.time() - started) / 60
    if split == "validation":  # kept for the dry run's checks; never for test4
        import pickle

        work_dir(private).mkdir(parents=True, exist_ok=True)
        (work_dir(private) / "dry_run_records.pkl").write_bytes(pickle.dumps(records))
    res, pred = U4.evaluate_records(records, traders, models, t4)
    res["engine_run_minutes"] = round(engine_minutes, 2)
    return res, pred


def dry_run(private: Path, processes: int = 12, log=print) -> dict:
    """The whole evaluation path on the VALIDATION split, written to the work folder's dry-run file
    (never to the results file): generation wrapper proof, engine run at every level, the
    validation inputs rebuilt and checked against the shared matrix hash, metrics, bootstraps and
    the JSON writing."""
    from tools.trader_synth import classifier as tc
    from tools.trader_synth import t4_support as U4

    t4 = load_prereg()
    log("generation wrapper proof on the e3a3 validation split ...")
    gen = generation_proof(private, processes)
    if not all(v for k, v in gen.items() if isinstance(v, bool)):
        raise AssertionError(f"generation wrapper proof failed: {gen}")
    models = U4.load_models(
        work_dir(private) / "models", json.loads(VALIDATION_PATH.read_text(encoding="utf-8"))
    )
    folder = tc.dataset_dir(private)
    traders = tc.read_table(folder, "validation", "traders")
    trades = tc.read_table(folder, "validation", "trades")
    res, _ = evaluate_split(private, "validation", traders, trades, t4, models, processes, log)
    if res["inputs_sha256"] != t4["shared_data"]["validation_X_sha256"]:
        raise AssertionError("the rebuilt validation inputs differ from the shared matrix")
    res = {"step": "T4 dry run (validation split, not a result)", "generation_proof": gen, **res}
    path = work_dir(private) / "dry_run.json"
    path.write_text(json.dumps(res, indent=1, default=U4.jsonable), encoding="utf-8")
    json.loads(path.read_text(encoding="utf-8"))
    return res


def open_test4(private: Path, commit: str, processes: int = 12, log=print) -> dict:
    """THE ONLY READER OF TEST4, used once. Guard, pre-registration and model hashes first; then
    generation, its checks, the opening log, and every test4 result of experiments A and B."""
    from tools.trader_synth import t4_support as U4

    guard()
    t4 = load_prereg()
    saved = json.loads(VALIDATION_PATH.read_text(encoding="utf-8"))
    if saved.get("preregistration_sha256") != PREREG_T4_SHA256:
        raise SystemExit("T4_validation.json was not written under this pre-registration")
    models = U4.load_models(work_dir(private) / "models", saved)  # checks every model's SHA-256
    U4.shared_data(private, t4)  # checks every shared matrix hash
    coverage = price_coverage(private, t4)
    if not coverage["ok"]:
        raise SystemExit(f"price coverage guard failed: {coverage}")
    log("generating test4 ...")
    manifest = generate(private, processes)
    chk = checks(private)
    if not chk["all_ok"]:
        raise SystemExit(f"test4 checks failed (not opened): {chk}")
    guard()
    record = {
        "opened_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": commit,
        "preregistration": t4["preregistration"]["id"],
        "preregistration_sha256": PREREG_T4_SHA256,
        "dataset_id": dataset_id(),
        "models_sha256": saved["models_sha256"],
        "shared_data_sha256": saved["shared_data"]["sha256"],
    }
    OPENING_LOG.parent.mkdir(parents=True, exist_ok=True)
    with OPENING_LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record) + "\n")
    log(f"test4 opened at {record['opened_utc']}")
    traders, trades = read_test4(private)
    res, pred = evaluate_split(private, SPLIT, traders, trades, t4, models, processes, log)
    pred_folder = dataset_dir(private) / "evaluation"
    pred_folder.mkdir(exist_ok=True)
    pred.to_parquet(pred_folder / "t4_predictions.parquet", index=False)
    results = {
        "step": "T4",
        "preregistration": t4["preregistration"]["id"],
        "preregistration_sha256": PREREG_T4_SHA256,
        "preregistration_commit": PREREG_T4_COMMIT,
        "statement": t4["preregistration"]["statement"],
        "dataset_id": dataset_id(),
        "opened_utc": record["opened_utc"],
        "opening_commit": commit,
        "finished_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "decisions_changed": False,
        "price_coverage": coverage,
        "checks": chk,
        "generation": {k: manifest[k] for k in ("candidates", "counts", "wall_seconds")},
        **res,
    }
    RESULTS_PATH.write_text(
        json.dumps(results, indent=1, default=U4.jsonable) + "\n", encoding="utf-8", newline="\n"
    )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["train", "dry-run", "open"])
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    load_prereg()
    private = bd.private_dir()
    if args.command == "train":
        out = train_and_select(private)
        print(
            json.dumps(
                {"selected": out["mlp"]["selected"], "models_sha256": out["models_sha256"]},
                indent=1,
            )
        )
    elif args.command == "dry-run":
        res = dry_run(private, args.processes)
        print(
            json.dumps(
                {
                    "generation_proof": res["generation_proof"],
                    "inputs_sha256": res["inputs_sha256"],
                    "proofs": res["proofs"],
                },
                indent=1,
            )
        )
    else:
        from tools.trader_synth.e8 import commit

        res = open_test4(private, commit(), args.processes)
        print(
            json.dumps(
                {
                    "opened_utc": res["opened_utc"],
                    "dataset_id": res["dataset_id"],
                    "traders": res["traders"],
                },
                indent=1,
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
