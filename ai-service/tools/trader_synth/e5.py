"""Step E5 (preregistration E5-weak-points-v1, A9): weak points evaluated once on the planted
behaviours of the stored E4d robustness set and on the E3a3 validation split. Evaluation only:
nothing is fitted or changed; weak points never change the score, type, band or grade.

    python -m tools.trader_synth.e5 run [--processes 12]

The E4d set is read as stored (manifest and file hashes checked, nothing regenerated); each
variant's history is rebuilt as in step E4e and checked against the stored features. Per-trader
results go to <private>/synthetic/e5/ (never committed); only aggregates leave this module.
THE TEST SPLIT IS NOT READ.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import sys
import time
import tomllib
from pathlib import Path

import pandas as pd

from app.trader.engine.report_v3 import VALIDATION_STATUS
from app.trader.engine.score import rule_score
from app.trader.final_score import feature_values
from tools.trader_synth import classifier as C
from tools.trader_synth import e4e as E
from tools.trader_synth import robustness as R
from tools.trader_synth.weak_points_e5 import MAX_MONEY, analyse

CONFIG = Path(__file__).resolve().parent / "config"
PREREG_E5_PATH = CONFIG / "preregistration_E5.toml"
PREREG_E5_SHA256 = "193767f5d24f65ae9d0ee921528407c27962d95b96e23a121b0044a8cc9dd6c0"
SPLIT = "validation"
CAREFUL = ("conservative", "disciplined")
BEHAVIOURS = ("H2", "H3", "H4", "H6")
FIGURES = ("money_impact_by_segment", "bh_funnel", "planted_recall", "weak_points_by_archetype",
           "what_if_example")  # fmt: skip


def load_prereg(path: Path = PREREG_E5_PATH) -> dict:
    if E._lf_sha256(path) != PREREG_E5_SHA256:
        raise ValueError("preregistration_E5.toml differs from the registered file")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def out_dir(private: Path) -> Path:
    path = private / "synthetic" / "e5"
    path.mkdir(parents=True, exist_ok=True)
    return path


def segment_type(segment_id: str) -> str:
    return segment_id.split(":")[0]


# --- one history ----------------------------------------------------------------------------------


def assess(history) -> tuple[dict, dict, list[dict]]:
    """(summary row, whole-history features, kept segment rows) through the route's functions."""
    from app.trader.engine import evaluate

    ctx = R.CTX
    cfg = ctx["engine"]
    started = time.perf_counter()
    ev = evaluate(history, ctx["market"].prices, ctx["calendar"], cfg)
    n = len(history.trades)
    score = rule_score(ev.features, ev.detectors, n, cfg.score, cfg.minimum)
    a = analyse(ev, score if score.total is not None else None, cfg, VALIDATION_STATUS)
    reported = a.money[:MAX_MONEY]
    refs = set()
    for w in reported:
        refs |= {f"detector:{d}" for d in w["detectors"]}
        refs |= {f"segment:{s['segment']}" for s in w["segments"]}
    tested = a.tested
    row = {
        "trades": n, "status": a.status, "segments_status": a.segments_status,
        "money_all": len(a.money), "money_reported": len(reported), "rule_reported": len(a.rule),
        "refs": "|".join(sorted(refs)),
        "eligible": len(tested), "below_rest": sum(s.below for s in tested),
        "raw_significant": sum(s.below and s.p_value <= 0.10 for s in tested),
        "bh_significant": sum(s.below and s.bh for s in tested),
        "kept": sum(s.status == "kept" for s in tested),
        "dropped_not_stable": sum(s.status == "not_stable" for s in tested),
        "detector_weak_points": sum(w["kind"] == "detector" for w in a.money),
        "top_skip": bool(reported and reported[0]["what_if"]["skip"] is not None),
        "seconds": time.perf_counter() - started,
    }  # fmt: skip
    kept = [{"segment": s.id, "type": segment_type(s.id), "impact": s.impact,
             "start": history.starting_balance} for s in tested if s.status == "kept"]  # fmt: skip
    return row, feature_values(ev.features), kept


def robustness_job(job: tuple) -> dict:
    from tools.trader_synth.generator import Trader, history_from_trades, rng_for

    spec, label, rows, stored = job
    ctx = R.CTX
    balance = Trader(spec, ctx["gcfg"], ctx["market"], rng_for(spec)).start_balance
    clean_rows = [{k: v for k, v in r.items() if k != "h"} for r in rows]
    history = history_from_trades(clean_rows, balance, ctx["market"].prices, ctx["gcfg"])
    row, whole, _ = assess(history)
    codes = [str(r.get("h") or "").split(",") for r in rows]
    beh = load_prereg()["evaluation"]["behaviours"]
    touched = {f"touched_{b}": sum(any(c in beh[b]["touched_codes"] for c in cs) for cs in codes)
               for b in BEHAVIOURS}  # fmt: skip
    return {**label, **row, **touched, "features_match": E.same_features(whole, stored)}


