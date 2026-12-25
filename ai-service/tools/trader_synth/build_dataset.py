"""Build a pre-registered synthetic trader dataset (steps E3a and E3a2, decision 82).

    python -m tools.trader_synth.build_dataset pilot [--dataset e3a2]   # 100 traders, timed
    python -m tools.trader_synth.build_dataset full [--dataset e3a2] [--processes N]

E3a2 runs in two stages per split: every candidate is simulated (no features) and reduced to its
history-window view (quota.view); quota.select keeps the pre-registered counts; only the kept
traders are simulated again (same seed, same result) and evaluated.

Prices come from the pinned FxPro export, so the dataset is written ONLY under
TRADER_ANALYSIS_PRIVATE_DIR/synthetic/<dataset_id>/ (Parquet) with manifest.json. The committed
copy of the manifest (docs/trader/datasets/<dataset_id>/manifest.json) holds hashes and counts,
never prices or trades.

Each trader is simulated from its own seed (split seed, index), so the result does not depend on
the number of processes or the order they finish in. Features and detectors come from
app.trader.engine.evaluate, the same code as real reports.
"""

import argparse
import copy
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict
from datetime import date
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from app.trader.engine import evaluate
from app.trader.engine.config import CONFIG_DIR, load_engine_config
from app.trader.engine.score import rule_score
from app.trader.ledger.config import load_config
from app.trader.news import load_calendar
from tools.trader_synth import quota
from tools.trader_synth.generator import (
    GENERATOR_PATH,
    GENERATOR_V12_PATH,
    GENERATOR_V13_PATH,
    PREREG_E3A2_PATH,
    PREREG_E3A3_PATH,
    PREREG_PATH,
    Market,
    Regimes,
    Spec,
    Trailing,
    group_of,
    is_v12,
    load_toml,
    plan_candidates,
    plan_split,
    regime_thresholds,
    simulate,
    soft_label,
    to_history,
    trailing_thresholds,
)
from tools.trader_synth.prices import cache_splits, load_split, to_minute

# Every dataset so far (E3a, E3a2, E3a3) was built with score_v2 and its manifest records that
# file's hash; the engine moved to score_v3 in step E3b, so the build pins score_v2 to stay
# reproducible.
SCORE_CONFIG_PATH = CONFIG_DIR / "score_v2.toml"

PRIVATE_ENV = "TRADER_ANALYSIS_PRIVATE_DIR"
REPO_DATASETS = Path(__file__).resolve().parents[2] / "docs" / "trader" / "datasets"
SPLITS = ("train", "validation", "test")
# dataset name -> (generator, pre-registration, id prefix)
DATASETS = {
    "e3a": (GENERATOR_PATH, PREREG_PATH, "e3a-"),
    "e3a2": (GENERATOR_V12_PATH, PREREG_E3A2_PATH, "e3a2-"),
    "e3a3": (GENERATOR_V13_PATH, PREREG_E3A3_PATH, "e3a3-"),
}


def private_dir() -> Path:
    value = os.environ.get(PRIVATE_ENV)
    if not value:
        raise SystemExit(f"{PRIVATE_ENV} is not set: the dataset holds FxPro prices.")
    return Path(value)


def split_dates(prereg: dict) -> dict[str, tuple[date, date]]:
    return {
        n: (date.fromisoformat(s["start"]), date.fromisoformat(s["end"]))
        for n, s in prereg["splits"].items()
    }


def check_generator(gcfg: dict, gen_sha: str, prereg: dict) -> None:
    """The generator is the pre-registered one, or its recorded correction (derived from it)."""
    named = prereg["preregistration"]["generator_sha256"]
    if gen_sha != named and gcfg["generator"].get("derived_from_sha256") != named:
        raise SystemExit("The generator is neither the pre-registered one nor its correction.")


def dataset_id(generator_sha: str, prereg_sha: str, prefix: str = "e3a-") -> str:
    return prefix + hashlib.sha256((generator_sha + prereg_sha).encode()).hexdigest()[:12]


