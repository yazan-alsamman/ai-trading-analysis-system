"""Step E8a2 checks (after the test), moved from the scratchpad in step E6.

    python -m tools.trader_synth.e8a2_checks ref     # once, with the E8a code: write references
    python -m tools.trader_synth.e8a2_checks check   # B2 equality and B3 guard counts

B2: the v3 sections (trader_type, scores, weak_points, what_if) of 40 fixed synthetic validation
histories, and the full v3 reports of the real trader and the revenge persona (generated_at
fixed), compared with the references written before the guard existed. B3: the same synthetic
histories with the price source removed get the withheld outcome. Private data is read only at
run time; only "identical: yes/no" and counts are printed; outputs are written only under
TRADER_ANALYSIS_PRIVATE_DIR/results/E8a2/. ``ref`` refuses to overwrite existing references.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from tools.trader_synth import e8

GENERATED = datetime(2026, 12, 24, 12, 0, 0)
SAMPLE_SEED = 82002
N_SAMPLE = 40


def out_dir(private: Path) -> Path:
    p = private / "results" / "E8a2"
    p.mkdir(parents=True, exist_ok=True)
    return p


def synthetic_jobs(private: Path):
    traders, trades = e8.split_tables(private, "validation")
    counts = trades.groupby("trader_id").size()
    ok = traders[traders.trader_id.map(counts).between(10, 400)]
    sample = ok.sample(N_SAMPLE, random_state=SAMPLE_SEED).sort_values("trader_id")
    return e8.jobs_for(sample, trades[trades.trader_id.isin(sample.trader_id)])


def sections_e8a(ev, n):
    """analyse_v3_report's v3 part as written at 55cad22 (engine 0.6.2)."""
    from app.trader.analysis.serialize import plain
    from app.trader.engine.report import rule_score_section
    from app.trader.engine.report_v3 import (
        VALIDATION_STATUS,
        models,
        scores_section,
        trader_type_section,
    )
    from app.trader.engine.score import rule_score
    from app.trader.final_score import BOOTSTRAP_SEED, RESAMPLES, feature_values, score_band
    from app.trader.weak_points import weak_points

    cfg = e8.CTX["engine"]
    classifier, layer_b = models()
    score = rule_score(ev.features, ev.detectors, n, cfg.score, cfg.minimum)
    features = feature_values(ev.features)
    band = None
    if score.total is not None and n >= cfg.minimum["no_score_below"]:
        band = score_band(ev, cfg, layer_b, RESAMPLES, BOOTSTRAP_SEED)
    out = {"trader_type": trader_type_section(classifier, features, n, ev, cfg.features)}
    out["scores"] = scores_section(rule_score_section(score, cfg), score, layer_b, features, band)
    found = weak_points(ev, score, cfg, VALIDATION_STATUS, layer_b)
    o = out["scores"]["outcome_score"]
    o["contributions"] = found["contributions"] if o["status"] == "scored" else None
    out["weak_points"], out["what_if"] = found["weak_points"], found["what_if"]
    return plain(out)


def sections_now(ev, n):
    """The v3 part through the production function (after E8a2)."""
    from app.trader.analysis.serialize import plain
    from app.trader.engine.report import rule_score_section
    from app.trader.engine.report_v3 import v3_sections
    from app.trader.engine.score import rule_score

    cfg = e8.CTX["engine"]
    score = rule_score(ev.features, ev.detectors, n, cfg.score, cfg.minimum)
    return plain(v3_sections(ev, score, cfg, rule_score_section(score, cfg)))


def synthetic(private: Path, fn, with_prices: bool):
    from app.trader.engine import evaluate
    from tools.trader_synth.generator import history_from_trades

    e8.init_worker(str(private), "validation")
    out = {}
    for tid, balance, rows in synthetic_jobs(private):
        h = history_from_trades(rows, balance, e8.CTX["prices"], e8.CTX["gcfg"])
        ev = evaluate(
            h, e8.CTX["prices"] if with_prices else None, e8.CTX["calendar"], e8.CTX["engine"]
        )
        out[tid] = fn(ev, len(h.trades))
    return out


def real_reports(private: Path) -> dict:
    from app.trader import api
    from app.trader.analysis.serialize import plain
    from app.trader.engine.report_v3 import analyse_v3_report
    from app.trader.report import parse_report
    from tools.trader_synth.portal_export import map_export

    sources, config = api.default_sources(), api.config()
    out = {}
    for name, file, parse in (
        ("real_trader", e8.REAL_FILE, map_export),
        ("revenge", e8.REVENGE_FILE, lambda b: parse_report(b, config.upload)),
    ):
        rep = analyse_v3_report(
            parse((private / file).read_bytes()), sources, config, generated_at=GENERATED
        )
        out[name] = plain(rep)
    return out


def strip(report: dict) -> str:
    r = json.loads(json.dumps(report, default=str))
    r.get("engine", {}).pop("version", None)
    return json.dumps(r, sort_keys=True, default=str)


def main():
    from tools.trader_synth.build_dataset import private_dir

    private = private_dir()
    d = out_dir(private)
    if sys.argv[1] == "ref":
        if (d / "reference_synthetic.json").exists():
            raise SystemExit("the E8a2 references exist already; they are not overwritten")
        (d / "reference_synthetic.json").write_text(
            json.dumps(synthetic(private, sections_e8a, True), default=str)
        )
        (d / "reference_reports.json").write_text(json.dumps(real_reports(private), default=str))
        print("references written")
        return
    ref_s = json.loads((d / "reference_synthetic.json").read_text())
    ref_r = json.loads((d / "reference_reports.json").read_text())
    now_s = synthetic(private, sections_now, True)
    same = [
        json.dumps(now_s[k], sort_keys=True, default=str)
        == json.dumps(ref_s[k], sort_keys=True, default=str)
        for k in ref_s
    ]
    print(
        "synthetic with prices identical:",
        "yes" if all(same) else "no",
        f"({sum(same)}/{len(same)})",
    )
    now_r = real_reports(private)
    for k in ("real_trader", "revenge"):
        print(
            f"{k} identical (except engine.version, generated_at fixed):",
            "yes" if strip(now_r[k]) == strip(ref_r[k]) else "no",
            "| version",
            now_r[k]["engine"]["version"],
        )
    guard = synthetic(private, sections_now, False)
    o = [g["scores"]["outcome_score"] for g in guard.values()]
    f = [g["scores"]["final_score"] for g in guard.values()]
    model_items = sum(
        w["kind"] == "model" for g in guard.values() for w in g["weak_points"]["items"]
    )
    print(
        "guard: histories",
        len(guard),
        "| outcome withheld",
        sum(x["status"] == "withheld" for x in o),
        "| reason prices_unavailable",
        sum(x["reason"] == "prices_unavailable" for x in o),
        "| final withheld",
        sum(x["status"] == "withheld" for x in f),
        "| band null",
        sum(x["band"] is None for x in f),
        "| grade null",
        sum(x["grade"] is None for x in f),
        "| contributions null",
        sum(x["contributions"] is None for x in o),
        "| model items",
        model_items,
        "| trader type classified",
        sum(g["trader_type"]["status"] == "classified" for g in guard.values()),
        "| rule total present",
        sum(g["scores"]["rule_score"]["total"] is not None for g in guard.values()),
    )


if __name__ == "__main__":
    main()
