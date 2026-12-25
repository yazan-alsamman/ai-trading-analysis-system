"""Step Q2b: the fresh final check of Q2 (preregistration Q2b-fresh-test-v1).

    python -m tools.trader_synth.q2b generate [--processes N]   # the fresh dataset, once
    python -m tools.trader_synth.q2b check                      # the A2 checks (counts only)
    python -m tools.trader_synth.q2b open                       # the opening log, once

The evaluation itself runs in notebook 12_fresh_test.ipynb through ``evaluate`` below.

Generation reuses the committed generator pipeline unchanged (build_dataset.run_candidate,
run_one, quota.select, generator v1.3) with one new split, "fresh" (2025-07-01 to 2026-11-30,
seed 20261224), its own price cache (synthetic/cache_q2b/) and its own dataset folder: no existing
cache, dataset or file under app/ is written. The original test split is never read: this module
reads only the fresh dataset, the E3a3 manifest (hashes and counts) and the e3a3 trader tables of
train and validation through the normal loader, for the id check.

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

import numpy as np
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
PREREG_Q2B_PATH = CONFIG_DIR / "preregistration_Q2b.toml"
PREREG_Q2B_SHA256 = "85f2fad515a2ef699f6e718eebf626b2ae931ddb6ea609a351658027c369e67b"
PREREG_E3A3_SHA256 = "91976a40ed327c0e1d10ee2b32baf49cbb9d64e50481607278e693742f4ad137"
GENERATOR_V13_SHA256 = "1d58b2176ec471b6d27f8c927dcfc904ba6601408c0d1e628724ac18ff576c57"
E3A3_ID = "e3a3-b39bbd64962b"
SPLIT = "fresh"
EXPERIMENTAL_Q2 = ROOT / "tools" / "trader_synth" / "experimental" / "q2"
OPENING_LOG = EXPERIMENTAL_Q2 / "fresh_test_opening.log"
RESULTS_PATH = ROOT / "docs" / "trader" / "results" / "Q2b_fresh_test.json"
E8A_AGGREGATES = ROOT / "docs" / "trader" / "results" / "E8a_aggregates.json"
MIN_TRADES = 10


# --- pre-registrations ---------------------------------------------------------------------------


def load_prereg() -> dict:
    data, sha = load_toml(PREREG_Q2B_PATH)
    if sha != PREREG_Q2B_SHA256:
        raise SystemExit(f"preregistration_Q2b.toml changed: {sha} is not the registered hash.")
    return data


def generator_prereg(q2b: dict) -> dict:
    """E3a3's pre-registration with only the split replaced: "train" kept for the regime
    thresholds (never generated), "fresh" added with its period, seed and counts."""
    e3a3, sha = load_toml(PREREG_E3A3_PATH)
    if sha != PREREG_E3A3_SHA256:
        raise SystemExit("preregistration_E3a3.toml changed")
    s, c = q2b["split"], q2b["counts"]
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
    return bd.dataset_id(GENERATOR_V13_SHA256, PREREG_Q2B_SHA256, "q2b-")


def dataset_dir(private: Path) -> Path:
    ds = dataset_id()
    if ds.startswith("e3a3"):
        raise SystemExit("refusing to write into an e3a3 dataset")
    return private / "synthetic" / ds


def cache_dir(private: Path) -> Path:
    return private / "synthetic" / "cache_q2b"


def split_period(prereg: dict, name: str) -> tuple[date, date]:
    return bd.split_dates(prereg)[name]


# --- generation ----------------------------------------------------------------------------------


def init_worker(private: str, thresholds: dict, trailing: dict) -> None:
    """build_dataset.init_worker for the fresh split only, from the Q2b price cache."""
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
    q2b = load_prereg()
    gcfg, gen_sha = load_toml(GENERATOR_V13_PATH)
    if gen_sha != GENERATOR_V13_SHA256:
        raise SystemExit("generator_v1_3.toml changed")
    prereg = generator_prereg(q2b)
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
        "preregistration": "tools/trader_synth/config/" + PREREG_Q2B_PATH.name,
        "preregistration_sha256": PREREG_Q2B_SHA256,
        "pipeline_preregistration_sha256": PREREG_E3A3_SHA256,
        "score_config_sha256": bd.load_engine_config(bd.SCORE_CONFIG_PATH).sha256,
        "seeds": {SPLIT: int(q2b["split"]["seed"])},
        "period": {SPLIT: [q2b["split"]["start"], q2b["split"]["end"]]},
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


# --- the A2 checks -------------------------------------------------------------------------------


def read_fresh(private: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    folder = dataset_dir(private)
    return (pd.read_parquet(folder / f"{SPLIT}_traders.parquet"),
            pd.read_parquet(folder / f"{SPLIT}_trades.parquet"))  # fmt: skip


def checks(private: Path) -> dict:
    """No id or seed shared with e3a3; every history trade and every future window inside the
    period; counts as pre-registered; the stored files match the manifest."""
    from tools.trader_synth import classifier as tc

    q2b = load_prereg()
    folder = dataset_dir(private)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    files_ok = all(hashlib.sha256((folder / n).read_bytes()).hexdigest() == h
                   for n, h in manifest["files"].items())  # fmt: skip
    traders, trades = read_fresh(private)
    e3a3_dir = tc.dataset_dir(private)
    old_ids: set[str] = set()
    for split in ("train", "validation"):  # the loader refuses the test split
        old_ids |= set(tc.read_table(e3a3_dir, split, "traders").trader_id)
    # e3a3 test ids follow the same rule "test-<index>"; none starts with "fresh-"
    e3a3_manifest = json.loads((bd.REPO_DATASETS / E3A3_ID / "manifest.json")
                               .read_text(encoding="utf-8"))  # fmt: skip
    start = pd.Timestamp(q2b["split"]["start"])
    end_excl = pd.Timestamp(q2b["split"]["end"]) + pd.Timedelta(days=1)
    times = [pd.to_datetime(trades[c].astype("int64"), unit="m").rename(c)
             for c in ("open_minute", "close_minute")]  # fmt: skip
    c = q2b["counts"]
    pure = traders[traders.kind == "pure"]
    blend = traders[traders.kind == "blend"]
    per_arch = pure["first"].value_counts().to_dict()
    per_pair = blend.groupby(["first", "second"]).size()
    return {
        "dataset_id": manifest["dataset_id"],
        "files_match_manifest": files_ok,
        "traders": int(len(traders)),
        "history_trades": int(len(trades)),
        "ids_all_fresh": bool(traders.trader_id.str.startswith(f"{SPLIT}-").all()),
        "ids_shared_with_e3a3_train_validation": int(len(set(traders.trader_id) & old_ids)),
        "ids_unique": bool(traders.trader_id.is_unique),
        "seed": int(q2b["split"]["seed"]),
        "seed_in_e3a3": int(q2b["split"]["seed"]) in set(e3a3_manifest["seeds"].values()),
        "trade_time_columns": [t.name for t in times],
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


# --- the opening log -----------------------------------------------------------------------------


def write_opening(commit: str) -> dict:
    """The fresh test's opening, written once (a second opening is refused)."""
    if OPENING_LOG.exists() and OPENING_LOG.read_text(encoding="utf-8").strip():
        raise SystemExit("the fresh test has already been opened")
    record = {"opened_utc": datetime.now(UTC).isoformat(timespec="seconds"), "commit": commit,
              "preregistration": "Q2b-fresh-test-v1",
              "preregistration_sha256": PREREG_Q2B_SHA256, "dataset_id": dataset_id()}  # fmt: skip
    OPENING_LOG.parent.mkdir(parents=True, exist_ok=True)
    with OPENING_LOG.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record) + "\n")
    return record


