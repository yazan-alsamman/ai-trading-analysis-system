"""Step E3b: calibrate the behaviour detectors on synthetic TRAINING data (E3b pre-registration).

    python -m tools.trader_synth.calibrate_detectors grid      # training: v2 check, every candidate
    python -m tools.trader_synth.calibrate_detectors select    # the selection rule, training only
    python -m tools.trader_synth.calibrate_detectors v3        # training and validation, score_v3

Each trader's history is rebuilt from the stored trades table exactly as the dataset build did
(``generator.history_from_trades`` with the split's prices) and run through the engine's own code.
``grid`` first re-runs the full score_v2 evaluation and counts any difference from the stored
features and flags (the rebuild check), then evaluates every candidate of every detector on the
derived history. The ground truth comes from the generator's stored per-trader parameters
(``pa_*`` / ``pb_*``); the detectors never see them: a worker gets only the trade rows and the
starting balance. Outputs go to <private>/synthetic/<dataset>/e3b/ (never to git); the figures
read them.
"""

import argparse
import itertools
import json
import math
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from app.trader.engine import evaluate
from app.trader.engine.config import CONFIG_DIR, load_engine_config
from app.trader.engine.detectors import (
    grid,
    martingale_chain,
    no_stop_share,
    overtrading,
    revenge,
    run_detectors,
    stop_moved_away,
    tilt,
)
from app.trader.engine.score import rule_score
from app.trader.ledger.config import load_config
from app.trader.news import load_calendar
from tools.trader_synth.build_dataset import private_dir, split_dates
from tools.trader_synth.generator import CONFIG_DIR as SYNTH_CONFIG_DIR
from tools.trader_synth.generator import (
    GENERATOR_V13_PATH,
    PREREG_E3A3_PATH,
    history_from_trades,
    load_toml,
)
from tools.trader_synth.prices import cache_splits, load_split

PREREG_E3B_PATH = SYNTH_CONFIG_DIR / "preregistration_E3b.toml"
PREREG_E3B_SHA256 = "5994127292d947a605f756bdafc07e158d8775f30d8bad243fa05e6195606cb4"
SCORE_V2_PATH = CONFIG_DIR / "score_v2.toml"
SCORE_V3_PATH = CONFIG_DIR / "score_v3.toml"
DATASET = "e3a3-b39bbd64962b"
DETECTORS = ("revenge", "martingale", "grid", "overtrading", "tilt", "no_stop", "stop_moved_away")
FUNCTIONS = {
    "revenge": revenge,
    "martingale": martingale_chain,
    "grid": grid,
    "overtrading": overtrading,
    "tilt": tilt,
    "no_stop": no_stop_share,
    "stop_moved_away": stop_moved_away,
}
BURST_KEYS = ("burst_window_hours", "burst_multiple")


def load_prereg(path: Path = PREREG_E3B_PATH) -> dict:
    data, sha = load_toml(path)
    if sha != PREREG_E3B_SHA256:
        raise SystemExit("preregistration_E3b.toml is not the registered file (hash differs).")
    return data


# --- ground truth (generator parameters only) ----------------------------------------------------


def truth_rule(name: str, q: dict) -> bool:
    """The pre-registered rule of one detector on one archetype's drawn parameters."""
    if name == "revenge":
        return q["revenge_rate"] >= 0.3
    if name == "martingale":
        return q["martingale_multiplier"] >= 1.5 and q["max_steps"] >= 1
    if name == "grid":
        return q["grid_rate"] >= 0.05 and q["grid_adds"] >= 1 and q["stop_use"] < 0.5
    if name == "overtrading":
        return q["trades_per_day"] >= 20
    if name == "tilt":
        return q["tilt_risk_multiple"] >= 1.5
    if name == "no_stop":
        return q["stop_use"] < 0.5
    if name == "stop_moved_away":
        return q["stop_widen_rate"] >= 0.1
    raise KeyError(name)


def truth(row: dict, name: str) -> bool:
    """Pure: the archetype's parameters. Blend: present when the archetype carrying the behaviour
    has weight >= 0.5 (the first archetype has weight w, the second 1 - w)."""
    a = {k[3:]: v for k, v in row.items() if k.startswith("pa_")}
    if row["kind"] == "pure":
        return truth_rule(name, a)
    b = {k[3:]: v for k, v in row.items() if k.startswith("pb_")}
    w = row["weight"]
    return (w >= 0.5 and truth_rule(name, a)) or (1 - w >= 0.5 and truth_rule(name, b))