def zero_swap(gcfg: dict) -> dict:
    """The swap sensitivity's configuration: everything equal, swap rates 0."""
    out = copy.deepcopy(gcfg)
    out["costs"]["swap_long_per_lot_night"] = 0.0
    out["costs"]["swap_short_per_lot_night"] = 0.0
    return out


def counted_news(calendar, features_cfg: dict) -> np.ndarray:
    series = set(features_cfg["news_series"])
    return np.array(
        sorted(
            to_minute(e.time_utc)
            for e in calendar.events
            if e.code in series and e.importance == features_cfg["news_importance"]
        ),
        dtype=np.int64,
    )


# --- worker context -----------------------------------------------------------------------------

CTX: dict = {}


def init_worker(
    private: str,
    thresholds: dict,
    generator: str = str(GENERATOR_PATH),
    prereg_path: str = str(PREREG_PATH),
    trailing: dict | None = None,
) -> None:
    gcfg, _ = load_toml(Path(generator))
    prereg, _ = load_toml(Path(prereg_path))
    market_cfg = load_config().market
    engine = load_engine_config(SCORE_CONFIG_PATH)
    calendar = load_calendar()
    news = counted_news(calendar, engine.features)
    paths = cache_splits(
        Path(private), market_cfg, split_dates(prereg), Path(private) / "synthetic" / "cache"
    )
    markets, reference = {}, {}
    ref_spread = engine.features["reference_spread"]
    for name, (start, end) in split_dates(prereg).items():
        for key, override, store in ((name, None, markets), (name, ref_spread, reference)):
            prices = load_split(paths[name], market_cfg, name, start, end, override)
            days, logc = Regimes.daily(prices)
            regimes = Regimes(days, logc, thresholds["t_low"], thresholds["t_high"],
                              thresholds["v_mid"])  # fmt: skip
            trail = None
            if trailing is not None:
                tdays, tlogc = Trailing.daily(prices)
                trail = Trailing(tdays, tlogc, trailing["window_trading_days"], trailing["t_low"],
                                 trailing["t_high"], trailing["v_mid"])  # fmt: skip
            store[key] = Market(prices, engine.features["sessions"], news, regimes, trail)
    CTX.update(gcfg=gcfg, prereg=prereg, engine=engine, calendar=calendar, markets=markets,
               reference=reference)  # fmt: skip


def feature_row(ev) -> dict:
    row = {}
    for name, f in ev.features.items():
        row[f"f_{name}"] = f.value if isinstance(f.value, str) else (
            float(f.value) if f.value is not None else None
        )  # fmt: skip
    for name, d in ev.detectors.items():
        row[f"d_{name}_flag"] = d.flag
        row[f"d_{name}_strength"] = d.strength
    return row