def opened() -> bool:
    return OPENING_LOG.exists() and len(OPENING_LOG.read_text(encoding="utf-8").splitlines()) == 1


# --- evaluation ----------------------------------------------------------------------------------

CTX: dict = {}


def candidate_calibrator() -> dict:
    manifest = json.loads((EXPERIMENTAL_Q2 / "manifest.json").read_text(encoding="utf-8"))
    name = next(iter(manifest["files"]))
    raw = (EXPERIMENTAL_Q2 / name).read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["files"][name] or \
            manifest["candidate"] != "none":  # fmt: skip
        raise SystemExit("the Q2a candidate calibrator does not match its manifest")
    cal = json.loads(raw)
    if cal["method"] != "none":
        raise SystemExit("unexpected candidate method")
    return cal


def init_eval(private: str) -> None:
    from app.trader.classifier import TraderClassifier
    from app.trader.engine.config import CONFIG_DIR as ENGINE_CONFIG_DIR
    from app.trader.engine.config import load_engine_config
    from app.trader.final_score import LayerB
    from app.trader.ledger.config import load_config
    from app.trader.news import load_calendar
    from tools.trader_synth.prices import cache_splits, load_split

    prereg = generator_prereg(load_prereg())
    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    market = load_config().market
    paths = cache_splits(Path(private), market, bd.split_dates(prereg), cache_dir(Path(private)))
    start, end = split_period(prereg, SPLIT)
    CTX.update(gcfg=gcfg, prices=load_split(paths[SPLIT], market, SPLIT, start, end),
               calendar=load_calendar(),
               engine=load_engine_config(ENGINE_CONFIG_DIR / "score_v3.toml"),
               classifier=TraderClassifier.load(), layer_b=LayerB.load(),
               candidate=candidate_calibrator())  # fmt: skip