def validation_job(job: tuple) -> dict:
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows, label = job
    history = history_from_trades(rows, balance, R.CTX["market"].prices, R.CTX["gcfg"])
    row, _, kept = assess(history)
    return {"trader_id": trader_id, **label, **row,
            "kept_segments": json.dumps(kept)}  # fmt: skip


def robustness_jobs(folder: Path) -> list[tuple]:
    specs = {s.index: s for s in R.plan(R.load_prereg())}
    v = pd.read_parquet(folder / "variants.parquet")
    f = pd.read_parquet(folder / "features.parquet").set_index(["trader_id", "severity"])
    trades = pd.read_parquet(folder / "trades.parquet")
    groups = {k: g.drop(columns=["trader_id", "severity"]).to_dict("records")
              for k, g in trades.groupby(["trader_id", "severity"], sort=False)}  # fmt: skip
    jobs = []
    for r in v[v.trades >= 10].itertuples():
        label = {"trader_id": r.trader_id, "index": int(r.index), "severity": r.severity,
                 "archetype": r.archetype, "drift": bool(r.drift)}  # fmt: skip
        jobs.append((specs[int(r.index)], label, groups[(r.trader_id, r.severity)],
                     f.loc[(r.trader_id, r.severity)].to_dict()))  # fmt: skip
    jobs.sort(key=lambda j: -len(j[2]))
    return jobs


def validation_jobs(private: Path) -> list[tuple]:
    folder = C.dataset_dir(private)
    traders = C.read_table(folder, SPLIT, "traders").set_index("trader_id")
    _, jobs = C.jobs_for(folder, SPLIT)
    out = []
    for trader_id, balance, rows, _ in jobs:
        if len(rows) >= 10:
            t = traders.loc[trader_id]
            out.append((trader_id, balance, rows, {"kind": t["kind"], "first": t["first"]}))
    return out


def cmd_run(private: Path, processes: int = 12, log=print) -> dict:
    load_prereg()
    folder = E.robustness_folder(private, E.load_prereg())
    started = time.perf_counter()
    rob = E.run_pool(robustness_job, robustness_jobs(folder), private, processes, log)
    rob = rob.sort_values(["index", "severity"]).reset_index(drop=True)
    val = E.run_pool(validation_job, validation_jobs(private), private, processes, log)
    val = val.sort_values("trader_id").reset_index(drop=True)
    out = out_dir(private)
    rob.to_parquet(out / "weak_robustness.parquet", index=False)
    val.to_parquet(out / "weak_validation.parquet", index=False)
    return {"robustness": len(rob), "validation": len(val),
            "features_match": int(rob.features_match.sum()),
            "minutes": round((time.perf_counter() - started) / 60, 1)}  # fmt: skip


# --- metrics (aggregates only) --------------------------------------------------------------------


def matches(refs: str, patterns: list[str]) -> bool:
    have = [r for r in str(refs or "").split("|") if r]
    return any(fnmatch.fnmatchcase(r, p) for r in have for p in patterns)


def planted_rows(rob: pd.DataFrame, prereg: dict) -> list[dict]:
    beh = prereg["evaluation"]["behaviours"]
    clean = rob[rob.severity == "clean"].set_index("index")
    heavy = rob[(rob.severity == "heavy") & ~rob.drift]
    rows = []
    for group, archetypes in (("careful types", CAREFUL), ("all archetypes", None)):
        h = heavy if archetypes is None else heavy[heavy.archetype.isin(archetypes)]
        for b in BEHAVIOURS:
            t = h[f"touched_{b}"]
            ok = (h.trades >= 30) & (t >= 10) & (t >= 0.05 * h.trades) & (h.trades - t >= 10)
            e = h[ok]
            twins = clean.reindex(e["index"])
            hit = [matches(r, beh[b]["matches"]) for r in e.refs]
            false = [matches(r, beh[b]["matches"]) for r in twins.refs.fillna("")]
            rows.append(
                {
                    **E.rate_row(
                        sum(hit), len(e), group=group, behaviour=b, measure="recall (heavy)"
                    ),
                    "variants_heavy": int(len(h)),
                }
            )
            rows.append({**E.rate_row(sum(false), len(twins), group=group, behaviour=b,
                                      measure="false rate (clean twins)"),
                         "variants_heavy": int(len(h))})  # fmt: skip
    return rows