def run_one(spec: Spec) -> dict:
    started = time.perf_counter()
    g, prereg, engine = CTX["gcfg"], CTX["prereg"], CTX["engine"]
    market = CTX["markets"][spec.split]
    result = simulate(spec, g, prereg, market)
    sim_seconds = time.perf_counter() - started
    history = to_history(result, market.prices, g)
    ev = evaluate(history, market.prices, CTX["calendar"], engine)
    score = rule_score(ev.features, ev.detectors, len(history.trades), engine.score,
                       engine.minimum)  # fmt: skip
    eval_seconds = time.perf_counter() - started - sim_seconds
    sensitivity = simulate(spec, g, prereg, CTX["reference"][spec.split])
    extra = {}
    if is_v12(g):
        no_swap = simulate(spec, zero_swap(g), prereg, market)
        h = result.history
        extra = {
            "good_zero_swap": no_swap.label["good"],
            "sizing": result.shared["sizing"],
            "narrow_window": result.shared["window"] is not None,
            "window_start": result.shared["window"][0] if result.shared["window"] else None,
            "window_hours": result.shared["window"][1] if result.shared["window"] else None,
            "skill_u": result.shared["skill_u"],
            "group": group_of(spec),
            "long_share": float(np.mean([t["side"] == "buy" for t in h])) if h else None,
            "pnl_long": round(sum(t["net_pnl"] for t in h if t["side"] == "buy"), 2),
            "pnl_short": round(sum(t["net_pnl"] for t in h if t["side"] == "sell"), 2),
            "cost_spread": round(sum(t["spread_cost"] for t in h), 2),
            "cost_commission": round(-sum(t["commission"] for t in h), 2),
            "cost_swap": round(-sum(t["swap"] for t in h), 2),
            "net_pnl": round(sum(t["net_pnl"] for t in h), 2),
            "history_days": round(
                (result.history_end - result.history_start).total_seconds() / 86400, 3
            ),  # fmt: skip
        }
    archetypes = prereg["counts"]["archetypes"]
    soft = soft_label(spec, result.weight, archetypes)
    trader = {
        **{k: v for k, v in asdict(spec).items() if k != "regime"},
        "planned_trend": spec.regime[0],
        "planned_volatility": spec.regime[1],
        "trend": result.regime[0] if result.regime else None,
        "volatility": result.regime[1] if result.regime else None,
        "weight": result.weight,
        "dominant": max(soft, key=soft.get),
        **{f"y_{a}": v for a, v in soft.items()},
        "account_size": result.start_balance,
        "primary_session": result.shared["primary_session"],
        "skill": result.shared["skill"],
        "actual": len(history.trades),
        "history_start": result.history_start,
        "history_end": result.history_end,
        "future_end": result.future_end,
        "start_year": result.history_start.year,
        "balance_at_history_end": result.balance_at_history_end,
        "blown_in_history": result.blown_in_history,
        "blown_in_future": result.blown_in_future,
        **{k: v for k, v in result.label.items()},
        "good_reference_spread": sensitivity.label["good"],
        **extra,
        "rule_score": score.total,
        "rule_status": score.status,
        "sim_seconds": round(sim_seconds, 4),
        "eval_seconds": round(eval_seconds, 4),
        "seconds": round(time.perf_counter() - started, 4),
    }
    regime_key = "/".join(result.regime) if result.regime else "none"
    trader["regime"] = regime_key
    for k, params in enumerate(result.params):
        prefix = "pa_" if k == 0 else "pb_"
        trader.update({prefix + key: value for key, value in params.items()})
    trades = [{"trader_id": spec.trader_id, **{k: v for k, v in t.items()}} for t in result.history]
    return {"trader": trader, "features": {"trader_id": spec.trader_id, **feature_row(ev)},
            "trades": trades}  # fmt: skip


def run_candidate(spec: Spec) -> dict:
    """Stage 1 of E3a2: simulate a candidate and keep its history-window view, plus what the
    'before selection' figures need (no label, no feature)."""
    result = simulate(spec, CTX["gcfg"], CTX["prereg"], CTX["markets"][spec.split])
    regime = "/".join(result.regime) if result.regime else "none"
    v = quota.view(spec.index, group_of(spec), spec.target, regime, result.history_start.year)
    return {"view": v, "kind": spec.kind, "planned": "/".join(spec.regime)}


# --- driver -------------------------------------------------------------------------------------


def thresholds_for(private: Path, prereg: dict) -> dict:
    market_cfg = load_config().market
    paths = cache_splits(private, market_cfg, split_dates(prereg), private / "synthetic" / "cache")
    start, end = split_dates(prereg)["train"]
    return regime_thresholds(load_split(paths["train"], market_cfg, "train", start, end))


def trailing_thresholds_from(private: Path, prereg: dict, window: int) -> dict:
    market_cfg = load_config().market
    paths = cache_splits(private, market_cfg, split_dates(prereg), private / "synthetic" / "cache")
    start, end = split_dates(prereg)["train"]
    return trailing_thresholds(load_split(paths["train"], market_cfg, "train", start, end), window)


def trailing_for(private: Path, prereg: dict) -> dict:
    return trailing_thresholds_from(private, prereg, int(prereg["regime"]["window_trading_days"]))