def truth_table(traders: pd.DataFrame) -> pd.DataFrame:
    rows = traders.to_dict("records")
    return pd.DataFrame(
        {name: [truth(r, name) for r in rows] for name in DETECTORS}, index=traders["trader_id"]
    )


# --- candidates ----------------------------------------------------------------------------------


def candidates(prereg: dict, name: str) -> list[dict]:
    """Every combination of the detector's listed values, in grid order (the last-listed
    parameter varies fastest; each list runs least to most strict)."""
    table = prereg["grid"][name]
    keys = list(table)
    return [dict(zip(keys, combo, strict=True)) for combo in itertools.product(*table.values())]


def candidate_label(values: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in values.items())


def base_settings(v2: dict, prereg: dict) -> dict:
    """score_v2's [detectors] with the v3 structure switched on and the pre-registered fixed
    values (no candidate value yet)."""
    s = {**v2, "structure_version": 3, **prereg["structure"]["unchanged"]["fixed"]}
    return s


def candidate_flags(derived, settings: dict, prereg: dict, chosen_bursts: list[dict] | None = None):
    """Flags of every candidate of every detector on one derived history. Tilt is evaluated for
    every burst candidate (its burst values come from the overtrading choice)."""
    n = len(derived.trades)
    out: dict[str, list[bool]] = {}
    bursts = chosen_bursts or candidates(prereg, "overtrading")
    for name in DETECTORS:
        if name == "tilt":
            combos = [{**b, **c} for b in bursts for c in candidates(prereg, "tilt")]
        else:
            combos = candidates(prereg, name)
        if n < settings["min_trades"]:
            out[name] = [False] * len(combos)
            continue
        function = FUNCTIONS[name]
        out[name] = [bool(function(derived, {**settings, **c}).flag) for c in combos]
    return out


# --- metrics and the selection rule -------------------------------------------------------------


def metrics(truth_values, flags) -> dict:
    t = np.asarray(truth_values, dtype=bool)
    f = np.asarray(flags, dtype=bool)
    tp, fp = int((t & f).sum()), int((~t & f).sum())
    fn, tn = int((t & ~f).sum()), int((~t & ~f).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall,
            "f1": f1, "fpr": fpr, "flagged": tp + fp}  # fmt: skip


def select(rows: list[dict], fpr_max: float = 0.05) -> tuple[int, str]:
    """The pre-registered rule. ``rows``: one per candidate in grid order, with f1, fpr and
    flagged. Returns (index, how): the highest F1 among FPR <= fpr_max; if none, the lowest FPR
    then the highest F1. Ties (F1 rounded to 6 decimals) go to the stricter candidate: fewer
    flagged, then the later one in grid order."""
    ok = [i for i, r in enumerate(rows) if r["fpr"] <= fpr_max]
    if ok:
        best = max(ok, key=lambda i: (round(rows[i]["f1"], 6), -rows[i]["flagged"], i))
        return best, "highest F1 with FPR <= 0.05"
    best = min(
        range(len(rows)),
        key=lambda i: (round(rows[i]["fpr"], 6), -round(rows[i]["f1"], 6), rows[i]["flagged"], -i),
    )
    return best, "no candidate reached FPR <= 0.05: lowest FPR"


# --- workers -------------------------------------------------------------------------------------

CTX: dict = {}


def init_worker(private: str, split: str, mode: str) -> None:
    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    prereg_data, _ = load_toml(PREREG_E3A3_PATH)
    start, end = split_dates(prereg_data)[split]
    market_cfg = load_config().market
    paths = cache_splits(
        Path(private), market_cfg, split_dates(prereg_data), Path(private) / "synthetic" / "cache"
    )
    CTX.update(
        gcfg=gcfg,
        prices=load_split(paths[split], market_cfg, split, start, end),
        calendar=load_calendar(),
        v2=load_engine_config(SCORE_V2_PATH),
        prereg=load_prereg(),
        mode=mode,
    )
    if mode == "v3":
        CTX["v3"] = load_engine_config(SCORE_V3_PATH)


def _same(a, b) -> bool:
    if a is None or b is None or (isinstance(b, float) and math.isnan(b)):
        return (a is None) and (b is None or (isinstance(b, float) and math.isnan(b)))
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return float(a) == float(b)


