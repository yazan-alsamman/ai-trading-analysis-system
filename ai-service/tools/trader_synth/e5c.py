"""Step E5c (preregistration E5c-weak-points-v2, A11): the decision-78 weak points, Layer B
contributions and the two what-if rules, evaluated once on the planted behaviours of the stored
E4d robustness set and on the E3a3 validation split. Evaluation only: nothing is fitted or
changed; weak points never change the score, type, band or grade.

    python -m tools.trader_synth.e5c run [--processes 12]

Reuses step E5's job builders (the E4d set as stored, manifest and file hashes checked; each
variant rebuilt and checked against the stored features). Per-trader results go to
<private>/synthetic/e5c/ (never committed); only aggregates leave this module. The E5 tool and
its frozen rules stay as registered, for the side-by-side table.
THE TEST SPLIT IS NOT READ.
"""

from __future__ import annotations

import argparse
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
from app.trader.weak_points import (
    BH_Q,
    MODEL,
    MODEL_MAPPING,
    MODEL_WORDING,
    analyse,
    matches,
    what_if_rules,
)
from tools.trader_synth import e4e as E
from tools.trader_synth import e5 as E5
from tools.trader_synth import robustness as R

CONFIG = Path(__file__).resolve().parent / "config"
PREREG_E5C_PATH = CONFIG / "preregistration_E5c.toml"
PREREG_E5C_SHA256 = "157181848da0e09b0a35ec222c155e7eb4aadf23448be6c6a09b49e6c6fd1b3d"
SPLIT = E5.SPLIT
CAREFUL = E5.CAREFUL
BEHAVIOURS = E5.BEHAVIOURS
RULES = ("fixed_1pct_risk", "no_trade_30min_after_loss")
FIGURES = ("segment_funnel_e5_vs_e5c", "planted_e5_vs_e5c", "layer_b_contributions",
           "what_if_distribution", "what_if_example")  # fmt: skip


# E5c's A7 selection, frozen here (step E5d replaced it at run time): groups at or below
# -0.25 log-odds, most negative first, with the mapping skip
MODEL_THRESHOLD = -0.25


def model_items_e5c(contrib: dict | None, refs: set[str], features: dict) -> list[dict]:
    out = []
    if contrib is None:
        return out
    for g in contrib["groups"]:
        if g["contribution"] > MODEL_THRESHOLD:
            continue
        if any(matches(ref, MODEL_MAPPING.get(g["group"], ())) for ref in refs):
            continue
        value = features.get(g["group"])
        out.append({"id": f"model:{g['group']}", "kind": MODEL, "tier": MODEL,
                    "advice_key": f"model_{g['group']}", "title": f"{g['group']} {MODEL_WORDING}",
                    "group": g["group"], "contribution": g["contribution"],
                    "value": getattr(value, "value", value)})  # fmt: skip
    return out


