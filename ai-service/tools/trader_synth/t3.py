"""Step T3: one notebook per model or method, with a third test set (preregistration
T3-comparisons-v1).

    python -m tools.trader_synth.t3 generate [--processes N]   # the third test set, once
    python -m tools.trader_synth.t3 check                      # the dataset checks (counts only)

Everything else runs in notebook comparisons/01_third_test_evaluation.ipynb through the
functions below. New code for this step only: no existing module, loader or file changes.

Generation reuses the committed generator pipeline unchanged (build_dataset.run_candidate,
run_one, quota.select, generator v1.3) with one new split, "test3" (2024-07-01 to 2025-06-30,
seed 20261226), its own price cache (synthetic/cache_t3/) and its own dataset folder: no existing
cache, dataset or file under app/ is written. The original test split and the fresh test are
never read.

``open_test3`` is the only reader of the third test set for evaluation: it writes the opening
log (UTC) before returning any data and refuses if the log already holds an entry.

Nothing prints a trade, a price, an account detail or a file's contents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import UTC, date, datetime
from multiprocessing import Pool
from pathlib import Path

import pandas as pd

from tools.trader_synth import build_dataset as bd
from tools.trader_synth import quota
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
PREREG_T3_PATH = CONFIG_DIR / "preregistration_T3.toml"
PREREG_T3_SHA256 = "69c7f29c5099b198c8203463ea61bf05bb5f8c190ff27b1b50edbc19da8169c6"
PREREG_T3_COMMIT = "59228d3"
PREREG_E3A3_SHA256 = "91976a40ed327c0e1d10ee2b32baf49cbb9d64e50481607278e693742f4ad137"
GENERATOR_V13_SHA256 = "1d58b2176ec471b6d27f8c927dcfc904ba6601408c0d1e628724ac18ff576c57"
E3A3_ID = "e3a3-b39bbd64962b"
Q2B_ID = "q2b-3fd556d23a7b"
E4D_ID = "e4d-4df167cf6716"
SPLIT = "test3"
EXPERIMENTAL_T3 = ROOT / "tools" / "trader_synth" / "experimental" / "t3"
OPENING_LOG = EXPERIMENTAL_T3 / "test3_opening.log"
EXPERIMENTAL_Q2 = ROOT / "tools" / "trader_synth" / "experimental" / "q2"
FRESH_OPENING_LOG = EXPERIMENTAL_Q2 / "fresh_test_opening.log"
RESULTS_PATH = ROOT / "docs" / "trader" / "results" / "T3_comparisons.json"
MIN_TRADES = 10


class Test3Opened(PermissionError):
    """The third test set is opened once."""


# --- pre-registrations ---------------------------------------------------------------------------


def load_prereg() -> dict:
    data, sha = load_toml(PREREG_T3_PATH)
    if sha != PREREG_T3_SHA256:
        raise SystemExit(f"preregistration_T3.toml changed: {sha} is not the registered hash.")
    return data


def generator_prereg(t3: dict) -> dict:
    """E3a3's pre-registration with only the split replaced: "train" kept for the regime
    thresholds (never generated), "test3" added with its period, seed and counts."""
    e3a3, sha = load_toml(PREREG_E3A3_PATH)
    if sha != PREREG_E3A3_SHA256:
        raise SystemExit("preregistration_E3a3.toml changed")
    s, c = t3["split"], t3["counts"]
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
    return bd.dataset_id(GENERATOR_V13_SHA256, PREREG_T3_SHA256, "t3-")


def dataset_dir(private: Path) -> Path:
    ds = dataset_id()
    if not ds.startswith("t3-"):
        raise SystemExit("refusing to write outside a t3 dataset")
    return private / "synthetic" / ds


def cache_dir(private: Path) -> Path:
    return private / "synthetic" / "cache_t3"


def split_period(prereg: dict, name: str) -> tuple[date, date]:
    return bd.split_dates(prereg)[name]


# --- generation ----------------------------------------------------------------------------------


def init_worker(private: str, thresholds: dict, trailing: dict) -> None:
    """build_dataset.init_worker for the test3 split only, from the T3 price cache."""
    from app.trader.engine.config import load_engine_config
    from app.trader.ledger.config import load_config
    from app.trader.news import load_calendar
    from tools.trader_synth.prices import cache_splits, load_split

    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    prereg = generator_prereg(load_prereg())
    market_cfg = load_config().market
    engine = load_engine_config(bd.SCORE_CONFIG_PATH)
    calendar = load_calendar()
    news = bd.counted_news(calendar, engine.features)
    folder = cache_dir(Path(private))
    paths = cache_splits(Path(private), market_cfg, bd.split_dates(prereg), folder)
    start, end = split_period(prereg, SPLIT)
    markets, reference = {}, {}
    ref_spread = engine.features["reference_spread"]
    for override, store in ((None, markets), (ref_spread, reference)):
        prices = load_split(paths[SPLIT], market_cfg, SPLIT, start, end, override)
        days, logc = Regimes.daily(prices)
        regimes = Regimes(days, logc, thresholds["t_low"], thresholds["t_high"],
                          thresholds["v_mid"])  # fmt: skip
        tdays, tlogc = Trailing.daily(prices)
        trail = Trailing(tdays, tlogc, trailing["window_trading_days"], trailing["t_low"],
                         trailing["t_high"], trailing["v_mid"])  # fmt: skip
        store[SPLIT] = Market(prices, engine.features["sessions"], news, regimes, trail)
    bd.CTX.update(gcfg=gcfg, prereg=prereg, engine=engine, calendar=calendar, markets=markets,
                  reference=reference)  # fmt: skip


def training_thresholds(private: Path, prereg: dict) -> tuple[dict, dict]:
    from app.trader.ledger.config import load_config
    from tools.trader_synth.generator import regime_thresholds, trailing_thresholds
    from tools.trader_synth.prices import cache_splits, load_split

    market_cfg = load_config().market
    paths = cache_splits(private, market_cfg, bd.split_dates(prereg), cache_dir(private))
    start, end = split_period(prereg, "train")
    train = load_split(paths["train"], market_cfg, "train", start, end)
    window = int(prereg["regime"]["window_trading_days"])
    return regime_thresholds(train), trailing_thresholds(train, window)


def _pool(fn, specs, args, processes: int, progress: bd.Progress) -> list[dict]:
    out = []
    with Pool(processes, initializer=init_worker, initargs=args) as pool:
        for r in pool.imap(fn, specs, chunksize=4):
            out.append(r)
            progress.tick()
    return out


def generate(private: Path, processes: int) -> dict:
    t3 = load_prereg()
    gcfg, gen_sha = load_toml(GENERATOR_V13_PATH)
    if gen_sha != GENERATOR_V13_SHA256:
        raise SystemExit("generator_v1_3.toml changed")
    prereg = generator_prereg(t3)
    e3a3_manifest = json.loads((bd.REPO_DATASETS / E3A3_ID / "manifest.json")
                               .read_text(encoding="utf-8"))  # fmt: skip
    thresholds, trailing = training_thresholds(private, prereg)
    if trailing != e3a3_manifest["regime_thresholds"]:
        raise SystemExit("the training regime thresholds differ from the E3a3 manifest's; stop")
    ds = dataset_id()
    out = dataset_dir(private)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "progress.log"
    args = (str(private), thresholds, trailing)
    started = time.perf_counter()
    specs = plan_candidates(prereg, SPLIT)
    cands = _pool(bd.run_candidate, specs, args, processes,
                  bd.Progress(log, SPLIT, "candidates", len(specs)))  # fmt: skip
    planned = plan_split(prereg, SPLIT)
    need = {group_of(s): 0 for s in planned}
    for s in planned:
        need[group_of(s)] += 1
    kept = set(quota.select([c["view"] for c in cands], need))
    rows = [{**c["view"], "kind": c["kind"], "planned": c["planned"],
             "selected": c["view"]["candidate"] in kept} for c in cands]  # fmt: skip
    name = f"{SPLIT}_candidates.parquet"
    files = {name: bd.write_parquet(rows, out / name)}
    specs = [s for s in specs if s.index in kept]
    results = _pool(bd.run_one, specs, args, processes,
                    bd.Progress(log, SPLIT, "evaluate", len(specs)))  # fmt: skip
    traders = [r["trader"] for r in results]
    tables = {f"{SPLIT}_traders.parquet": traders,
              f"{SPLIT}_features.parquet": [r["features"] for r in results],
              f"{SPLIT}_trades.parquet": [t for r in results for t in r["trades"]]}  # fmt: skip
    for name, rows_ in tables.items():
        files[name] = bd.write_parquet(rows_, out / name)
    manifest = {
        "dataset_id": ds,
        "generator": "tools/trader_synth/config/" + GENERATOR_V13_PATH.name,
        "generator_version": gcfg["generator"]["version"],
        "generator_sha256": gen_sha,
        "preregistration": "tools/trader_synth/config/" + PREREG_T3_PATH.name,
        "preregistration_sha256": PREREG_T3_SHA256,
        "pipeline_preregistration_sha256": PREREG_E3A3_SHA256,
        "score_config_sha256": bd.load_engine_config(bd.SCORE_CONFIG_PATH).sha256,
        "seeds": {SPLIT: int(t3["split"]["seed"])},
        "period": {SPLIT: [t3["split"]["start"], t3["split"]["end"]]},
        "regime_thresholds": trailing,
        "candidates": {SPLIT: {"candidates": len(cands), "kept": len(specs)}},
        "counts": {SPLIT: {"traders": len(traders),
                           "pure": sum(t["kind"] == "pure" for t in traders),
                           "blend": sum(t["kind"] == "blend" for t in traders),
                           "history_trades": len(tables[f"{SPLIT}_trades.parquet"])}},
        "files": files,
        "processes": processes,
        "wall_seconds": round(time.perf_counter() - started, 1),
    }  # fmt: skip
    text = json.dumps(manifest, indent=2, default=str)
    (out / "manifest.json").write_text(text, encoding="utf-8")
    repo = bd.REPO_DATASETS / ds
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "manifest.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    return manifest


# --- the dataset checks --------------------------------------------------------------------------


def _ids(path: Path) -> set[str]:
    return set(pd.read_parquet(path, columns=["trader_id"]).trader_id) if path.exists() else set()


def earlier_ids(private: Path) -> dict[str, int]:
    """Trader ids of every earlier dataset (the id column only; nothing else is read). e3a3 goes
    through the normal loader, which refuses its test split; that split's ids follow the rule
    "test-<index>", which no "test3-" id matches."""
    from tools.trader_synth import classifier as tc

    syn = private / "synthetic"
    out: dict[str, set[str]] = {}
    for ds in ("e3a-22100375c9d9", "e3a2-ff9044b95252"):
        out[ds] = _ids(syn / ds / "train_traders.parquet") | _ids(
            syn / ds / "validation_traders.parquet"
        )
    out[E3A3_ID] = set()
    for split in ("train", "validation"):
        out[E3A3_ID] |= set(tc.read_table(tc.dataset_dir(private), split, "traders").trader_id)
    e4d = json.loads((bd.REPO_DATASETS / E4D_ID / "manifest.json").read_text(encoding="utf-8"))
    out[E4D_ID] = {r["trader_id"] for r in e4d["seeds"]}
    out[Q2B_ID] = _ids(syn / Q2B_ID / "fresh_traders.parquet")
    return out


def earlier_seeds() -> dict[str, set[int]]:
    """Split seeds of every committed dataset manifest ("datasets"), and every other seed-like
    integer of the earlier pre-registration files ("other_settings": e.g. a permutation seed)."""
    import re

    datasets: set[int] = set()
    for m in bd.REPO_DATASETS.glob("*/manifest.json"):
        if m.parent.name.startswith("t3-"):
            continue
        data = json.loads(m.read_text(encoding="utf-8"))
        s = data.get("seeds")
        if isinstance(s, dict):
            datasets |= {int(v) for v in s.values()}
        elif isinstance(s, list):
            datasets |= {int(r["seed"]) for r in s}
    other: set[int] = set()
    for p in CONFIG_DIR.glob("preregistration_*.toml"):
        if p.name != PREREG_T3_PATH.name:
            other |= {int(v) for v in re.findall(r"seed\w*\s*=\s*(\d+)", p.read_text("utf-8"))}
    return {"datasets": datasets, "other_settings": other - datasets}


def read_test3(private: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    folder = dataset_dir(private)
    return (pd.read_parquet(folder / f"{SPLIT}_traders.parquet"),
            pd.read_parquet(folder / f"{SPLIT}_trades.parquet"))  # fmt: skip


def checks(private: Path) -> dict:
    """No id or seed shared with an earlier dataset; every history trade and every future window
    inside the period; counts as pre-registered; the stored files match the manifest. Counts and
    dates only: no label, no feature, no model."""
    t3 = load_prereg()
    folder = dataset_dir(private)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    files_ok = all(hashlib.sha256((folder / n).read_bytes()).hexdigest() == h
                   for n, h in manifest["files"].items())  # fmt: skip
    traders, trades = read_test3(private)
    ids = set(traders.trader_id)
    shared = {ds: len(ids & old) for ds, old in earlier_ids(private).items()}
    start = pd.Timestamp(t3["split"]["start"])
    end_excl = pd.Timestamp(t3["split"]["end"]) + pd.Timedelta(days=1)
    times = [pd.to_datetime(trades[c].astype("int64"), unit="m").rename(c)
             for c in ("open_minute", "close_minute")]  # fmt: skip
    c = t3["counts"]
    pure = traders[traders.kind == "pure"]
    blend = traders[traders.kind == "blend"]
    per_arch = pure["first"].value_counts().to_dict()
    per_pair = blend.groupby(["first", "second"]).size()
    seed = int(t3["split"]["seed"])
    seeds = earlier_seeds()
    return {
        "dataset_id": manifest["dataset_id"],
        "files_match_manifest": files_ok,
        "traders": int(len(traders)),
        "history_trades": int(len(trades)),
        "ids_all_test3": bool(traders.trader_id.str.startswith(f"{SPLIT}-").all()),
        "ids_unique": bool(traders.trader_id.is_unique),
        "ids_shared_with_earlier": shared,
        "seed": seed,
        "seed_used_by_an_earlier_dataset": seed in seeds["datasets"],
        "seed_value_in_other_earlier_settings": seed in seeds["other_settings"],
        "trades_inside_period": bool(all(((t >= start) & (t < end_excl)).all() for t in times)),
        "first_trade_day": str(min(t.min() for t in times).date()),
        "last_trade_day": str(max(t.max() for t in times).date()),
        "history_start_min": str(pd.to_datetime(traders.history_start).min().date()),
        "history_end_max": str(pd.to_datetime(traders.history_end).max().date()),
        "future_end_max": str(pd.to_datetime(traders.future_end).max().date()),
        "future_inside_period": bool((pd.to_datetime(traders.future_end) <= end_excl).all()),
        "pure": int(len(pure)),
        "blends": int(len(blend)),
        "pure_per_archetype": {k: int(v) for k, v in sorted(per_arch.items())},
        "pure_per_archetype_ok": bool(len(per_arch) == 8 and set(per_arch.values())
                                      == {int(c["pure_per_archetype"])}),
        "pairs": int(len(per_pair)),
        "blends_per_pair_ok": bool(len(per_pair) == 28 and set(per_pair.tolist())
                                   == {int(c["blends_per_pair"])}),
        "counts_ok": bool(len(pure) == c["pure"] and len(blend) == c["blends"]
                          and len(traders) == c["total"]),
    }  # fmt: skip


# --- the opening log and the reader --------------------------------------------------------------


def _entries(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def openings() -> int:
    """Entries in the third test's opening log."""
    return _entries(OPENING_LOG)


