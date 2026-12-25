"""Step E6b (after the test): the live language-model evaluation of the narrative (E6 B4).

    python -m tools.trader_synth.e6b live      # needs GEMINI_API_KEY; sends synthetic payloads only
    python -m tools.trader_synth.e6b aggregate # recomputes the aggregates from the saved rows

It uses 50 validation traders (the E6 seed 60006; their histories with prices) and English and
Arabic. The served narrative (``narrative_section``, config narrative_v1.1) runs unchanged for
each one. A recorder around the provider notes each call: its latency, whether it answered, the
error type and HTTP code (never a message, never the key), and the check reasons of its text.

- **Rate limit:** narratives start at least 12 s apart, so with at most two calls each the rate
  stays at most 10 calls a minute. A rate-limit or quota error (HTTP 429, RESOURCE_EXHAUSTED) is
  counted apart from model failures. It is retried only as the E6 rule allows: one more call,
  if time is left.
- **Where things go:** the texts and per-call rows go to TRADER_ANALYSIS_PRIVATE_DIR/results/E6b/
  only. The aggregates (counts, rates, latency quantiles, reason kinds; no trader id, no text) go
  to docs/trader/results/E6b_live.json.
- **Not used:** the real trader, the demo personas and the test split.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from tools.trader_synth import e6, e8

ROOT = Path(__file__).resolve().parents[2]
AGGREGATES = ROOT / "docs" / "trader" / "results" / "E6b_live.json"
N_LIVE = 50
SPACING_SECONDS = 12.0  # two calls at most per narrative: at most 10 calls a minute
RATE_LIMIT_CODES = {429}
RATE_LIMIT_STATUS = {"RESOURCE_EXHAUSTED"}


def results_dir(private: Path) -> Path:
    path = private / "results" / "E6b"
    path.mkdir(parents=True, exist_ok=True)
    return path


def live_sample(private: Path) -> list[tuple]:
    traders, trades = e8.split_tables(private, "validation")
    sample = traders.sample(N_LIVE, random_state=e6.SAMPLE_SEED).sort_values("trader_id")
    return e8.jobs_for(sample, trades[trades.trader_id.isin(sample.trader_id)])


def kind(reason: str) -> str:
    """The kind of a check reason, without the number or phrase it names."""
    return reason.split(":", 1)[0].strip()


def classify(call: dict) -> str:
    """passed / rejected / rate_limit / timeout / error / no_text, for one recorded call."""
    if call.get("code") in RATE_LIMIT_CODES or call.get("status") in RATE_LIMIT_STATUS:
        return "rate_limit"
    if call.get("answered"):
        limit = call.get("timeout_s")
        if limit is not None and call["latency_ms"] / 1000 > limit:
            return "timeout"  # answered after the call's limit: the narrative did not use it
        return "passed" if not call["reasons"] else "rejected"
    if not call.get("finished"):
        return "timeout"  # still running when the narrative's wall-clock limit came
    err = f"{call.get('error') or ''} {call.get('status') or ''} {call.get('why') or ''}"
    if call.get("code") == 504 or "Timeout" in err or "DEADLINE" in err or "Deadline" in err:
        return "timeout"
    return "error" if call.get("error") else "no_text"


class Recorder:
    """Wraps one provider; notes each call without its message, its text or the key."""

    def __init__(self, provider, payload, out, cfg, calls: list, timeout_s: float):
        self.provider, self.model, self.timeout_s = provider, provider.model, timeout_s
        self.payload, self.out, self.cfg, self.calls = payload, out, cfg, calls
        models = provider.client().models
        real = models.generate_content

        def generate_content(**kw):
            try:
                return real(**kw)
            except Exception as e:
                self.current |= {"error": type(e).__name__, "code": getattr(e, "code", None),
                                 "status": getattr(e, "status", None)}  # fmt: skip
                raise

        models.generate_content = generate_content

    def write(self, system, request):
        from app.trader.narrative.check import check

        self.current = {"attempt": len(self.calls) + 1, "finished": False,
                        "timeout_s": self.timeout_s}  # fmt: skip
        self.calls.append(self.current)
        reply = self.provider.write(system, request)
        answered = reply.text is not None
        self.current |= {"finished": True, "answered": answered, "latency_ms": reply.latency_ms,
                         "why": reply.why_none, "text": reply.text,
                         "reasons": check(reply.text, self.payload, self.out, self.cfg)
                         if answered else []}  # fmt: skip
        return reply


def live_rows(private: Path) -> list[dict]:
    from app.trader.engine import evaluate
    from app.trader.narrative import config, narrative_section
    from app.trader.narrative import llm as L
    from app.trader.narrative.payload import build
    from app.trader.narrative.template import outline
    from tools.trader_synth.generator import history_from_trades

    e8.init_worker(str(private), "validation")
    c, cfg, rows = e8.CTX, config(), []
    last_start = 0.0
    for trader_id, balance, trades in live_sample(private):
        history = history_from_trades(trades, balance, c["prices"], c["gcfg"])
        report = e6.report_of(evaluate(history, c["prices"], c["calendar"], c["engine"]), history)
        payload = build(report, cfg)
        for lang in e6.LANGS:
            out, calls = outline(payload, lang, cfg), []
            wait = SPACING_SECONDS - (time.monotonic() - last_start)
            if wait > 0:
                time.sleep(wait)
            last_start = time.monotonic()

            def make(timeout_s, payload=payload, out=out, calls=calls):
                p = L.provider(cfg, timeout_s)
                return None if p is None else Recorder(p, payload, out, cfg, calls, timeout_s)

            n = narrative_section(report, lang, "auto", make_provider=make)
            time.sleep(0.5)  # lets a call cut off by the wall clock note its own end
            rows.append({"trader_id": trader_id, "lang": lang, "trades": len(history.trades),
                         "status": payload["scores"]["status"], "source": n["source"],
                         "regenerated": n["regenerated"], "fallback_reason": n["fallback_reason"],
                         "model": n["model"], "text": n["text"],
                         "calls": [dict(x, outcome=classify(x)) for x in calls]})  # fmt: skip
            first = rows[-1]["calls"][0]["outcome"] if calls else "none"
            print(f"{len(rows):3d} {lang}: first {first}, source {n['source']}, "
                  f"fallback {n['fallback_reason']}", flush=True)  # fmt: skip
    return rows


def aggregates(rows: list[dict]) -> dict:
    """By language: pass rates, template share, rejection reason kinds, latency, rate limits."""
    groups = {}
    for lang in e6.LANGS:
        rs = [r for r in rows if r["lang"] == lang]
        calls = [x for r in rs for x in r["calls"]]
        firsts = [r["calls"][0] for r in rs if r["calls"]]
        answered = [x["latency_ms"] / 1000 for x in calls if x["outcome"] in ("passed", "rejected")]
        late = sum(bool(x.get("answered")) and x["outcome"] == "timeout" for x in calls)
        every = [x["latency_ms"] / 1000 for x in calls if x.get("latency_ms") is not None]
        outcomes = Counter(x["outcome"] for x in calls)
        n = len(rs)

        def q(values, p):
            return round(float(np.quantile(values, p)), 2) if values else None

        reached = [r for r in rs if r["calls"] and r["calls"][0]["outcome"] != "rate_limit"]
        groups[lang] = {
            "narratives": n,
            "first_call_not_rate_limited": len(reached),
            "first_attempt_pass_rate_when_reached": round(
                sum(r["calls"][0]["outcome"] == "passed" for r in reached) / len(reached), 4)
            if reached else None,
            "pass_rate_after_regeneration_when_reached": round(
                sum(r["source"] == "llm" for r in reached) / len(reached), 4) if reached else None,
            "calls": len(calls),
            "first_attempt_passed": sum(x["outcome"] == "passed" for x in firsts),
            "first_attempt_pass_rate": round(sum(x["outcome"] == "passed" for x in firsts) / n, 4),
            "passed_after_regeneration": sum(r["source"] == "llm" for r in rs),
            "pass_rate_after_regeneration": round(sum(r["source"] == "llm" for r in rs) / n, 4),
            "regenerations": sum(r["regenerated"] for r in rs),
            "template_share": round(sum(r["source"] == "template" for r in rs) / n, 4),
            "fallback_reasons": dict(sorted(Counter(r["fallback_reason"] for r in rs
                                                    if r["source"] == "template").items())),
            "call_outcomes": dict(sorted(outcomes.items())),
            "rejection_reasons": dict(sorted(Counter(  # calls rejected for each reason kind
                k for x in calls for k in {kind(s) for s in x.get("reasons") or []}).items())),
            "rate_limit_or_quota_errors": outcomes.get("rate_limit", 0),
            "answered_after_the_limit": late,
            "model_failures": sum(outcomes.get(k, 0) for k in ("timeout", "error", "no_text")),
            "latency_answered_s": {"median": q(answered, 0.5), "p95": q(answered, 0.95),
                                   "max": q(answered, 1.0), "n": len(answered)},
            "latency_all_calls_s": {"median": q(every, 0.5), "p95": q(every, 0.95),
                                    "n": len(every)},
            "words_llm_median": float(np.median([len(r["text"].split()) for r in rs
                                                 if r["source"] == "llm"]))
            if any(r["source"] == "llm" for r in rs) else None,
        }  # fmt: skip
    models = sorted({r["model"] for r in rows if r["model"]})
    return {"step": "E6b", "config": "narrative_v1.1", "split": "validation",
            "sample_seed": e6.SAMPLE_SEED, "traders": len({r["trader_id"] for r in rows}),
            "prices": "with prices", "models": models,
            "spacing_seconds": SPACING_SECONDS, "groups": groups}  # fmt: skip


def per_call_table(rows: list[dict]) -> pd.DataFrame:
    """One row per call, without the text (the private table the figures read)."""
    return pd.DataFrame([{"trader_id": r["trader_id"], "lang": r["lang"], "source": r["source"],
                          "fallback_reason": r["fallback_reason"], "attempt": x["attempt"],
                          "outcome": x["outcome"], "answered": bool(x.get("answered")),
                          "latency_s": (x.get("latency_ms") or 0) / 1000
                          if x.get("latency_ms") is not None else None,
                          "reasons": ";".join(kind(s) for s in x.get("reasons") or [])}
                         for r in rows for x in r["calls"]])  # fmt: skip


def write_outputs(rows: list[dict], private: Path, minutes: float) -> dict:
    folder = results_dir(private)
    with (folder / "live.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    per_call_table(rows).to_parquet(folder / "live_calls.parquet")
    agg = aggregates(rows)
    agg["minutes"] = minutes
    AGGREGATES.write_text(json.dumps(agg, indent=1) + "\n", encoding="utf-8")
    return agg


def cmd_aggregate(private: Path) -> None:
    """Recomputes the outcomes and aggregates from the saved rows (no call). Rows saved before
    the late-answer rule get the limit of their call: 20 s for a first attempt."""
    path = results_dir(private) / "live.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        for x in r["calls"]:
            if "timeout_s" not in x and x["attempt"] == 1:
                x["timeout_s"] = 20.0
            x["outcome"] = classify(x)
    minutes = json.loads(AGGREGATES.read_text(encoding="utf-8")).get("minutes")
    print_summary(write_outputs(rows, private, minutes))


def print_summary(agg: dict) -> None:
    for lang, g in agg["groups"].items():
        print(lang, json.dumps({k: g[k] for k in ("first_call_not_rate_limited",
              "first_attempt_pass_rate", "pass_rate_after_regeneration", "template_share",
              "rate_limit_or_quota_errors", "model_failures", "call_outcomes",
              "latency_answered_s")}))  # fmt: skip


def cmd_live(private: Path) -> None:
    import os

    if not os.environ.get("GEMINI_API_KEY", "").strip():
        print("GEMINI_API_KEY: not set; the live evaluation is skipped")
        return
    started = time.monotonic()
    rows = live_rows(private)
    print_summary(write_outputs(rows, private, round((time.monotonic() - started) / 60, 1)))


def main(argv=None) -> None:
    from tools.trader_synth.build_dataset import private_dir

    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("live", "aggregate"))
    a = ap.parse_args(argv)
    (cmd_live if a.command == "live" else cmd_aggregate)(private_dir())


if __name__ == "__main__":
    sys.exit(main())
