"""The written explanation (narrative) of a v3 report (step E6, after the test; decision 79, guide
section 10). docs/trader/narrative.md describes it; config/narrative_v1.toml fixes its wording.

``narrative_section(report, lang, mode)`` builds the facts payload from the report (A1), the outline
and template text (A2, A3, A7), and, when a key is set and the mode allows it, asks the language
model (A5) and checks its text (A6): one regeneration on a rejection, then the template. It reads
the report and changes nothing in it. Logs carry only the status (llm_ok, regenerated, or
fallback with its reason), never the key, the payload or a text.
"""

from __future__ import annotations

import json
import logging
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import cache
from pathlib import Path

from app.trader.engine.config import file_hash
from app.trader.narrative import llm as L
from app.trader.narrative.check import check
from app.trader.narrative.payload import build
from app.trader.narrative.template import outline, render

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "narrative_v1.toml"
CONFIG_SHA256 = "a464d0273ec2feb2d624210f3138dac6188726dd1622c0de15a311f3cfd5693d"  # registry, E6b
MODES = ("auto", "template")
log = logging.getLogger(__name__)


class NarrativeConfigError(RuntimeError):
    pass


@cache
def config() -> dict:
    raw = CONFIG_PATH.read_bytes()
    if CONFIG_SHA256 is not None and file_hash(raw) != CONFIG_SHA256:
        raise NarrativeConfigError("narrative_v1.toml is not the frozen file")
    return tomllib.loads(raw.decode("utf-8"))


def request_text(payload: dict, out, cfg: dict) -> str:
    language = {"en": "English", "ar": "Modern Standard Arabic"}[out.lang]
    return json.dumps({"language": language, "facts": payload, "outline": out.as_dict()},
                      ensure_ascii=False, sort_keys=True)  # fmt: skip


def _call(write, system: str, request: str, timeout_s: float):
    """One call with a hard wall-clock limit; (reply, None) or (None, why)."""
    pool = ThreadPoolExecutor(max_workers=1)
    try:
        reply = pool.submit(write, system, request).result(timeout=timeout_s)
    except FutureTimeout:
        return None, "timeout"
    except Exception as e:  # a provider that raises despite its contract
        return None, f"llm_error: {type(e).__name__}"
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if reply.text is None:
        why = reply.why_none or ""
        return None, "timeout" if ("Timeout" in why or "Deadline" in why) else "llm_error"
    return reply, None


def narrative_section(report: dict, lang: str = "en", mode: str = "auto", *,
                      budget_left: float | None = None, make_provider=None) -> dict:  # fmt: skip
    """The report's narrative field. ``make_provider(timeout_s)`` returns a provider or None
    (default: the configured Gemini, None without GEMINI_API_KEY)."""
    cfg = config()
    if lang not in cfg["narrative"]["languages"]:
        raise ValueError(f"unsupported narrative language: {lang}")
    if mode not in MODES:
        raise ValueError(f"unsupported narrative mode: {mode}")
    payload = build(report, cfg)
    out = outline(payload, lang, cfg)
    template_text = render(out)
    T, llm = cfg["text"][lang], cfg["llm"]
    result = {"lang": lang, "text": template_text, "source": "template", "regenerated": False,
              "check": {"passed": not check(template_text, payload, out, cfg), "reasons": []},
              "fallback_reason": None, "model": None, "disclosure": T["disclosure"]}  # fmt: skip
    make_provider = make_provider or (lambda timeout_s: L.provider(cfg, timeout_s))
    if mode == "template":
        return _done(result, "template_only")
    if budget_left is not None and budget_left < llm["min_budget_left_seconds"]:
        return _done(result, "time_budget")
    started, calls, reasons, why = time.monotonic(), 0, [], None
    system = cfg["prompt"]["system"]
    request = request_text(payload, out, cfg)
    while calls < llm["max_calls"]:
        left = llm["total_seconds"] - (time.monotonic() - started)
        if calls and left < llm["regenerate_min_left_seconds"]:
            break  # E6b: no regeneration without 10 s of the budget left; the first reason stands
        timeout_s = min(llm["timeout_seconds"], left)
        if timeout_s <= 0:
            why = "timeout"
            break
        provider = make_provider(timeout_s)
        if provider is None:
            return _done(result, "no_key")
        result["model"] = provider.model
        ask = request if not reasons else request + "\n\n" + cfg["prompt"]["regenerate"].format(
            reasons="; ".join(reasons))  # fmt: skip
        calls += 1
        reply, why = _call(provider.write, system, ask, timeout_s)
        if reply is None:
            continue
        reasons = check(reply.text, payload, out, cfg)
        if not reasons:
            result |= {"text": reply.text, "source": "llm", "regenerated": calls > 1,
                       "check": {"passed": True, "reasons": []}}  # fmt: skip
            log.info("trader narrative status=%s", "regenerated" if calls > 1 else "llm_ok")
            return result
        why = "rejected_twice" if calls >= llm["max_calls"] else "rejected"
    result["regenerated"] = calls > 1
    return _done(result, why or "llm_error")


def _done(result: dict, reason: str) -> dict:
    result["fallback_reason"] = reason
    log.info("trader narrative status=fallback reason=%s", reason)
    return result
