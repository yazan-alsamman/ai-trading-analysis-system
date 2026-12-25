"""Step E4d (preregistration E4d-robustness-v1): the robustness set of human-like synthetic
traders, evaluated with the frozen run-time models. Evaluation only: nothing is fitted.

    python -m tools.trader_synth.robustness check-v13 [--traders 24]   # h off == stored E3a3
    python -m tools.trader_synth.robustness pilot [--jobs 48]          # timing projection
    python -m tools.trader_synth.robustness generate [--processes 12] [--per-cell 60]

480 pure base traders (8 archetypes x 60, seed 74401), each simulated clean (h off) and with the
human layer at light, medium and heavy on the same seed, in the VALIDATION price window only (no
entry and no future-window bar on or after 2024-07-01). Each variant goes through the route's
run-time path: engine.evaluate with score_v3 and the FxPro prices, rule_score, the served numpy
classifier (floor 0.005), Layer B v1.1, the final score and its band (E4c rule). Results go to
<private>/synthetic/<robustness id>/ (never committed); the manifest goes to
docs/trader/datasets/<robustness id>/manifest.json. THE TEST SPLIT IS NOT READ.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import tomllib
from datetime import date, datetime
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from app.trader.classifier import CLASSES, TraderClassifier
from app.trader.engine import evaluate
from app.trader.engine.config import CONFIG_DIR, load_engine_config
from app.trader.engine.score import rule_score
from app.trader.final_score import LayerB, combine, feature_values, grade, score_band
from app.trader.ledger.config import load_config
from app.trader.news import load_calendar
from tools.trader_synth.calibrate_detectors import DETECTORS, truth_rule
from tools.trader_synth.generator import (
    GENERATOR_V13_PATH,
    PREREG_E3A3_PATH,
    TRENDS,
    VOLS,
    Market,
    Regimes,
    Spec,
    Trailing,
    load_toml,
    simulate,
    to_history,
)
from tools.trader_synth.prices import cache_splits, load_split, to_minute

CONFIG = Path(__file__).resolve().parent / "config"
PREREG_E4D_PATH = CONFIG / "preregistration_E4d.toml"
PREREG_E4D_SHA256 = "2d1c6c897ffc6c29a237579cad584fc5cbaffc48f396aaab0329d42dd914e77b"
E3A3_DATASET = "e3a3-b39bbd64962b"
REPO_DATASETS = Path(__file__).resolve().parents[2] / "docs" / "trader" / "datasets"
SPLIT = "validation"  # the price window and window rules of the robustness set
WINDOW_END = datetime(2024, 7, 1)
SEVERITIES = ("clean", "light", "medium", "heavy")
TARGETS = (20, 50, 100, 300)
STORED_SEEDS = (73001, 73002, 73003, 73201, 73202, 73203, 73301, 73302, 73303)


def load_prereg(path: Path = PREREG_E4D_PATH) -> dict:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != PREREG_E4D_SHA256:
        raise ValueError("preregistration_E4d.toml differs from the registered file")
    return tomllib.loads(raw.decode("utf-8"))


def dataset_id(prereg: dict, per_cell: int) -> str:
    key = f"{PREREG_E4D_SHA256}:{per_cell}"
    return "e4d-" + hashlib.sha256(key.encode()).hexdigest()[:12]


def plan(prereg: dict, per_cell: int | None = None) -> list[Spec]:
    """The base traders: archetype = index div per_cell; strata as plan_split (validation)."""
    s = prereg["set"]
    n = per_cell or s["per_cell"]
    cells = [(t, v) for t in TRENDS for v in VOLS]
    out = []
    for a, archetype in enumerate(s["archetypes"]):
        for k in range(n):
            index = a * n + k
            out.append(Spec(split=SPLIT, index=index, trader_id=f"robust-{index:05d}", kind="pure",
                            first=archetype, second=None, target=TARGETS[k % 4], year=2023,
                            regime=cells[(k // 4) % 6], seed=int(s["seed"])))  # fmt: skip
    return out


# --- worker -------------------------------------------------------------------------------------

CTX: dict = {}


def init_worker(private: str) -> None:
    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    e3a3, _ = load_toml(PREREG_E3A3_PATH)
    prereg = load_prereg()
    market_cfg = load_config().market
    dates = {n: (date.fromisoformat(v["start"]), date.fromisoformat(v["end"]))
             for n, v in e3a3["splits"].items() if n in ("train", SPLIT)}  # fmt: skip
    paths = cache_splits(Path(private), market_cfg, dates, Path(private) / "synthetic" / "cache")
    manifest = json.loads((REPO_DATASETS / E3A3_DATASET / "manifest.json").read_text("utf-8"))
    tr = manifest["regime_thresholds"]
    engine = load_engine_config(CONFIG_DIR / "score_v3.toml")
    calendar = load_calendar()
    start, end = dates[SPLIT]
    prices = load_split(paths[SPLIT], market_cfg, SPLIT, start, end)
    days, logc = Regimes.daily(prices)
    tdays, tlogc = Trailing.daily(prices)
    from tools.trader_synth.build_dataset import counted_news

    v2 = load_engine_config(CONFIG_DIR / "score_v2.toml")  # the sessions and news of E3a3
    market = Market(prices, v2.features["sessions"], counted_news(calendar, v2.features),
                    Regimes(days, logc, tr["t_low"], tr["t_high"], tr["v_mid"]),
                    Trailing(tdays, tlogc, tr["window_trading_days"], tr["t_low"], tr["t_high"],
                             tr["v_mid"]))  # fmt: skip
    CTX.update(gcfg=gcfg, e3a3=e3a3, prereg=prereg, engine=engine, calendar=calendar,
               market=market, classifier=TraderClassifier.load(),
               layer_b=LayerB.load())  # fmt: skip


def truth_of(params: dict, bursts_in_history: int) -> dict:
    out = {name: bool(truth_rule(name, params)) for name in DETECTORS}
    out["tilt_param"] = out["tilt"]
    out["tilt"] = out["tilt"] or bursts_in_history > 0
    return out


def run_variant(job: tuple) -> dict:
    """One (base trader, severity): simulate, evaluate through the run-time path."""
    spec, severity = job
    started = time.perf_counter()
    g, market, cfg = CTX["gcfg"], CTX["market"], CTX["engine"]
    human = None if severity == "clean" else {"cfg": CTX["prereg"]["human"], "severity": severity}
    result = simulate(spec, g, CTX["e3a3"], market, human=human)
    sim_seconds = time.perf_counter() - started
    history = to_history(result, market.prices, g)
    n = len(history.trades)
    ev = evaluate(history, market.prices, CTX["calendar"], cfg)
    score = rule_score(ev.features, ev.detectors, n, cfg.score, cfg.minimum)
    features = feature_values(ev.features)
    cls = CTX["classifier"].classify(features, n)
    p_good = CTX["layer_b"].p_good(features) if n >= 10 else None
    final = combine(score.total, None if p_good is None else 100.0 * p_good)
    eval_seconds = time.perf_counter() - started - sim_seconds
    band = None
    if final is not None:
        band = score_band(ev, cfg, CTX["layer_b"])
    band_seconds = time.perf_counter() - started - sim_seconds - eval_seconds

    hs = result.human or {}
    codes = [t.get("h", "") for t in result.history]
    bursts_in_history = sum("H2" in c for c in codes)
    last_close = max([t["close_minute"] for t in result.history]
                     + [m for m, _ in result.future_pnl], default=0.0)  # fmt: skip
    probs = cls.get("probabilities") or {}
    order = sorted(probs, key=probs.get, reverse=True)
    row = {
        "trader_id": spec.trader_id, "index": spec.index, "seed": spec.seed,
        "severity": severity, "archetype": spec.first, "target": spec.target,
        "trades": n, "classifiable": n >= 10,
        "drift_drawn": bool(hs.get("drift_drawn", False)), "drift": bool(hs.get("drift", False)),
        "second": hs.get("second"), "switch_reason": hs.get("switch_reason"),
        "switched_after_closes": hs.get("switched_after_closes"),
        "bursts": int(hs.get("bursts", 0)), "burst_trades_in_history": int(bursts_in_history),
        "touched_share": (sum(bool(c) for c in codes) / n) if n else None,
        "first_intervention": hs.get("first_intervention"),
        "history_start": result.history_start, "history_end": result.history_end,
        "future_end": result.future_end, "last_close_minute": float(last_close),
        "good": int(result.label["good"]), "blown_in_history": result.blown_in_history,
        "score_a": score.total, "p_good": p_good,
        "score_b": None if p_good is None else 100.0 * p_good,
        "final": final, "grade": grade(final),
        "band_low": None if band is None else band.low,
        "band_high": None if band is None else band.high,
        "band_method": None if band is None else band.method,
        "band_reason": None if band is None else band.reason,
        "status": cls["status"], "top": order[0] if order else None,
        "second_top": order[1] if len(order) > 1 else None,
        "top_probability": probs.get(order[0]) if order else None,
        "unclear": cls.get("unclear"), "reasons": ",".join(cls.get("reasons", []) or []),
        **{f"prob_{c}": probs.get(c) for c in CLASSES},
        **{f"flag_{d}": bool(ev.detectors[d].flag) for d in DETECTORS},
        **{f"truth_{k}": v for k, v in truth_of(result.params[0], bursts_in_history).items()},
        "sim_seconds": round(sim_seconds, 4), "eval_seconds": round(eval_seconds, 4),
        "band_seconds": round(band_seconds, 4),
    }  # fmt: skip
    feats = {"trader_id": spec.trader_id, "severity": severity,
             **{f"f_{k}": (v if isinstance(v, str) or v is None else float(v))
                for k, v in features.items()}}  # fmt: skip
    trades = [{"trader_id": spec.trader_id, "severity": severity, "h": "", **t}
              for t in result.history]  # fmt: skip
    return {"row": row, "features": feats, "trades": trades}


# --- commands -----------------------------------------------------------------------------------


def jobs_for(specs: list[Spec]) -> list[tuple]:
    return [(s, sev) for s in specs for sev in SEVERITIES]


def cmd_check_v13(private: Path, traders: int = 24) -> dict:
    """h off reproduces generator v1.3: re-simulate a sample of stored E3a3 VALIDATION traders
    and compare every trade field with the stored trades table."""
    import pandas as pd

    from tools.trader_synth import classifier as C

    init_worker(str(private))
    folder = C.dataset_dir(private)
    stored = C.read_table(folder, SPLIT, "traders")
    trades = C.read_table(folder, SPLIT, "trades")
    rng = np.random.default_rng(4401)
    sample = stored.iloc[np.sort(rng.choice(len(stored), traders, replace=False))]
    checked, fields = 0, 0
    for _, r in sample.iterrows():
        spec = Spec(split=r["split"], index=int(r["index"]), trader_id=r["trader_id"],
                    kind=r["kind"], first=r["first"],
                    second=None if pd.isna(r["second"]) else r["second"],
                    target=int(r["target"]), year=int(r["year"]),
                    regime=(r["planned_trend"], r["planned_volatility"]),
                    seed=int(r["seed"]))  # fmt: skip
        result = simulate(spec, CTX["gcfg"], CTX["e3a3"], CTX["market"])
        mine = pd.DataFrame(result.history)
        theirs = trades[trades.trader_id == spec.trader_id].drop(columns="trader_id")
        theirs = theirs.reset_index(drop=True)[list(mine.columns)] if len(mine) else theirs
        if len(mine) != len(theirs) or not mine.equals(theirs.astype(mine.dtypes.to_dict())):
            raise AssertionError(f"{spec.trader_id}: h off differs from the stored v1.3 trades")
        checked += 1
        fields += mine.size
    return {"traders": checked, "trade_fields_compared": int(fields), "identical": True}


def run_pool(jobs: list, private: Path, processes: int, log=print) -> list[dict]:
    out = []
    started = time.perf_counter()
    if processes <= 1:
        init_worker(str(private))
        for j in jobs:
            out.append(run_variant(j))
        return out
    with Pool(processes, initializer=init_worker, initargs=(str(private),)) as pool:
        for k, r in enumerate(pool.imap_unordered(run_variant, jobs, chunksize=2)):
            out.append(r)
            if k % 100 == 0:
                log(f"{k}/{len(jobs)} done, {(time.perf_counter() - started) / 60:.1f} min")
    return out


def cmd_pilot(private: Path, jobs: int = 48, processes: int = 12) -> dict:
    prereg = load_prereg()
    specs = plan(prereg)
    rng = np.random.default_rng(4402)
    picked = [specs[int(i)] for i in rng.choice(len(specs), jobs // 4, replace=False)]
    started = time.perf_counter()
    rows = [r["row"] for r in run_pool(jobs_for(picked), private, processes)]
    wall = time.perf_counter() - started
    cpu = sum(r["sim_seconds"] + r["eval_seconds"] + r["band_seconds"] for r in rows)
    total = len(specs) * len(SEVERITIES)
    return {"jobs": len(rows), "wall_seconds": round(wall, 1),
            "cpu_seconds_per_variant": round(cpu / len(rows), 2),
            "projected_wall_hours": round(cpu / len(rows) * total / processes / 3600, 2),
            "processes": processes, "variants": total}  # fmt: skip


def cmd_generate(private: Path, processes: int = 12, per_cell: int | None = None) -> dict:
    import pandas as pd

    prereg = load_prereg()
    n = per_cell or prereg["set"]["per_cell"]
    specs = plan(prereg, n)
    ds = dataset_id(prereg, n)
    out = private / "synthetic" / ds
    out.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    results = run_pool(jobs_for(specs), private, processes)
    wall = time.perf_counter() - started
    order = {sev: k for k, sev in enumerate(SEVERITIES)}
    results.sort(key=lambda r: (r["row"]["index"], order[r["row"]["severity"]]))
    files = {}
    for name, rows in (("variants", [r["row"] for r in results]),
                       ("features", [r["features"] for r in results]),
                       ("trades", [t for r in results for t in r["trades"]])):  # fmt: skip
        path = out / f"{name}.parquet"
        pd.DataFrame(rows).to_parquet(path, index=False)
        files[f"{name}.parquet"] = hashlib.sha256(path.read_bytes()).hexdigest()
    variants = pd.DataFrame([r["row"] for r in results])
    manifest = {
        "dataset_id": ds,
        "preregistration": "tools/trader_synth/config/preregistration_E4d.toml",
        "preregistration_sha256": PREREG_E4D_SHA256,
        "generator_sha256": prereg["preregistration"]["generator_sha256"],
        "window": "validation split (2023-01-01 to 2024-06-30), no bar on or after 2024-07-01",
        "per_cell": n,
        "severities": list(SEVERITIES),
        "seed_rule": prereg["set"]["seed_rule"],
        "seeds": [
            {
                "trader_id": s.trader_id,
                "seed": s.seed,
                "index": s.index,
                "archetype": s.first,
                "target": s.target,
            }
            for s in specs
        ],  # fmt: skip
        "counts": {
            "base_traders": len(specs),
            "variants": len(variants),
            "classifiable": {
                sev: int(variants[(variants.severity == sev) & variants.classifiable].shape[0])
                for sev in SEVERITIES
            },  # fmt: skip
            "history_trades": int(sum(len(r["trades"]) for r in results)),
            "drift": {
                sev: int(variants[variants.severity == sev].drift.sum()) for sev in SEVERITIES
            },  # fmt: skip
        },
        "files": files,
        "processes": processes,
        "wall_seconds": round(wall, 1),
    }
    text = json.dumps(manifest, indent=2, default=str)
    (out / "manifest.json").write_text(text, encoding="utf-8")
    repo = REPO_DATASETS / ds
    repo.mkdir(parents=True, exist_ok=True)
    (repo / "manifest.json").write_text(text + "\n", encoding="utf-8")
    return manifest


def window_end_minute() -> int:
    return to_minute(WINDOW_END)


def main(argv: list[str] | None = None) -> int:
    from tools.trader_synth.build_dataset import private_dir

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check-v13", "pilot", "generate"])
    parser.add_argument("--processes", type=int, default=min(12, os.cpu_count() or 1))
    parser.add_argument("--traders", type=int, default=24)
    parser.add_argument("--jobs", type=int, default=48)
    parser.add_argument("--per-cell", type=int, default=None)
    args = parser.parse_args(argv)
    load_prereg()
    if args.command == "check-v13":
        print(json.dumps(cmd_check_v13(private_dir(), args.traders)))
    elif args.command == "pilot":
        print(json.dumps(cmd_pilot(private_dir(), args.jobs, args.processes)))
    else:
        m = cmd_generate(private_dir(), args.processes, args.per_cell)
        print(json.dumps({k: m[k] for k in ("dataset_id", "counts", "wall_seconds")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
