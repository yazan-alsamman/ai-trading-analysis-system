"""Step E6 (after the test): checks and the offline evaluation of the narrative.

    python -m tools.trader_synth.e6 timing                 # B1: route timing, 878 made-up trades
    python -m tools.trader_synth.e6 equality <old.py>      # B2: nothing else changed (private)
    python -m tools.trader_synth.e6 offline [--processes N] # B3: template on 200 validation traders

``equality`` takes the E8a2 report mapper (``git show 597eef9:ai-service/app/trader/engine/
report_v3.py``). It compares, for the 40 fixed synthetic validation histories of the E8a2 checks
(with and without prices), the v3 sections with the narrative added against the E8a2 sections.
It also compares the full reports of the real trader and the revenge persona against the E8a2
mapper, every field but ``narrative`` and ``engine.version``. For those two reports the narrative
is replaced by a stub: by B5 no narrative is made for them, and nothing about them leaves the
machine. It prints only "identical: yes/no".

``offline`` runs the template (never a language model) on 200 validation traders (seed 60006)
with prices and with prices removed, in English and Arabic. It records the number-check result,
the length and the A2 and A3 rules used. Per-trader rows go to
TRADER_ANALYSIS_PRIVATE_DIR/results/E6/; the aggregates go to docs/trader/results/E6_offline.json.
The test split is never read.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import pandas as pd

from tools.trader_synth import e8, e8a2_checks

ROOT = Path(__file__).resolve().parents[2]
AGGREGATES = ROOT / "docs" / "trader" / "results" / "E6_offline.json"
SAMPLE_SEED = 60006
N_SAMPLE = 200
LANGS = ("en", "ar")
GENERATED = datetime(2026, 12, 24, 12, 0, 0)


def results_dir(private: Path) -> Path:
    path = private / "results" / "E6"
    path.mkdir(parents=True, exist_ok=True)
    return path


# --- report-like dict of one synthetic history ------------------------------------------------


def report_of(evaluation, history) -> dict:
    """What the narrative reads, built from a synthetic evaluation like analyse_v3_report does."""
    from app.trader.analysis.serialize import plain
    from app.trader.engine.report import detectors_section, rule_score_section
    from app.trader.engine.report_v3 import detectors_v3, v3_sections
    from app.trader.engine.score import rule_score

    cfg = e8.CTX["engine"]
    n = len(history.trades)
    score = rule_score(evaluation.features, evaluation.detectors, n, cfg.score, cfg.minimum)
    out = plain(v3_sections(evaluation, score, cfg, rule_score_section(score, cfg)))
    out["detectors"] = plain(detectors_v3(detectors_section(evaluation.detectors)))
    times = [t.open_time for t in history.trades] + [t.close_time for t in history.trades]
    out["input_summary"] = {"period": {"first_deal": min(times).isoformat(),
                                       "last_deal": max(times).isoformat()},
                            "currency": history.currency}  # fmt: skip
    return out


# --- B3 offline evaluation ----------------------------------------------------------------------


def offline_job(job: tuple) -> list[dict]:
    from app.trader.engine import evaluate
    from app.trader.narrative import config
    from app.trader.narrative.check import check
    from app.trader.narrative.payload import build
    from app.trader.narrative.template import outline, render
    from tools.trader_synth.generator import history_from_trades

    trader_id, balance, rows = job
    c = e8.CTX
    history = history_from_trades(rows, balance, c["prices"], c["gcfg"])
    cfg, out = config(), []
    for prices in (True, False):
        ev = evaluate(history, c["prices"] if prices else None, c["calendar"], c["engine"])
        payload = build(report_of(ev, history), cfg)
        for lang in LANGS:
            o = outline(payload, lang, cfg)
            text = render(o)
            reasons = check(text, payload, o, cfg)
            out.append({"trader_id": trader_id, "prices": prices, "lang": lang,
                        "trades": len(history.trades), "status": payload["scores"]["status"],
                        "passed": not reasons, "reasons": "; ".join(reasons),
                        "words": len(text.split()), "chars": len(text),
                        "rules": ";".join(sorted(set(o.rules)))})  # fmt: skip
    return out


def sample_jobs(private: Path) -> list[tuple]:
    traders, trades = e8.split_tables(private, "validation")
    sample = traders.sample(N_SAMPLE, random_state=SAMPLE_SEED).sort_values("trader_id")
    return e8.jobs_for(sample, trades[trades.trader_id.isin(sample.trader_id)])


def offline_aggregates(df: pd.DataFrame) -> dict:
    from tests.trader.test_narrative import ALL_RULES

    groups = {}
    for (prices, lang), g in df.groupby(["prices", "lang"]):
        rules = Counter(r for x in g.rules for r in x.split(";") if r)
        groups[f"{'with' if prices else 'without'}_prices_{lang}"] = {
            "histories": len(g),
            "passed": int(g.passed.sum()),
            "pass_rate": round(float(g.passed.mean()), 4),
            "status": {k: int(v) for k, v in g.status.value_counts().sort_index().items()},
            "words": {"median": float(g.words.median()),
                      "p5": round(float(g.words.quantile(0.05)), 1),
                      "p95": round(float(g.words.quantile(0.95)), 1),
                      "max": int(g.words.max())},
            "chars_median": float(g.chars.median()),
            "rules": dict(sorted(rules.items())),
        }  # fmt: skip
    seen = {r for x in df.rules for r in x.split(";") if r}
    return {"step": "E6", "sample_seed": SAMPLE_SEED, "traders": int(df.trader_id.nunique()),
            "split": "validation", "groups": groups,
            "rules_not_reached": sorted(ALL_RULES - seen),
            "reasons": dict(Counter(r for x in df.reasons
                                    for r in x.split("; ") if r))}  # fmt: skip


def cmd_offline(private: Path, processes: int) -> None:
    jobs = sample_jobs(private)
    started = time.monotonic()
    with ProcessPoolExecutor(processes, initializer=e8.init_worker,
                             initargs=(str(private), "validation")) as pool:  # fmt: skip
        rows = [r for part in pool.map(offline_job, jobs) for r in part]
    df = pd.DataFrame(rows)
    df.to_parquet(results_dir(private) / "offline.parquet")
    agg = offline_aggregates(df)
    agg["seconds"] = round(time.monotonic() - started, 1)
    AGGREGATES.parent.mkdir(parents=True, exist_ok=True)
    AGGREGATES.write_text(json.dumps(agg, indent=1) + "\n", encoding="utf-8")
    for name, g in agg["groups"].items():
        print(f"{name}: passed {g['passed']}/{g['histories']}, words median {g['words']['median']}")
    print("rules not reached:", agg["rules_not_reached"], "| reasons:", agg["reasons"])


# --- B2 equality --------------------------------------------------------------------------------


def load_old(path: str):
    spec = importlib.util.spec_from_file_location("report_v3_e8a2", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.ENGINE_VERSION == "trader-eval/0.6.3", module.ENGINE_VERSION
    return module


def synthetic_equality(private: Path, old) -> None:
    from app.trader.analysis.serialize import plain
    from app.trader.engine import evaluate
    from app.trader.engine.report import rule_score_section
    from app.trader.engine.score import rule_score
    from app.trader.narrative import narrative_section
    from tools.trader_synth.generator import history_from_trades

    e8.init_worker(str(private), "validation")
    c = e8.CTX
    for prices in (True, False):
        same = []
        for _tid, balance, rows in e8a2_checks.synthetic_jobs(private):
            h = history_from_trades(rows, balance, c["prices"], c["gcfg"])
            ev = evaluate(h, c["prices"] if prices else None, c["calendar"], c["engine"])
            score = rule_score(ev.features, ev.detectors, len(h.trades), c["engine"].score,
                               c["engine"].minimum)  # fmt: skip
            before = plain(old.v3_sections(ev, score, c["engine"],
                                           rule_score_section(score, c["engine"])))  # fmt: skip
            now = report_of(ev, h)
            now["narrative"] = narrative_section(now, "en", "template")
            now = {k: v for k, v in now.items() if k in before}
            same.append(json.dumps(now, sort_keys=True) == json.dumps(before, sort_keys=True))
        print(f"synthetic {'with' if prices else 'without'} prices identical:",
              "yes" if all(same) else "no", f"({sum(same)}/{len(same)})")  # fmt: skip


def real_equality(private: Path, old) -> None:
    from app.trader import api
    from app.trader.analysis.serialize import plain
    from app.trader.engine import report_v3 as RV3
    from app.trader.report import parse_report
    from tools.trader_synth.portal_export import map_export

    sources, config = api.default_sources(), api.config()
    RV3.narrative_section = lambda *a, **k: {"not_run": "B5"}  # no narrative for these two
    for name, file, parse in (("real_trader", e8.REAL_FILE, map_export),
                              ("revenge", e8.REVENGE_FILE,
                               lambda b: parse_report(b, config.upload))):  # fmt: skip
        raw = (private / file).read_bytes()
        now = plain(RV3.analyse_v3_report(parse(raw), sources, config, generated_at=GENERATED))
        before = plain(old.analyse_v3_report(parse(raw), sources, config, generated_at=GENERATED))
        now.pop("narrative")
        for r in (now, before):
            r["engine"].pop("version")
            r["engine"].pop("not_yet_available")
        same = json.dumps(now, sort_keys=True, default=str) == json.dumps(
            before, sort_keys=True, default=str)  # fmt: skip
        print(f"{name} identical (except narrative, engine.version, not_yet_available):",
              "yes" if same else "no")  # fmt: skip


# --- B1 timing ----------------------------------------------------------------------------------


def cmd_timing() -> None:
    """B1 and E6b: the route on 878 made-up trades in template mode and with mocked models: one
    that never answers (each call hits its limit) and the worst case, an answer rejected after
    19 s followed by a regeneration that never answers (30 s of language-model time)."""
    from app.agent.llm import Reply
    from app.trader import api
    from app.trader.analysis import Sources
    from app.trader.engine.report_v3 import analyse_v3_report
    from app.trader.narrative import llm as L
    from app.trader.news import load_calendar
    from tests.trader import synthetic as S
    from tests.trader.test_final_score import made_up_trades

    class Hangs:
        model = "mock-times-out"
        calls = 0
        first_answer_after = None  # seconds, then a rejected text; None: never answers

        def write(self, system, request):
            Hangs.calls += 1
            if Hangs.calls == 1 and Hangs.first_answer_after is not None:
                time.sleep(Hangs.first_answer_after)
                return Reply("A text with an invented number: 12345.", self.model)
            time.sleep(60)
            return Reply(None, self.model, "error: ReadTimeout")

    parsed = S.report(made_up_trades(878))
    sources = Sources(None, load_calendar(), "none")
    cases = (("template mode", "template", None),
             ("mocked LLM that never answers", "auto", None),
             ("mocked LLM rejected at 19 s, then never answers", "auto", 19.0))  # fmt: skip
    real = L.provider
    for label, mode, first in cases:
        Hangs.calls, Hangs.first_answer_after = 0, first
        L.provider = (lambda cfg, timeout_s: Hangs()) if mode == "auto" else real
        started = time.perf_counter()
        report = analyse_v3_report(parsed, sources, api.config(), narrative=mode)
        seconds = time.perf_counter() - started
        n = report["narrative"]
        print(f"878 trades, {label}: {seconds:.2f} s | source {n['source']}, fallback "
              f"{n['fallback_reason']}, calls {Hangs.calls} | "
              f"inside 60 s: {'yes' if seconds < 60 else 'no'}")  # fmt: skip
    L.provider = real


def main(argv=None) -> None:
    from tools.trader_synth.build_dataset import private_dir

    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("timing", "equality", "offline"))
    ap.add_argument("old", nargs="?")
    ap.add_argument("--processes", type=int, default=4)
    a = ap.parse_args(argv)
    if a.command == "timing":
        cmd_timing()
        return
    private = private_dir()
    if a.command == "offline":
        cmd_offline(private, a.processes)
    else:
        old = load_old(a.old)
        synthetic_equality(private, old)
        real_equality(private, old)


if __name__ == "__main__":
    sys.exit(main())