def trader_job(job: tuple) -> dict:
    """The served chain for one fresh trader (as E8a's, with the price guard as served), plus the
    candidate's probabilities from the same features."""
    from app.trader import price_guard
    from app.trader.classifier import CLASSES, floor_probabilities, input_row
    from app.trader.engine import evaluate
    from app.trader.engine.score import rule_score
    from app.trader.final_score import combine, feature_values, grade, score_band
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows = job
    ctx, cfg = CTX, CTX["engine"]
    history = history_from_trades(rows, balance, ctx["prices"], ctx["gcfg"])
    n = len(history.trades)
    ev = evaluate(history, ctx["prices"], ctx["calendar"], cfg)
    score = rule_score(ev.features, ev.detectors, n, cfg.score, cfg.minimum)
    guard = price_guard.check(ev)
    out = {"trader_id": trader_id, "trades": n, "score_a": score.total,
           "coverage": guard.coverage, "withheld": guard.withheld}  # fmt: skip
    if n < MIN_TRADES:
        return out
    feats = feature_values(ev.features)
    clf = ctx["classifier"]
    served = clf.classify(feats, n)
    x = input_row(feats)[None, :]
    cand = floor_probabilities(clf.raw_probabilities(x))[0]  # method "none": no calibrator
    out |= {f"a_prob_{c}": served["probabilities"][c] for c in CLASSES}
    out |= {f"b_prob_{c}": float(cand[k]) for k, c in enumerate(CLASSES)}
    out["ood"] = bool(clf.out_of_distribution(x)[0])
    out["a_unclear"] = bool(served["unclear"])
    if guard.withheld:
        return out | {"p_good": None, "score_b": None, "final": None, "grade": None,
                      "band_low": None, "band_high": None, "band_reason": "withheld"}  # fmt: skip
    p_good = ctx["layer_b"].p_good(feats)
    final = combine(score.total, 100.0 * p_good)
    band = None
    if score.total is not None and n >= cfg.minimum["no_score_below"]:
        band = score_band(ev, cfg, ctx["layer_b"])
    return out | {
        "p_good": p_good, "score_b": 100.0 * p_good, "final": final, "grade": grade(final),
        "band_low": None if band is None else band.low,
        "band_high": None if band is None else band.high,
        "band_reason": None if band is None else band.reason,
    }  # fmt: skip