def load_prereg(path: Path = PREREG_E5C_PATH) -> dict:
    if E._lf_sha256(path) != PREREG_E5C_SHA256:
        raise ValueError("preregistration_E5c.toml differs from the registered file")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def out_dir(private: Path) -> Path:
    path = private / "synthetic" / "e5c"
    path.mkdir(parents=True, exist_ok=True)
    return path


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
    a = analyse(ev, score if score.total is not None else None, cfg, VALIDATION_STATUS,
                ctx["layer_b"], select=model_items_e5c)  # fmt: skip
    wi = {r["rule"]: r for r in what_if_rules(ev, cfg.features)}
    items = a.items
    refs = set()
    for w in items:
        refs |= {f"detector:{d}" for d in w.get("detectors", ())}
        refs |= {f"segment:{s['segment']}" for s in w.get("segments", ())}
    tested = a.tested
    row = {
        "trades": n, "status": a.status, "segments_status": a.segments_status,
        "start": a.start, "money_all": len(a.money),
        "money_reported": sum(w["kind"] != "model" for w in items),
        "model_reported": sum(w["kind"] == "model" for w in items),
        "model_all": len(a.model), "items": len(items), "rule_reported": len(a.rule),
        "refs": "|".join(sorted(refs)),
        "tiers": "|".join(w["tier"] for w in items),
        "eligible": len(tested), "below_rest": sum(s.below for s in tested),
        "raw_significant": sum(s.below and s.p_value <= BH_Q for s in tested),
        "bh_significant": sum(s.below and s.bh for s in tested),
        "kept": sum(s.status == "kept" for s in tested),
        "kept_large": a.kept_segments_large,
        "dropped_not_stable": sum(s.status == "not_stable" for s in tested),
        "dropped_large": len(a.dropped_large),
        "dropped_large_detectors": sum(i.startswith("detector:") for i in a.dropped_large),
        "detector_weak_points": sum(w["kind"] == "detector" for w in a.money),
        "r_excluded": a.r_excluded,
        "contributions": json.dumps(None if a.contributions is None else
                                    {g["group"]: g["contribution"]
                                     for g in a.contributions["groups"]}),
        "seconds": time.perf_counter() - started,
    }  # fmt: skip
    for k, rule in enumerate(RULES, 1):
        r = wi[rule]
        row.update({f"w{k}_status": r["status"], f"w{k}_affected": r["trades_affected"],
                    f"w{k}_net_before": r["net_pnl_before"], f"w{k}_net_after": r["net_pnl_after"],
                    f"w{k}_dd_before": r["max_drawdown_before"],
                    f"w{k}_dd_after": r["max_drawdown_after"]})  # fmt: skip
    row["w1_no_risk"] = wi[RULES[0]].get("trades_unchanged_no_risk")
    kept = [{"segment": s.id, "type": E5.segment_type(s.id), "net_pnl": s.net_pnl,
             "start": a.start} for s in tested if s.status == "kept"]  # fmt: skip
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
    return {"trader_id": trader_id, **label, **row, "kept_segments": json.dumps(kept)}


def cmd_run(private: Path, processes: int = 12, log=print) -> dict:
    load_prereg()
    folder = E.robustness_folder(private, E.load_prereg())
    started = time.perf_counter()
    rob = E.run_pool(robustness_job, E5.robustness_jobs(folder), private, processes, log)
    rob = rob.sort_values(["index", "severity"]).reset_index(drop=True)
    val = E.run_pool(validation_job, E5.validation_jobs(private), private, processes, log)
    val = val.sort_values("trader_id").reset_index(drop=True)
    out = out_dir(private)
    rob.to_parquet(out / "weak_robustness.parquet", index=False)
    val.to_parquet(out / "weak_validation.parquet", index=False)
    return {"robustness": len(rob), "validation": len(val),
            "features_match": int(rob.features_match.sum()),
            "minutes": round((time.perf_counter() - started) / 60, 1)}  # fmt: skip


# --- metrics (aggregates only) --------------------------------------------------------------------


def planted_rows(rob: pd.DataFrame, prereg: dict) -> list[dict]:
    """A11: heavy variants without drift, >= 30 trades, >= 15 touched and >= 10 untouched; a
    match is a reported weak point holding a listed segment or detector."""
    beh = prereg["evaluation"]["behaviours"]
    clean = rob[rob.severity == "clean"].set_index("index")
    heavy = rob[(rob.severity == "heavy") & ~rob.drift]
    rows = []
    for group, archetypes in (("careful types", CAREFUL), ("all archetypes", None)):
        h = heavy if archetypes is None else heavy[heavy.archetype.isin(archetypes)]
        for b in BEHAVIOURS:
            t = h[f"touched_{b}"]
            e = h[(h.trades >= 30) & (t >= 15) & (h.trades - t >= 10)]
            twins = clean.reindex(e["index"])
            hit = [E5.matches(r, beh[b]["matches"]) for r in e.refs]
            false = [E5.matches(r, beh[b]["matches"]) for r in twins.refs.fillna("")]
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
    return E5.expectations(planted)


def archetype_rows(val: pd.DataFrame) -> list[dict]:
    from app.trader.classifier import CLASSES

    groups = [(a, val[(val.kind == "pure") & (val["first"] == a)]) for a in CLASSES]
    groups += [("blends", val[val.kind == "blend"]), ("all", val)]
    return [{"group": name, "traders": int(len(s)),
             "mean_items": float(s["items"].mean()),
             "mean_money_reported": float(s.money_reported.mean()),
             "mean_model_reported": float(s.model_reported.mean()),
             "share_none": float((s["items"] == 0).mean()),
             "share_no_money": float((s.money_reported == 0).mean()),
             "share_with_model": float((s.model_reported > 0).mean()),
             "mean_rule_reported": float(s.rule_reported.mean())}
            for name, s in groups]  # fmt: skip