def fresh_openings() -> int:
    return _entries(FRESH_OPENING_LOG)


def final_test_openings(private: Path) -> int:
    return _entries(private / "results" / "E8a" / "openings.jsonl")


def open_test3(private: Path, commit: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The only reader of the third test set for evaluation, used by notebook comparisons/01:
    the opening is written to the log (UTC) BEFORE any data is returned; a second opening is
    refused."""
    if openings():
        raise Test3Opened("the third test set has already been opened (see test3_opening.log)")
    record = {"opened_utc": datetime.now(UTC).isoformat(timespec="seconds"), "commit": commit,
              "preregistration": "T3-comparisons-v1", "preregistration_sha256": PREREG_T3_SHA256,
              "dataset_id": dataset_id()}  # fmt: skip
    OPENING_LOG.parent.mkdir(parents=True, exist_ok=True)
    with OPENING_LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record) + "\n")
    return read_test3(private)


# --- the engine run (validation for the proofs, test3 once) --------------------------------------

CTX: dict = {}


def init_engine(private: str, split: str, variants: dict) -> None:
    """Prices of one split (validation from the existing e3a3 cache, read only; test3 from the T3
    cache), the calendar, score_v2 / score_v3 and the detector candidates of both variants."""
    from app.trader.engine.config import load_engine_config
    from app.trader.ledger.config import load_config
    from app.trader.news import load_calendar
    from tools.trader_synth import calibrate_detectors as cd
    from tools.trader_synth.prices import cache_splits, load_split

    if split not in ("validation", SPLIT):
        raise PermissionError(f"the T3 engine run does not read the {split!r} split")
    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    market = load_config().market
    if split == SPLIT:
        prereg = generator_prereg(load_prereg())
        paths = cache_splits(Path(private), market, bd.split_dates(prereg),
                             cache_dir(Path(private)))  # fmt: skip
        start, end = split_period(prereg, SPLIT)
    else:
        e3a3, _ = load_toml(PREREG_E3A3_PATH)
        dates = {k: v for k, v in bd.split_dates(e3a3).items() if k in ("train", "validation")}
        paths = cache_splits(Path(private), market, dates, Path(private) / "synthetic" / "cache")
        start, end = dates[split]
    v2 = load_engine_config(cd.SCORE_V2_PATH)
    CTX.update(gcfg=gcfg, prices=load_split(paths[split], market, split, start, end),
               calendar=load_calendar(), v3=load_engine_config(cd.SCORE_V3_PATH),
               base=cd.base_settings(v2.detectors, cd.load_prereg()),
               variants=variants)  # fmt: skip


def engine_job(job: tuple) -> dict:
    """One trader: the score_v3 row exactly as calibrate_detectors.run_trader (v3 mode) writes it
    (features, detectors, Layer A), the price guard, and the flags of every detector under each
    variant's settings on the same derived history."""
    from app.trader import price_guard
    from app.trader.engine import evaluate
    from app.trader.engine.score import rule_score
    from tools.trader_synth import calibrate_detectors as cd
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows = job
    ctx, v3 = CTX, CTX["v3"]
    history = history_from_trades(rows, balance, ctx["prices"], ctx["gcfg"])
    n = len(history.trades)
    ev = evaluate(history, ctx["prices"], ctx["calendar"], v3)
    score = rule_score(ev.features, ev.detectors, n, v3.score, v3.minimum)
    out = {"trader_id": trader_id, "trades": n}
    for name, d in ev.detectors.items():
        out[f"d_{name}_flag"] = d.flag
        out[f"d_{name}_strength"] = d.strength
        out[f"d_{name}_episodes"] = d.episodes
    for name, f in ev.features.items():
        value = f.value
        out[f"f_{name}"] = value if isinstance(value, str) or value is None else float(value)
    out.update(
        rule_status=score.status,
        rule_total=score.total,
        rule_before_caps=score.total_before_caps,
        cap_martingale=any(c["id"] == "martingale" for c in score.caps_applied),
        cap_martingale_binding=any(
            c["id"] == "martingale" and c["binding"] for c in score.caps_applied
        ),
        cap_no_stop=any(c["id"] == "no_stop_majority" for c in score.caps_applied),
        cap_no_stop_binding=any(
            c["id"] == "no_stop_majority" and c["binding"] for c in score.caps_applied
        ),
    )
    guard = price_guard.check(ev)
    out["guard_coverage"] = guard.coverage
    out["guard_withheld"] = bool(guard.withheld)
    base = ctx["base"]
    for variant, settings in ctx["variants"].items():
        for name, values in settings.items():
            flag = False
            if n >= base["min_trades"]:
                flag = bool(cd.FUNCTIONS[name](ev.derived, {**base, **values}).flag)
            out[f"{variant}_{name}"] = flag
    return out


def jobs_from(traders: pd.DataFrame, trades: pd.DataFrame) -> list[tuple]:
    by = {k: g.drop(columns="trader_id").to_dict("records")
          for k, g in trades.groupby("trader_id", sort=False)}  # fmt: skip
    jobs = [(r.trader_id, float(r.account_size), by.get(r.trader_id, []))
            for r in traders.itertuples()]  # fmt: skip
    jobs.sort(key=lambda j: -len(j[2]))  # long histories first: better load balance
    return jobs


def run_engine(private: Path, split: str, traders: pd.DataFrame, trades: pd.DataFrame,
               variants: dict, processes: int = 12, log=print) -> pd.DataFrame:  # fmt: skip
    """The engine run of every trader of ``split``, in the trader table's order. For test3 the
    tables must come from ``open_test3``."""
    if split == SPLIT and not openings():
        raise PermissionError("open the third test set with open_test3 first")
    jobs = jobs_from(traders, trades)
    rows, started = [], time.time()
    with Pool(processes, initializer=init_engine, initargs=(str(private), split, variants)) as pool:
        for k, r in enumerate(pool.imap_unordered(engine_job, jobs, chunksize=2), 1):
            rows.append(r)
            if k % 400 == 0 or k == len(jobs):
                log(f"{split}: {k}/{len(jobs)} traders, {(time.time() - started) / 60:.1f} min")
    return pd.DataFrame(rows).set_index("trader_id").loc[traders.trader_id].reset_index()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["generate", "check"])
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    load_prereg()
    private = bd.private_dir()
    if args.command == "generate":
        m = generate(private, args.processes)
        print(json.dumps({k: m[k] for k in ("dataset_id", "counts", "candidates",
                                            "wall_seconds")}, indent=1))  # fmt: skip
    else:
        print(json.dumps(checks(private), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