def run_trader(job: tuple) -> dict:
    """``job``: (trader id, starting balance, trade rows, stored feature row or None). Only the
    trade rows and the balance reach the engine."""
    trader_id, balance, rows, stored = job
    history = history_from_trades(rows, balance, CTX["prices"], CTX["gcfg"])
    if CTX["mode"] == "grid":
        ev = evaluate(history, CTX["prices"], CTX["calendar"], CTX["v2"])
        diffs = 0
        for name, f in ev.features.items():
            diffs += not _same(f.value, stored[f"f_{name}"])
        for name, d in ev.detectors.items():
            diffs += not _same(d.flag, stored[f"d_{name}_flag"])
            diffs += not _same(d.strength, stored[f"d_{name}_strength"])
        settings = base_settings(CTX["v2"].detectors, CTX["prereg"])
        flags = candidate_flags(ev.derived, settings, CTX["prereg"])
        return {"trader_id": trader_id, "diffs": diffs, "flags": flags}
    v3 = CTX["v3"]
    ev = evaluate(history, CTX["prices"], CTX["calendar"], v3)
    score = rule_score(ev.features, ev.detectors, len(history.trades), v3.score, v3.minimum)
    again = run_detectors(ev.derived, v3.detectors, v3.features)
    out = {"trader_id": trader_id, "trades": len(history.trades)}
    for name, d in ev.detectors.items():
        out[f"d_{name}_flag"] = d.flag
        out[f"d_{name}_strength"] = d.strength
        out[f"d_{name}_episodes"] = d.episodes
        out[f"d_{name}_same"] = again[name].flag == d.flag
    for name, f in ev.features.items():
        out[f"f_{name}"] = (
            f.value if isinstance(f.value, str) or f.value is None else float(f.value)
        )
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
    return out


def jobs_for(folder: Path, split: str, with_features: bool):
    traders = pd.read_parquet(folder / f"{split}_traders.parquet")
    trades = pd.read_parquet(folder / f"{split}_trades.parquet")
    features = pd.read_parquet(folder / f"{split}_features.parquet") if with_features else None
    stored = features.set_index("trader_id").to_dict("index") if with_features else {}
    by_trader = {k: g.drop(columns="trader_id").to_dict("records") for k, g in
                 trades.groupby("trader_id", sort=False)}  # fmt: skip
    jobs = [
        (
            r.trader_id,
            float(r.account_size),
            by_trader.get(r.trader_id, []),
            stored.get(r.trader_id),
        )  # fmt: skip
        for r in traders.itertuples()
    ]
    jobs.sort(key=lambda j: -len(j[2]))  # long histories first: better load balance
    return traders, jobs


def run_pool(private: Path, split: str, mode: str, jobs: list, processes: int, log: Path):
    out, started, last = [], time.time(), 0.0
    with Pool(processes, initializer=init_worker, initargs=(str(private), split, mode)) as pool:
        for k, result in enumerate(pool.imap_unordered(run_trader, jobs, chunksize=4), 1):
            out.append(result)
            if time.time() - last > 30 or k == len(jobs):
                last = time.time()
                with log.open("a", encoding="utf-8") as fh:
                    fh.write(f"{time.strftime('%H:%M:%S')}  {mode} {split} {k}/{len(jobs)}  "
                             f"{(last - started) / 60:.1f} min\n")  # fmt: skip
                    fh.flush()
    return out


# --- commands ------------------------------------------------------------------------------------