def write_parquet(rows: list[dict], path: Path) -> str:
    import pandas as pd

    frame = pd.DataFrame(rows)
    frame.to_parquet(path, index=False)
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Progress:
    """A progress line per stage, appended to a log file and flushed to disk at most every
    ``every`` seconds and at the end of the stage, so a running build can be followed without
    stopping it. Counts and times only: never a trader's values."""

    def __init__(self, path: Path | None, split: str, stage: str, total: int, every: float = 30.0):
        self.path, self.split, self.stage, self.total, self.every = path, split, stage, total, every
        self.done, self.started, self.last = 0, time.perf_counter(), float("-inf")
        self.write()

    def tick(self) -> None:
        self.done += 1
        if self.done == self.total or time.perf_counter() - self.last >= self.every:
            self.write()

    def line(self) -> str:
        elapsed = time.perf_counter() - self.started
        rate = self.done / elapsed * 60 if elapsed > 0 and self.done else 0.0
        left = (self.total - self.done) / rate if rate else float("nan")
        return (f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {self.split:10s} {self.stage:10s} "
                f"{self.done:6d}/{self.total:<6d} {rate:7.1f} traders/min  "
                f"elapsed {elapsed / 60:6.1f} min  stage left {left:6.1f} min")  # fmt: skip

    def write(self) -> None:
        self.last = time.perf_counter()
        text = self.line()
        print(text, flush=True)
        if self.path is not None:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(text + "\n")
                f.flush()
                os.fsync(f.fileno())