def evaluate(private: Path, processes: int, log=print) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Once, after the opening log: per-trader results (private) and the trader table."""
    if not opened():
        raise SystemExit("write the opening log first")
    traders, trades = read_fresh(private)
    by = {k: g.drop(columns="trader_id").to_dict("records")
          for k, g in trades.groupby("trader_id", sort=False)}  # fmt: skip
    jobs = [(r.trader_id, float(r.account_size), by.get(r.trader_id, []))
            for r in traders.itertuples()]  # fmt: skip
    jobs.sort(key=lambda j: -len(j[2]))
    rows, started = [], time.time()
    with Pool(processes, initializer=init_eval, initargs=(str(private),)) as pool:
        for k, r in enumerate(pool.imap_unordered(trader_job, jobs, chunksize=2), 1):
            rows.append(r)
            if k % 400 == 0 or k == len(jobs):
                log(f"{k}/{len(jobs)}  {(time.time() - started) / 60:.1f} min")
    df = pd.DataFrame(rows).set_index("trader_id").loc[traders.trader_id].reset_index()
    out = dataset_dir(private) / "evaluation"
    out.mkdir(exist_ok=True)
    df.to_parquet(out / "fresh_results.parquet", index=False)
    timing = {"evaluated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
              "minutes": round((time.time() - started) / 60, 1),
              "processes": processes}  # fmt: skip
    (out / "timing.json").write_text(json.dumps(timing), encoding="utf-8")
    return df, traders


# --- aggregates ----------------------------------------------------------------------------------


def classifier_metrics(probs: np.ndarray, ood: np.ndarray, lab) -> dict:
    from app.trader.classifier import UNCLEAR_BELOW
    from tools.trader_synth import classifier as tc
    from tools.trader_synth import q2

    conf = tc.confident_stats(probs, ood, lab, UNCLEAR_BELOW)
    cm = tc.confusion(probs, lab)
    rows = cm.sum(axis=1, keepdims=True)
    return {
        "summary": tc.summary_metrics(probs, lab),
        "per_class_f1": tc.per_class_f1(probs, lab),
        "brier": q2.brier(probs, lab),
        "ece_top": tc.ece_top(probs, lab),
        "confident": conf,
        "confusion_counts": cm.tolist(),
        "confusion_row_share": np.where(rows > 0, cm / np.maximum(rows, 1), 0).tolist(),
    }


def final_block(meta: pd.DataFrame) -> dict:
    scored = meta[meta.final.notna()]
    a, b = scored.score_a.astype(float), scored.score_b.astype(float)
    banded = meta[meta.band_low.notna()]
    inside = (banded.final >= banded.band_low) & (banded.final <= banded.band_high)
    return {
        "scored": int(len(scored)),
        "score_a_mean": float(a.mean()), "score_b_mean": float(b.mean()),
        "pearson": float(np.corrcoef(a, b)[0, 1]),
        "spearman": float(a.rank().corr(b.rank())),
        "share_abs_diff_over_20": float(((a - b).abs() > 20).mean()),
        "band_reasons": meta.band_reason.fillna("band").value_counts().to_dict(),
        "share_point_inside_band": float(inside.mean()) if len(banded) else None,
        "grades": scored.grade.value_counts().sort_index().to_dict(),
    }  # fmt: skip


def aggregate(df: pd.DataFrame, traders: pd.DataFrame) -> dict:
    from app.trader.classifier import CLASSES
    from tools.trader_synth import classifier as tc
    from tools.trader_synth import layer_b as LB
    from tools.trader_synth.e8 import calibration_equal_width

    meta_all = traders[["trader_id", "kind", "first", "second", "weight", "good"]].merge(
        df, on="trader_id", how="left"
    )
    meta = meta_all[meta_all.trades >= MIN_TRADES].reset_index(drop=True)
    lab = tc.Labels.from_meta(meta)
    ood = meta.ood.astype(bool).to_numpy()
    pa = meta[[f"a_prob_{c}" for c in CLASSES]].to_numpy(float)
    pb = meta[[f"b_prob_{c}" for c in CLASSES]].to_numpy(float)
    lb = meta[meta.p_good.notna()]
    p, y = lb.p_good.to_numpy(float), lb.good.astype(int).to_numpy()
    return {
        "traders": int(len(traders)),
        "classifiable": int(len(meta)),
        "insufficient": int((meta_all.trades < MIN_TRADES).sum()),
        "price_guard": {"withheld": int(meta.withheld.astype(bool).sum()),
                        "coverage_min": float(meta.coverage.min()),
                        "coverage_median": float(meta.coverage.median())},
        "out_of_distribution": int(ood.sum()),
        "a_served": classifier_metrics(pa, ood, lab),
        "b_candidate": classifier_metrics(pb, ood, lab),
        "a_layer_b": {"metrics": LB.binary_metrics(p, y),
                      "calibration": calibration_equal_width(p, y)},
        "a_final_score": final_block(meta),
    }  # fmt: skip


def reference_e8a() -> dict:
    """The original test numbers (E8a), reference only."""
    t = json.loads(E8A_AGGREGATES.read_text(encoding="utf-8"))["test"]
    c = t["classifier"]
    return {"traders": t["traders"], "classifiable": t["classifiable"],
            "summary": c["summary"], "per_class_f1": c["per_class_f1"], "ece_top": c["ece_top"],
            "confident": c["confident"], "layer_b": t["layer_b"]["metrics"],
            "final_score": {k: v for k, v in t["final_score"].items()
                            if k not in ("by_archetype", "band_width_by_length")}}  # fmt: skip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["generate", "check", "open"])
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    load_prereg()
    private = bd.private_dir()
    if args.command == "generate":
        m = generate(private, args.processes)
        print(json.dumps({k: m[k] for k in ("dataset_id", "counts", "candidates",
                                            "wall_seconds")}, indent=1))  # fmt: skip
    elif args.command == "check":
        print(json.dumps(checks(private), indent=1))
    else:
        from tools.trader_synth.e8 import commit

        print(json.dumps(write_opening(commit()), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