def cmd_grid(private: Path, processes: int) -> None:
    folder = private / "synthetic" / DATASET
    out_dir = folder / "e3b"
    out_dir.mkdir(exist_ok=True)
    traders, jobs = jobs_for(folder, "train", with_features=True)
    results = run_pool(private, "train", "grid", jobs, processes, out_dir / "progress.log")
    by_id = {r["trader_id"]: r for r in results}
    order = list(traders["trader_id"])
    diffs = sum(r["diffs"] for r in results)
    records = []
    for name in DETECTORS:
        n = len(by_id[order[0]]["flags"][name])
        for k in range(n):
            records.append(
                pd.Series(
                    [by_id[t]["flags"][name][k] for t in order], index=order, name=f"{name}#{k}"
                )  # fmt: skip
            )
    flags = pd.concat(records, axis=1)
    flags.index.name = "trader_id"
    flags.reset_index().to_parquet(out_dir / "train_candidate_flags.parquet", index=False)
    truth_table(traders).reset_index().to_parquet(out_dir / "train_truth.parquet", index=False)
    summary = {"traders": len(order), "rebuild_differences": diffs,
               "traders_with_differences": sum(r["diffs"] > 0 for r in results),
               "candidates": {n: int(flags.columns.str.startswith(n + "#").sum())
                              for n in DETECTORS}}  # fmt: skip
    (out_dir / "grid_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary))


def grid_metrics(prereg: dict, flags: pd.DataFrame, truth_df: pd.DataFrame, name: str,
                 bursts: list[dict] | None = None) -> list[dict]:  # fmt: skip
    combos = candidates(prereg, name)
    if name == "tilt":
        all_bursts = candidates(prereg, "overtrading")
        combos_all = [{**b, **c} for b in all_bursts for c in combos]
        keep = [i for i, c in enumerate(combos_all) if {k: c[k] for k in BURST_KEYS} in bursts]
        combos = [combos_all[i] for i in keep]
        columns = [f"tilt#{i}" for i in keep]
    else:
        columns = [f"{name}#{i}" for i in range(len(combos))]
    rows = []
    for k, (c, col) in enumerate(zip(combos, columns, strict=True)):
        m = metrics(truth_df[name].to_numpy(), flags[col].to_numpy())
        rows.append({"detector": name, "candidate": k, "column": col, "values": c, **m})
    return rows


def cmd_select(private: Path) -> dict:
    out_dir = private / "synthetic" / DATASET / "e3b"
    prereg = load_prereg()
    flags = pd.read_parquet(out_dir / "train_candidate_flags.parquet").set_index("trader_id")
    truth_df = pd.read_parquet(out_dir / "train_truth.parquet").set_index("trader_id")
    flags = flags.loc[truth_df.index]
    chosen, table = {}, []
    for name in prereg["selection"]["order"]:
        bursts = None
        if name == "tilt":
            bursts = [{k: chosen["overtrading"]["values"][k] for k in BURST_KEYS}]
        rows = grid_metrics(prereg, flags, truth_df, name, bursts)
        k, how = select(rows, prereg["selection"]["fpr_max"])
        values = dict(rows[k]["values"])
        if name == "tilt":
            values = {key: v for key, v in values.items() if key not in BURST_KEYS}
        chosen[name] = {"values": values, "how": how,
                        **{m: rows[k][m] for m in ("precision", "recall", "f1", "fpr", "tp",
                                                  "fp", "fn", "tn", "flagged")}}  # fmt: skip
        for r in rows:
            r["chosen"] = r["candidate"] == k
            r["label"] = candidate_label(r["values"])
        table += rows
    pd.DataFrame(table).drop(columns="values").to_csv(out_dir / "train_grid_metrics.csv",
                                                      index=False)  # fmt: skip
    prevalence = {n: float(truth_df[n].mean()) for n in DETECTORS}
    result = {"chosen": chosen, "prevalence_train": prevalence}
    (out_dir / "selection.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


def cmd_v3(private: Path, processes: int) -> None:
    folder = private / "synthetic" / DATASET
    out_dir = folder / "e3b"
    v3 = load_engine_config(SCORE_V3_PATH)
    for split in ("train", "validation"):
        traders, jobs = jobs_for(folder, split, with_features=False)
        results = run_pool(private, split, "v3", jobs, processes, out_dir / "progress.log")
        df = pd.DataFrame(results).set_index("trader_id").loc[traders["trader_id"]].reset_index()
        df.to_parquet(out_dir / f"{split}_v3.parquet", index=False)
        if split == "validation":
            truth_table(traders).reset_index().to_parquet(
                out_dir / "validation_truth.parquet", index=False
            )
        print(split, len(df), "rows; engine re-run agrees:",
              int(df.filter(regex=r"^d_.*_same$").all(axis=1).sum()))  # fmt: skip
    (out_dir / "v3_summary.json").write_text(
        json.dumps({"score_config": v3.version, "sha256": v3.sha256}, indent=2), encoding="utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["grid", "select", "v3"])
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    private = private_dir()
    if args.command == "grid":
        cmd_grid(private, args.processes)
    elif args.command == "select":
        cmd_select(private)
    else:
        cmd_v3(private, args.processes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
