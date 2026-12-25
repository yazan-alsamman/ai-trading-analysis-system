"""Step E5d (preregistration E5d-model-explanations-v1, A3): the model-explanation selection,
evaluated once, E5c vs E5d side by side, on the E3a3 validation split and the stored E4d
robustness set. Both selections are computed in the same pass from the same contributions and
money weak points (E5c's rule frozen in ``e5c.model_items_e5c``). Evaluation only: nothing is
fitted or changed.

    python -m tools.trader_synth.e5d run [--processes 12]

Per-trader results go to <private>/synthetic/e5d/ (never committed); only aggregates leave this
module. THE TEST SPLIT IS NOT READ.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import tomllib
from collections import Counter
from pathlib import Path

import pandas as pd

from app.trader.engine.report_v3 import VALIDATION_STATUS
from app.trader.engine.score import rule_score
from app.trader.weak_points import analyse, fill, references
from tools.trader_synth import e4e as E
from tools.trader_synth import e5 as E5
from tools.trader_synth import e5c as E5C
from tools.trader_synth import robustness as R

CONFIG = Path(__file__).resolve().parent / "config"
PREREG_E5D_PATH = CONFIG / "preregistration_E5d.toml"
PREREG_E5D_SHA256 = "a040ee3df02570e84efd22db8c07ba6640463916b471b529cf4fa9b4de2a83eb"
RULES = ("e5c", "e5d")
FIGURES = ("model_share_by_archetype", "group_frequency")


def load_prereg(path: Path = PREREG_E5D_PATH) -> dict:
    if E._lf_sha256(path) != PREREG_E5D_SHA256:
        raise ValueError("preregistration_E5d.toml differs from the registered file")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def out_dir(private: Path) -> Path:
    path = private / "synthetic" / "e5d"
    path.mkdir(parents=True, exist_ok=True)
    return path


def assess(history) -> dict:
    from app.trader.engine import evaluate

    ctx = R.CTX
    cfg = ctx["engine"]
    started = time.perf_counter()
    ev = evaluate(history, ctx["market"].prices, ctx["calendar"], cfg)
    n = len(history.trades)
    score = rule_score(ev.features, ev.detectors, n, cfg.score, cfg.minimum)
    a = analyse(ev, score if score.total is not None else None, cfg, VALIDATION_STATUS,
                ctx["layer_b"])  # fmt: skip
    money_refs = references(a.money[:5])
    e5c_model = E5C.model_items_e5c(a.contributions, money_refs, ev.features)
    selections = {"e5c": (e5c_model, fill(a.money, e5c_model)), "e5d": (a.model, a.items)}
    row = {"trades": n, "status": a.status, "money_reported": min(len(a.money), 5),
           "refs": "|".join(sorted(references(a.items)))}  # fmt: skip
    for rule, (model, items) in selections.items():
        reported = [w["group"] for w in items if w["kind"] == "model"]
        row.update(
            {
                f"{rule}_items": len(items),
                f"{rule}_model_reported": len(reported),
                f"{rule}_model_all": len(model),
                f"{rule}_groups": "|".join(reported),
            }
        )
    row["seconds"] = time.perf_counter() - started
    return row


def robustness_job(job: tuple) -> dict:
    from tools.trader_synth.generator import Trader, history_from_trades, rng_for

    spec, label, rows, stored = job
    ctx = R.CTX
    balance = Trader(spec, ctx["gcfg"], ctx["market"], rng_for(spec)).start_balance
    clean_rows = [{k: v for k, v in r.items() if k != "h"} for r in rows]
    history = history_from_trades(clean_rows, balance, ctx["market"].prices, ctx["gcfg"])
    row = assess(history)
    codes = [str(r.get("h") or "").split(",") for r in rows]
    beh = E5C.load_prereg()["evaluation"]["behaviours"]
    touched = {f"touched_{b}": sum(any(c in beh[b]["touched_codes"] for c in cs) for cs in codes)
               for b in E5C.BEHAVIOURS}  # fmt: skip
    return {**label, **row, **touched}


def validation_job(job: tuple) -> dict:
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows, label = job
    history = history_from_trades(rows, balance, R.CTX["market"].prices, R.CTX["gcfg"])
    return {"trader_id": trader_id, **label, **assess(history)}


def cmd_run(private: Path, processes: int = 12, log=print) -> dict:
    load_prereg()
    folder = E.robustness_folder(private, E.load_prereg())
    started = time.perf_counter()
    rob = E.run_pool(robustness_job, E5.robustness_jobs(folder), private, processes, log)
    rob = rob.sort_values(["index", "severity"]).reset_index(drop=True)
    val = E.run_pool(validation_job, E5.validation_jobs(private), private, processes, log)
    val = val.sort_values("trader_id").reset_index(drop=True)
    out = out_dir(private)
    rob.to_parquet(out / "model_robustness.parquet", index=False)
    val.to_parquet(out / "model_validation.parquet", index=False)
    return {"robustness": len(rob), "validation": len(val),
            "minutes": round((time.perf_counter() - started) / 60, 1)}  # fmt: skip


# --- metrics (aggregates only) --------------------------------------------------------------------


def archetype_rows(val: pd.DataFrame) -> list[dict]:
    from app.trader.classifier import CLASSES

    groups = [(a, val[(val.kind == "pure") & (val["first"] == a)]) for a in CLASSES]
    groups += [("blends", val[val.kind == "blend"]), ("all", val)]
    rows = []
    for name, s in groups:
        row = {"group": name, "traders": int(len(s))}
        for rule in RULES:
            row[f"{rule}_share_with_model"] = float((s[f"{rule}_model_reported"] > 0).mean())
            row[f"{rule}_share_none"] = float((s[f"{rule}_items"] == 0).mean())
            row[f"{rule}_mean_items"] = float(s[f"{rule}_items"].mean())
        rows.append(row)
    return rows


def group_rows(val: pd.DataFrame) -> list[dict]:
    counts = {rule: Counter(g for s in val[f"{rule}_groups"] for g in s.split("|") if g)
              for rule in RULES}  # fmt: skip
    names = sorted(set(counts["e5c"]) | set(counts["e5d"]),
                   key=lambda k: (-counts["e5d"][k], -counts["e5c"][k], k))  # fmt: skip
    n = len(val)
    return [{"group": k, "e5c_traders": counts["e5c"][k], "e5c_share": counts["e5c"][k] / n,
             "e5d_traders": counts["e5d"][k], "e5d_share": counts["e5d"][k] / n}
            for k in names]  # fmt: skip


def tier_rows(val: pd.DataFrame) -> list[dict]:
    return [
        {
            "rule": rule,
            "reported_items": int(val[f"{rule}_items"].sum()),
            "money_items": int(val.money_reported.sum()),
            "model_items": int(val[f"{rule}_model_reported"].sum()),
        }
        for rule in RULES
    ]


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
