"""Step E6b (live evaluation tool and its committed outputs); no network, no private data."""

import json
import re
from pathlib import Path

from tools.trader_synth import e6b

ROOT = Path(__file__).resolve().parents[2]
KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{30,}")


def call(**kw) -> dict:
    return {"attempt": 1, "finished": True, "answered": False, "latency_ms": 1000,
            "why": None, "reasons": []} | kw  # fmt: skip


def test_calls_are_classified_and_rate_limits_kept_apart():
    assert e6b.classify(call(answered=True)) == "passed"
    assert e6b.classify(call(answered=True, reasons=["missing_band"])) == "rejected"
    assert e6b.classify(call(error="ClientError", code=429)) == "rate_limit"
    assert e6b.classify(call(error="ClientError", status="RESOURCE_EXHAUSTED")) == "rate_limit"
    assert e6b.classify(call(error="ServerError", code=504)) == "timeout"
    assert e6b.classify(call(finished=False)) == "timeout"
    assert e6b.classify(call(error="ClientError", code=403)) == "error"
    assert e6b.classify(call(why="blocked: SAFETY")) == "no_text"
    assert e6b.kind("number_not_in_payload: 12.5") == "number_not_in_payload"
    late = call(answered=True, latency_ms=20400, timeout_s=20.0)
    assert e6b.classify(late) == "timeout"  # answered after its limit: not used
    assert e6b.classify(call(answered=True, latency_ms=19900, timeout_s=20.0)) == "passed"


def rows() -> list[dict]:
    out = []
    for i in range(4):
        for lang in ("en", "ar"):
            first = call(answered=True, reasons=[] if i < 2 else ["number_not_in_payload: 7"],
                         latency_ms=10000 + 1000 * i)  # fmt: skip
            calls = [first] if i < 2 else [first, call(attempt=2, error="ClientError", code=429)]
            out.append({"trader_id": f"v{i:05d}", "lang": lang, "trades": 40, "status": "scored",
                        "source": "llm" if i < 2 else "template", "regenerated": i >= 2,
                        "fallback_reason": None if i < 2 else "llm_error", "model": "m",
                        "text": "a b c", "calls": [dict(x, outcome=e6b.classify(x))
                                                   for x in calls]})  # fmt: skip
    return out


def test_aggregates_by_language_hold_no_trader_and_no_text():
    agg = e6b.aggregates(rows())
    g = agg["groups"]["en"]
    assert (g["narratives"], g["first_attempt_passed"], g["passed_after_regeneration"]) == (4, 2, 2)
    assert g["template_share"] == 0.5 and g["rate_limit_or_quota_errors"] == 2
    assert g["rejection_reasons"] == {"number_not_in_payload": 2}
    assert g["latency_answered_s"]["median"] == 11.5 and g["model_failures"] == 0
    assert (
        g["first_call_not_rate_limited"] == 4 and g["first_attempt_pass_rate_when_reached"] == 0.5
    )
    text = json.dumps(agg)
    assert "v0000" not in text and "trader_id" not in text and "a b c" not in text


def test_the_per_call_table_has_no_text():
    df = e6b.per_call_table(rows())
    assert len(df) == 12 and "text" not in df.columns
    assert set(df.outcome) == {"passed", "rejected", "rate_limit"}


def test_the_committed_live_aggregates_hold_no_trader_id_and_no_key():
    path = e6b.AGGREGATES
    if path.exists():
        text = path.read_text(encoding="utf-8")
        assert "trader_id" not in text and not re.search(r"\bv\d{5}\b|\bt\d{4,}\b", text)
        assert set(json.loads(text)["groups"]) == {"en", "ar"}


def test_no_api_key_in_committed_trader_files():
    import os

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    places = [ROOT / "docs" / "trader", ROOT / "tools" / "trader_synth", ROOT / "app" / "trader",
              ROOT / "tests" / "trader"]  # fmt: skip
    for folder in places:
        for path in folder.rglob("*"):
            if path.suffix not in {".md", ".json", ".ipynb", ".py", ".toml", ".csv", ".txt"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            assert not KEY_PATTERN.search(text.replace("AIzaFAKE", "")), path
            assert not key or key not in text, path


def test_the_live_sample_is_fixed():
    assert (e6b.N_LIVE, e6b.SPACING_SECONDS, e6b.e6.SAMPLE_SEED) == (50, 12.0, 60006)