def expectations(planted: list[dict]) -> list[dict]:
    out = []
    for b in BEHAVIOURS:
        rec = next(r for r in planted if r["group"] == "careful types" and r["behaviour"] == b
                   and r["measure"].startswith("recall"))  # fmt: skip
        fal = next(r for r in planted if r["group"] == "careful types" and r["behaviour"] == b
                   and r["measure"].startswith("false"))  # fmt: skip
        out.append({"behaviour": b, "n": rec["n"], "recall": rec["rate"], "false_rate": fal["rate"],
                    "e1_false_rate_le_10pct": None if fal["rate"] is None
                    else bool(fal["rate"] <= 0.10),
                    "e2_recall_above_false": None if rec["rate"] is None or fal["rate"] is None
                    else bool(rec["rate"] > fal["rate"])})  # fmt: skip
    return out


def archetype_rows(val: pd.DataFrame) -> list[dict]:
    rows = []
    from app.trader.classifier import CLASSES

    groups = [(a, val[(val.kind == "pure") & (val["first"] == a)]) for a in CLASSES]
    groups.append(("blends", val[val.kind == "blend"]))
    groups.append(("all", val))
    for name, s in groups:
        rows.append(
            {
                "group": name,
                "traders": int(len(s)),
                "mean_money_reported": float(s.money_reported.mean()),
                "mean_money_all": float(s.money_all.mean()),
                "share_none": float((s.money_reported == 0).mean()),
                "mean_rule_reported": float(s.rule_reported.mean()),
                "segments_tested_share": float((s.segments_status == "tested").mean()),
            }
        )
    return rows


def funnel_rows(val: pd.DataFrame) -> list[dict]:
    t = val[val.segments_status == "tested"]
    steps = [("eligible segments", int(t.eligible.sum())),
             ("below the rest", int(t.below_rest.sum())),
             ("significant before BH (p <= 0.10)", int(t.raw_significant.sum())),
             ("significant after BH (q = 0.10)", int(t.bh_significant.sum())),
             ("kept after the stability rule", int(t.kept.sum()))]  # fmt: skip
    raw, bh, kept = steps[2][1], steps[3][1], steps[4][1]
    rows = [{"step": s, "segments": v, "traders": int(len(t))} for s, v in steps]
    rows.append(
        {
            "step": "share dropped by BH (of significant before BH)",
            "segments": raw - bh,
            "traders": int(len(t)),
            "share": (raw - bh) / raw if raw else None,
        }
    )
    rows.append(
        {
            "step": "share dropped by the stability rule (of significant after BH)",
            "segments": bh - kept,
            "traders": int(len(t)),
            "share": (bh - kept) / bh if bh else None,
        }
    )
    return rows


def impact_rows(val: pd.DataFrame) -> list[dict]:
    kept = [dict(k, kind=r.kind) for r in val.itertuples() for k in json.loads(r.kept_segments)]
    if not kept:
        return []
    k = pd.DataFrame(kept)
    k["share"] = k.impact / k.start
    rows = []
    for typ, g in k.groupby("type"):
        rows.append(
            {
                "segment_type": typ,
                "weak_points": int(len(g)),
                "impact_median": float(g.impact.median()),
                "impact_p25": float(g.impact.quantile(0.25)),
                "impact_p75": float(g.impact.quantile(0.75)),
                "share_of_start_median": float(g.share.median()),
            }
        )
    return sorted(rows, key=lambda r: r["share_of_start_median"])


def example_trader(val: pd.DataFrame) -> str:
    """The what-if example (fixed rule): the first pure validation trader, by id, with 100 to 400
    trades whose top reported weak point has a skip what-if."""
    ok = val[(val.kind == "pure") & val.top_skip & val.trades.between(100, 400)]
    return str(ok.sort_values("trader_id").trader_id.iloc[0])


def equity_curves(history, drop: set) -> tuple[list, list, list]:
    """Balance after each close (start + cash flows to date + closed net), with and without the
    dropped trades, on the full history's close times. For figures only."""
    flows = sorted(history.cash_flows, key=lambda f: f.time)
    order = sorted(history.trades, key=lambda t: (t.close_time, t.trade_id))
    times, before, after = [], [], []
    b = a = history.starting_balance or 0.0
    k = 0
    for t in order:
        while k < len(flows) and flows[k].time <= t.close_time:
            b += flows[k].amount
            a += flows[k].amount
            k += 1
        b += t.net_pnl
        if t.trade_id not in drop:
            a += t.net_pnl
        times.append(t.close_time)
        before.append(b)
        after.append(a)
    return times, before, after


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