def funnel_rows(val: pd.DataFrame) -> list[dict]:
    t = val[val.segments_status == "tested"]
    steps = [("eligible segments", int(t.eligible.sum())),
             ("below the rest", int(t.below_rest.sum())),
             ("significant before BH (p <= 0.05)", int(t.raw_significant.sum())),
             ("significant after BH (q = 0.05)", int(t.bh_significant.sum())),
             ("kept after the stability rule", int(t.kept.sum())),
             ("kept after the -1% rule", int(t.kept_large.sum()))]  # fmt: skip
    rows = [{"step": s, "segments": v, "traders": int(len(t))} for s, v in steps]
    pairs = [("BH (of significant before BH)", 2, 3), ("the stability rule (of after BH)", 3, 4),
             ("the -1% rule (of kept)", 4, 5)]  # fmt: skip
    for name, i, j in pairs:
        a, b = steps[i][1], steps[j][1]
        rows.append({"step": f"share dropped by {name}", "segments": a - b,
                     "traders": int(len(t)), "share": (a - b) / a if a else None})  # fmt: skip
    return rows


def e5_funnel(e5_val: pd.DataFrame) -> list[dict]:
    t = e5_val[e5_val.segments_status == "tested"]
    return [{"step": s, "segments": int(v)} for s, v in (
        ("eligible segments", t.eligible.sum()), ("below the rest", t.below_rest.sum()),
        ("significant before BH", t.raw_significant.sum()),
        ("significant after BH", t.bh_significant.sum()),
        ("kept after the stability rule", t.kept.sum()))]  # fmt: skip


def contribution_rows(val: pd.DataFrame) -> list[dict]:
    rows = [json.loads(c) for c in val.contributions if c and json.loads(c)]
    if not rows:
        return []
    df = pd.DataFrame(rows)
    out = [
        {
            "group": g,
            "mean": float(df[g].mean()),
            "p10": float(df[g].quantile(0.10)),
            "p90": float(df[g].quantile(0.90)),
            "share_at_or_below_threshold": float((df[g] <= -0.25).mean()),
        }
        for g in df.columns
    ]
    return sorted(out, key=lambda r: r["mean"])


def what_if_rows(val: pd.DataFrame) -> list[dict]:
    rows = []
    for k, rule in enumerate(RULES, 1):
        s = val[val[f"w{k}_status"] == "computed"]
        dnet = s[f"w{k}_net_after"] - s[f"w{k}_net_before"]
        ddd = (s[f"w{k}_dd_after"] - s[f"w{k}_dd_before"]).dropna()
        rows.append(
            {
                "rule": rule,
                "traders": int(len(s)),
                "affected_median": float(s[f"w{k}_affected"].median()),
                "net_change_median": float(dnet.median()),
                "net_change_p10": float(dnet.quantile(0.10)),
                "net_change_p90": float(dnet.quantile(0.90)),
                "share_net_better": float((dnet > 0).mean()),
                "dd_change_median": float(ddd.median()) if len(ddd) else None,
                "share_dd_lower": float((ddd < 0).mean()) if len(ddd) else None,
            }
        )
    if "w1_no_risk" in val:
        rows[0]["no_risk_median"] = float(val.w1_no_risk.dropna().median())
    return rows


def example_trader(val: pd.DataFrame) -> str:
    """The what-if example (fixed rule): the first pure validation trader, by id, with 100 to 400
    trades for which both rules were computed and the 30-minute rule removed at least 5 trades."""
    ok = val[(val.kind == "pure") & val.trades.between(100, 400) & (val.w1_status == "computed")
             & (val.w2_status == "computed") & (val.w2_affected >= 5)]  # fmt: skip
    return str(ok.sort_values("trader_id").trader_id.iloc[0])


def equity_curve(history) -> tuple[list, list]:
    """Balance after each close (start + cash flows to date + closed net). For figures only."""
    flows = sorted(history.cash_flows, key=lambda f: f.time)
    order = sorted(history.trades, key=lambda t: (t.close_time, t.trade_id))
    times, out = [], []
    b = history.starting_balance or 0.0
    k = 0
    for t in order:
        while k < len(flows) and flows[k].time <= t.close_time:
            b += flows[k].amount
            k += 1
        b += t.net_pnl
        times.append(t.close_time)
        out.append(b)
    return times, out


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