def run(
    specs: list[Spec], private: Path, thresholds: dict, processes: int,
    setup: tuple = (), fn=None, progress: Progress | None = None,
) -> list[dict]:  # fmt: skip
    fn = fn or run_one
    args = (str(private), thresholds, *setup)
    tick = progress.tick if progress is not None else (lambda: None)
    out = []
    if processes <= 1:
        init_worker(*args)
        for s in specs:
            out.append(fn(s))
            tick()
        return out
    with Pool(processes, initializer=init_worker, initargs=args) as pool:
        for r in pool.imap(fn, specs, chunksize=4):
            out.append(r)
            tick()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["pilot", "full"])
    parser.add_argument("--dataset", choices=sorted(DATASETS), default="e3a")
    parser.add_argument("--processes", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    private = private_dir()
    gen_path, pre_path, prefix = DATASETS[args.dataset]
    gcfg, gen_sha = load_toml(gen_path)
    prereg, pre_sha = load_toml(pre_path)
    check_generator(gcfg, gen_sha, prereg)
    ds = dataset_id(gen_sha, pre_sha, prefix)
    thresholds = thresholds_for(private, prereg)
    v12 = is_v12(gcfg)
    trailing = trailing_for(private, prereg) if v12 else None
    setup = (str(gen_path), str(pre_path), trailing)
    out = private / "synthetic" / ds
    out.mkdir(parents=True, exist_ok=True)
    plans = {s: (plan_candidates if v12 else plan_split)(prereg, s) for s in SPLITS}

    if args.mode == "pilot":
        specs = plans["train"][:100]
        started = time.perf_counter()
        results = run(specs, private, thresholds, 1, setup)
        wall = time.perf_counter() - started
        per = [r["trader"]["seconds"] for r in results]
        total = sum(len(v) for v in plans.values())
        if v12:  # candidates are simulated once more, without features
            sim = float(np.mean([r["trader"]["sim_seconds"] for r in results]))
            kept = sum(len(plan_split(prereg, s)) for s in SPLITS)
            total_seconds = float(np.mean(per)) * kept + sim * total
        else:
            total_seconds = float(np.mean(per)) * total
        report = {
            "traders": len(specs),
            "wall_seconds_one_process": round(wall, 1),
            "mean_seconds_per_trader": round(float(np.mean(per)), 3),
            "median_seconds_per_trader": round(float(np.median(per)), 3),
            "max_seconds_per_trader": round(float(np.max(per)), 3),
            "mean_sim_seconds": round(
                float(np.mean([r["trader"]["sim_seconds"] for r in results])), 3
            ),
            "mean_eval_seconds": round(
                float(np.mean([r["trader"]["eval_seconds"] for r in results])), 3
            ),
            "all_traders": total,
            "projected_cpu_hours": round(total_seconds / 3600, 2),
            "projected_wall_hours": round(total_seconds / 3600 / args.processes, 2),
            "processes": args.processes,
        }
        (out / "pilot.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0

    manifest = {
        "dataset_id": ds,
        "generator": "tools/trader_synth/config/" + gen_path.name,
        "generator_version": gcfg["generator"]["version"],
        "generator_sha256": gen_sha,
        "preregistration": "tools/trader_synth/config/" + pre_path.name,
        "preregistration_sha256": pre_sha,
        "score_config": load_engine_config(SCORE_CONFIG_PATH).version,
        "score_config_sha256": load_engine_config(SCORE_CONFIG_PATH).sha256,
        "seeds": {s: prereg["splits"][s]["seed"] for s in SPLITS},
        "seed_rule": prereg["seeds"]["rule"],
        "regime_thresholds": trailing if v12 else thresholds,
        "counts": {},
        "files": {},
        "processes": args.processes,
    }
    started = time.perf_counter()
    log = out / "progress.log"
    stages = [
        (s, k, len(plans[s]) if k == "candidates" else len(plan_split(prereg, s)))
        for s in SPLITS
        for k in (("candidates", "evaluate") if v12 else ("evaluate",))
    ]
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  start {ds}, {args.processes} processes; "
                + "; ".join(f"{s} {k} {n}" for s, k, n in stages) + "\n")  # fmt: skip
    for split in SPLITS:
        t0 = time.perf_counter()
        specs = plans[split]
        if v12:
            cands = run(specs, private, thresholds, args.processes, setup, run_candidate,
                        Progress(log, split, "candidates", len(specs)))  # fmt: skip
            need = {group_of(s): 0 for s in plan_split(prereg, split)}
            for s_ in plan_split(prereg, split):
                need[group_of(s_)] += 1
            kept = set(quota.select([c["view"] for c in cands], need))
            rows = [{**c["view"], "kind": c["kind"], "planned": c["planned"],
                     "selected": c["view"]["candidate"] in kept} for c in cands]  # fmt: skip
            manifest["files"][f"{split}_candidates.parquet"] = write_parquet(
                rows, out / f"{split}_candidates.parquet"
            )
            specs = [s_ for s_ in specs if s_.index in kept]
            manifest.setdefault("candidates", {})[split] = {
                "candidates": len(cands), "kept": len(specs),
                "seconds": round(time.perf_counter() - t0, 1),
            }  # fmt: skip
        results = run(specs, private, thresholds, args.processes, setup,
                      progress=Progress(log, split, "evaluate", len(specs)))  # fmt: skip
        traders = [r["trader"] for r in results]
        files = {
            f"{split}_traders.parquet": traders,
            f"{split}_features.parquet": [r["features"] for r in results],
            f"{split}_trades.parquet": [t for r in results for t in r["trades"]],
        }
        for name, rows in files.items():
            manifest["files"][name] = write_parquet(rows, out / name)
        manifest["counts"][split] = {
            "traders": len(traders),
            "pure": sum(t["kind"] == "pure" for t in traders),
            "blend": sum(t["kind"] == "blend" for t in traders),
            "history_trades": len(files[f"{split}_trades.parquet"]),
            "wall_seconds": round(time.perf_counter() - t0, 1),
        }
        print(split, manifest["counts"][split], flush=True)
    manifest["wall_seconds"] = round(time.perf_counter() - started, 1)
    text = json.dumps(manifest, indent=2, default=str)
    (out / "manifest.json").write_text(text, encoding="utf-8")
    repo = REPO_DATASETS / ds
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "manifest.json").write_text(text + "\n", encoding="utf-8")
    print(ds)
    return 0


if __name__ == "__main__":
    sys.exit(main())
