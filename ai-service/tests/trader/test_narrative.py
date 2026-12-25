"""Step E6 (after the test): the written explanation. No network: every language-model call is
mocked."""

import copy
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.agent.llm import Reply
from app.trader import narrative as N
from app.trader.analysis import Sources, validate_report
from app.trader.analysis.serialize import plain
from app.trader.engine import report_v3 as RV3
from app.trader.engine.report import detectors_section
from app.trader.narrative.check import check
from app.trader.narrative.payload import build
from app.trader.narrative.template import outline, render
from app.trader.news import load_calendar
from tests.trader import e8a2_reference as R
from tests.trader import synthetic as S
from tests.trader.e5d_reference import histories
from tests.trader.test_final_score import config, made_up_trades
from tests.trader.timing import assert_within

CFG = N.config()
FAKE_KEY = "AIzaFAKE-test-key-0123456789"
ALL_RULES = {
    "A2.strength_axis", "A2.strength_detector", "A2.no_strengths", "A2.weakness_segment",
    "A2.weakness_detector", "A2.weakness_model", "A2.no_weaknesses", "A2.weaknesses_not_assessed",
    "A2.action_advice", "A2.action_whatif", "A2.no_actions", "A3.under_min", "A3.withheld",
    "A3.band", "A3.no_band", "A3.low_confidence", "A3.type_one", "A3.family_cautious",
    "A3.family_unplanned", "A3.mixed", "A3.type_insufficient", "A3.type_no_prices",
    "A3.style_change", "A3.possible_sign", "A3.hindsight", "A3.whatif_estimate", "A3.closing",
}  # fmt: skip


# --- hand-made reports ------------------------------------------------------------------------


def made_up_report(n: int, **kw) -> dict:
    src = Sources(None, load_calendar(), "none")
    return RV3.analyse_v3_report(S.report(made_up_trades(n)), src, config(), resamples=20, **kw)


def priced_sections(name: str) -> dict:
    ev = R.priced(histories()[name])
    out = R.sections_now(ev)
    out["detectors"] = plain(RV3.detectors_v3(detectors_section(ev.detectors)))
    out["input_summary"] = {"period": {"first_deal": "2026-03-02T08:00:00",
                                       "last_deal": "2026-04-01T08:00:00"},
                            "currency": "USD"}  # fmt: skip
    return out


@pytest.fixture(scope="module")
def reports() -> dict:
    out = {f"made_up_{n}": made_up_report(n) for n in (6, 20, 60)}
    out |= {f"priced_{k}": priced_sections(k) for k in histories()}
    return out


def payload_variants(base: dict) -> dict:
    """Payloads reaching the rules the hand-made reports do not."""

    def var(f):
        p = copy.deepcopy(base)
        f(p)
        return p

    def top(a, b, pa, pb, unclear=False):
        def f(p):
            p["trader_type"] |= {"unclear": unclear, "top": [
                {"type": a, "probability_pct": pa}, {"type": b, "probability_pct": pb},
                {"type": "aggressive", "probability_pct": 5}]}  # fmt: skip

        return f

    def style(p):
        top("revenge", "conservative", 70, 10)(p)
        p["trader_type"]["style_change"] = {"status": "detected", "early_type": "conservative",
                                            "recent_type": "revenge"}  # fmt: skip

    def items(p):
        p["weak_points"]["items"] = [
            {"kind": "detector", "tier": "behavioural", "advice_key": "det_emotional_burst",
             "title": "x", "segment": None, "detectors": ["revenge", "tilt"], "trades": 12,
             "net_pnl": -340, "share_of_start_pct": -3.4,
             "validation_status": ["validated with caveat", "experimental"], "possible_sign": True,
             "skip_what_if": {"balance_before": 9000, "balance_after": 9340}},
            {"kind": "segment", "tier": "calendar", "advice_key": "seg_weekday", "title": "x",
             "segment": "weekday:thu", "detectors": [], "trades": 20, "net_pnl": -55,
             "share_of_start_pct": None, "validation_status": [], "possible_sign": False,
             "skip_what_if": None},
            {"kind": "model", "tier": "model", "advice_key": "model_tilt_score", "title": "x",
             "feature": "tilt_score", "outcome_score_points": 7.4},
        ]  # fmt: skip

    def whatif(p):
        p["weak_points"]["items"] = []
        for w in p["what_if"]:
            w["max_drawdown_before_pct"], w["max_drawdown_after_pct"] = 12.5, 6.1

    def no_band(p):
        p["scores"]["band"] = None

    def detector_strength(p):
        p["rule_axes"] = {k: 50.0 for k in p["rule_axes"]}
        for d in p["detectors"]:
            if d["name"] == "no_stop":
                d |= {"fired": False, "assessed": True, "validation_status": "validated"}

    def no_strength(p):
        p["rule_axes"] = {k: 50.0 for k in p["rule_axes"]}
        p["detectors"] = []

    return {"cautious": var(top("disciplined", "conservative", 45, 40)),
            "unplanned": var(top("gambler", "novice", 50, 30)),
            "family_at_60": var(top("disciplined", "conservative", 60, 30)),
            "style": var(style), "items": var(items), "whatif": var(whatif),
            "no_band": var(no_band), "detector_strength": var(detector_strength),
            "no_strength": var(no_strength)}  # fmt: skip


@pytest.fixture(scope="module")
def payloads(reports) -> dict:
    out = {k: build(r, CFG) for k, r in reports.items()}
    out |= payload_variants(out["priced_bursts"])
    return out


def text_for(payload, lang="en"):
    o = outline(payload, lang, CFG)
    return render(o), o


# --- A1 payload ---------------------------------------------------------------------------------


def test_the_payload_excludes_every_private_field(reports):
    report = copy.deepcopy(reports["made_up_60"])
    summary = report["input_summary"]
    summary |= {"account_masked": "****5678", "broker_company": "Marker Broker Ltd",
                "server": "MarkerServer-Live", "file_name": "marker_file.html"}  # fmt: skip
    report["file_name"] = "marker_file.html"
    for t in report["trades"]:
        t["comment"] = "MARKERCOMMENT"
    text = json.dumps(build(report, CFG), ensure_ascii=False)
    for marker in ("5678", "Marker", "marker_file", "MARKERCOMMENT", "trade_ids", "ticket",
                   "entry_price", "exit_price", "sl_", "tp_", "open_time", "close_time",
                   "first_deal", "last_deal"):  # fmt: skip
        assert marker not in text, marker
    assert not re.search(r"\d{4}-\d{2}-\d{2}|\d{2}:\d{2}", text)

    def keys(obj):
        if isinstance(obj, dict):
            return set(obj) | {k for v in obj.values() for k in keys(v)}
        return {k for v in obj for k in keys(v)} if isinstance(obj, list) else set()

    payload_keys = keys(build(report, CFG))
    assert {k for k in payload_keys if "price" in k} <= {"prices_unavailable", "price_coverage_pct"}
    ids = {i for w in report["weak_points"]["items"] for i in w["evidence"].get("trade_ids", ())}
    for d in report["detectors"].values():
        ids |= set(d["trade_ids"])
    assert ids and not any(f'"{i}"' in text for i in ids)


def test_the_payload_holds_the_listed_facts(payloads):
    p = payloads["priced_bursts"]
    assert set(p) == {"history", "thresholds", "scores", "rule_axes", "points_lost",
                      "trader_type", "detectors", "weak_points", "what_if"}  # fmt: skip
    assert p["history"] == {"closed_trades": 120, "period_days": 31, "currency": "USD"}
    assert set(p["scores"]) == {"status", "reason", "rule", "rule_confidence", "final", "band",
                                "grade", "outcome", "confidence"}  # fmt: skip
    assert len(p["trader_type"]["top"]) == 3
    assert {w["rule"] for w in p["what_if"]} == {"fixed_1pct_risk", "no_trade_30min_after_loss"}
    withheld = payloads["made_up_20"]["scores"]
    assert withheld["status"] == "withheld" and "final" not in withheld and "band" not in withheld
    assert withheld["price_coverage_pct"] == 0


def test_the_report_is_not_changed_by_the_payload(reports):
    before = json.dumps(reports["made_up_60"], sort_keys=True, default=str)
    build(reports["made_up_60"], CFG)
    N.narrative_section(reports["made_up_60"], "ar", "template")
    assert json.dumps(reports["made_up_60"], sort_keys=True, default=str) == before


# --- A6 number check ----------------------------------------------------------------------------


@pytest.fixture(scope="module")
def scored(payloads):
    text, o = text_for(payloads["priced_bursts"])
    return payloads["priced_bursts"], text, o


def test_the_template_passes_and_correct_rounding_is_accepted(scored):
    p, text, o = scored
    assert check(text, p, o, CFG) == []
    final = p["scores"]["final"]  # 87.5
    assert check(text.replace(f"is {final},", f"is {round(final)},"), p, o, CFG) == []
    assert check(text.replace("-2.2%", "-0.022"), p, o, CFG) == []  # a percent as a fraction
    assert check(text.replace("(82%)", "(0.82)"), p, o, CFG) == []


def test_a_changed_number_and_an_invented_percentage_are_caught(scored):
    p, text, o = scored
    assert check(text.replace("120 closed", "125 closed"), p, o, CFG) == [
        "number_not_in_payload: 125"]  # fmt: skip
    reasons = check(text.replace("Summary\n", "Summary\nYou win 63% of trades. "), p, o, CFG)
    assert reasons == ["number_not_in_payload: 63"]
    assert check(text + "\n١٢٠", p, o, CFG)[0] == "eastern_digits"


def test_a_missing_band_and_a_missing_section_are_caught(scored):
    p, text, o = scored
    band = CFG["text"]["en"]["band"].format(low="80", high="83.1")
    assert band in text and check(text.replace(band, ""), p, o, CFG) == ["missing_band"]
    assert check(text.replace("Strengths\n", ""), p, o, CFG) == ["missing_section: Strengths"]
    swapped = text.replace("Weaknesses\n", "@@\n").replace("Actions\n", "Weaknesses\n")
    assert "missing_section: Actions" in check(swapped.replace("@@\n", "Actions\n"), p, o, CFG)


def test_forbidden_phrases_unknown_types_and_judging_are_caught(scored):
    p, text, o = scored
    assert check(text + " Gold will rise next week.", p, o, CFG) == ["forbidden_phrase: will rise"]
    assert check(text + " You should buy now.", p, o, CFG) == [r"forbidden_phrase: re:\bbuy\b"]
    assert check(text + " You are a careless person.", p, o, CFG) == [
        "forbidden_phrase: you are a "]  # fmt: skip
    assert check(text + " It also resembles a gambler.", p, o, CFG) == ["unknown_type: gambler"]
    assert check(text.replace(CFG["text"]["en"]["closing"], ""), p, o, CFG) == ["missing_closing"]
    hindsight = "; this is a hindsight estimate that overstates the gain"
    assert check(text.replace(hindsight, ""), p, o, CFG) == ["missing_estimate_note"]


def test_the_withheld_case_is_checked(payloads):
    p = payloads["made_up_20"]
    text, o = text_for(p)
    assert check(text, p, o, CFG) == []
    T = CFG["text"]["en"]
    assert check(text.replace(T["withheld"], ""), p, o, CFG) == ["missing_withheld_sentence"]
    assert check(text + " Your grade is C.", p, o, CFG) == ["withheld_score_stated: grade"]
    text_ar, o_ar = text_for(p, "ar")
    assert check(text_ar.replace(CFG["text"]["ar"]["withheld"], ""), p, o_ar, CFG) == [
        "missing_withheld_sentence"]  # fmt: skip


def test_arabic_checks(payloads):
    p = payloads["priced_bursts"]
    text, o = text_for(p, "ar")
    assert check(text, p, o, CFG) == []
    assert check(text + " سيرتفع الذهب.", p, o, CFG) == ["forbidden_phrase: سيرتفع"]
    assert check(text + " ويشبه أيضا نمط المقامر.", p, o, CFG) == ["unknown_type: gambler"]
    assert check(text.replace("120", "121"), p, o, CFG) == ["number_not_in_payload: 121"]


# --- A2, A3, A7 template ------------------------------------------------------------------------


def test_the_template_passes_the_check_for_every_case_and_covers_every_rule(payloads):
    covered = set()
    for name, p in payloads.items():
        for lang in ("en", "ar"):
            text, o = text_for(p, lang)
            assert check(text, p, o, CFG) == [], (name, lang)
            assert not re.search(r"[\u0660-\u0669]", text)
            assert len(o.strengths) <= 3 and len(o.weaknesses) <= 3 and len(o.actions) <= 3
            covered |= set(o.rules)
    assert covered == ALL_RULES


def test_the_template_follows_the_wording_rules(payloads):
    t = {k: text_for(p)[0] for k, p in payloads.items()}
    assert "a cautious style, closer to disciplined" in t["cautious"]
    assert "an unplanned style, closer to gambler" in t["unplanned"]
    assert "cautious style" not in t["family_at_60"]
    assert "Your recent trades look more like revenge than your earlier ones (conservative)." in (
        t["style"])  # fmt: skip
    assert "became" not in t["style"]
    assert "possible sign, not a certain finding" in t["items"]
    assert "estimate; other trades assumed unchanged" in t["whatif"]
    assert "confidence in these results is low" in t["made_up_20"]
    assert "No score is given" in t["made_up_6"]
    for name in ("made_up_6", "made_up_20"):
        assert "final score is" not in t[name] and "grade" not in t[name]
    assert all(x.endswith(CFG["text"]["en"]["closing"]) for x in t.values())


def test_every_advice_key_has_english_and_arabic_text():
    from app.trader import weak_points as W
    from app.trader.engine.config import default_engine_config

    keys = set(W.SEGMENT_ADVICE.values()) | set(W.WHAT_IF_ADVICE.values())
    keys |= {"det_emotional_burst"} | {
        f"det_{d}" for d in W.DETECTORS if d not in ("revenge", "tilt")
    }
    keys |= {f"rule_{f}" for f in default_engine_config().score["features"]}
    keys |= {f"model_{f}" for f in default_engine_config().score["features"]}
    for key in keys:
        entry = CFG["features"][key.split("_", 1)[1]] if key.startswith(("rule_", "model_")) \
            else CFG["advice"][key]  # fmt: skip
        assert all(entry[k].strip() for k in ("en", "ar", "label_en", "label_ar")), key


def test_the_template_is_deterministic(reports):
    a = N.narrative_section(reports["priced_short"], "ar", "template")
    b = N.narrative_section(reports["priced_short"], "ar", "template")
    assert a == b and a["source"] == "template" and a["check"]["passed"]


# --- A5 regeneration and fallback ---------------------------------------------------------------


@dataclass
class FakeLLM:
    answers: list
    model: str = "fake-model"
    calls: int = 0

    def write(self, system, request):
        answer = self.answers[min(self.calls, len(self.answers) - 1)]
        self.calls += 1
        if isinstance(answer, Exception):
            raise answer
        return Reply(answer, self.model, None if answer else "error: ReadTimeout")


def run(report, llm, **kw):
    return N.narrative_section(report, "en", "auto", make_provider=lambda t: llm, **kw)


def test_a_passing_answer_is_used_without_regeneration(reports):
    good = N.narrative_section(reports["priced_bursts"], "en", "template")["text"]
    llm = FakeLLM([good])
    out = run(reports["priced_bursts"], llm)
    assert (out["source"], out["regenerated"], out["fallback_reason"], llm.calls) == (
        "llm", False, None, 1)  # fmt: skip
    assert out["model"] == "fake-model" and out["check"] == {"passed": True, "reasons": []}


def test_regeneration_happens_once_and_only_once(reports):
    good = N.narrative_section(reports["priced_bursts"], "en", "template")["text"]
    bad = good.replace("120 closed", "125 closed")
    llm = FakeLLM([bad, good])
    out = run(reports["priced_bursts"], llm)
    assert (out["source"], out["regenerated"], llm.calls) == ("llm", True, 2)
    llm = FakeLLM([bad, bad, good])
    out = run(reports["priced_bursts"], llm)
    assert (out["source"], out["regenerated"], out["fallback_reason"], llm.calls) == (
        "template", True, "rejected_twice", 2)  # fmt: skip
    assert out["text"] == good and out["check"]["passed"]


def test_fallbacks(reports, monkeypatch):
    r = reports["priced_bursts"]
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert N.narrative_section(r, "en", "auto")["fallback_reason"] == "no_key"
    assert N.narrative_section(r, "en", "template")["fallback_reason"] == "template_only"
    assert run(r, FakeLLM([None]))["fallback_reason"] == "timeout"  # the SDK's own timeout
    assert run(r, FakeLLM([RuntimeError("boom")]))["fallback_reason"].startswith("llm_error")
    out = run(r, FakeLLM(["x"]), budget_left=10.0)
    assert out["fallback_reason"] == "time_budget"


def test_a_hung_call_times_out_within_the_limits(reports, monkeypatch):
    import time

    class Slow(FakeLLM):
        def write(self, system, request):
            self.calls += 1
            time.sleep(1.0)
            return Reply("late", self.model)

    llm_cfg = dict(CFG["llm"]) | {
        "timeout_seconds": 0.2,
        "total_seconds": 0.5,
        "regenerate_min_left_seconds": 0.2,
    }
    monkeypatch.setitem(CFG, "llm", llm_cfg)
    llm, started = Slow([]), time.monotonic()
    out = run(reports["priced_bursts"], llm)
    assert out["fallback_reason"] == "timeout" and out["source"] == "template"
    took = time.monotonic() - started
    assert llm.calls == 2
    assert_within(took, 1.0, "two timed-out model calls")


class Clock:
    """A fake time.monotonic for the narrative module; each model call moves it on."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


def test_the_regeneration_needs_ten_seconds_of_the_budget_left(reports, monkeypatch):
    """E6b: 20 s a call, 30 s in all; the regeneration only with at least 10 s left."""
    good = N.narrative_section(reports["priced_bursts"], "en", "template")["text"]
    bad = good.replace("120 closed", "125 closed")
    clock = Clock()
    monkeypatch.setattr(N, "time", clock)

    class Timed(FakeLLM):
        def __init__(self, answers, seconds):
            super().__init__(answers)
            self.seconds = seconds

        def write(self, system, request):
            clock.now += self.seconds[min(self.calls, len(self.seconds) - 1)]
            return super().write(system, request)

    def go(llm):
        timeouts = []

        def make(timeout_s):
            timeouts.append(round(timeout_s, 6))
            return llm

        out = N.narrative_section(reports["priced_bursts"], "en", "auto", make_provider=make)
        return out, timeouts

    out, timeouts = go(Timed([None], [20.5]))  # the first call times out: 9.5 s left
    assert (out["fallback_reason"], out["regenerated"], timeouts) == ("timeout", False, [20.0])
    out, timeouts = go(Timed([bad, good], [19.0, 5.0]))  # rejected with 11 s left: regenerate
    assert (out["source"], out["regenerated"], timeouts) == ("llm", True, [20.0, 11.0])
    out, timeouts = go(Timed([bad, good], [21.0]))  # rejected with 9 s left: the template
    assert (out["source"], out["fallback_reason"], out["regenerated"], timeouts) == (
        "template", "rejected", False, [20.0])  # fmt: skip
    out, timeouts = go(Timed([bad, good], [20.0]))  # exactly 10 s left: regenerate
    assert out["regenerated"] and timeouts == [20.0, 10.0]


def test_the_time_limits_are_the_e6b_amendment():
    from app.trader.engine.config import file_hash

    llm = CFG["llm"]
    keys = ("timeout_seconds", "total_seconds", "regenerate_min_left_seconds", "max_calls",
            "min_budget_left_seconds")  # fmt: skip
    assert tuple(llm[k] for k in keys) == (20.0, 30.0, 10.0, 2, 30.0)
    assert CFG["narrative"]["id"] == "narrative_v1.1"
    registry = (Path(__file__).resolve().parents[2] / "docs/trader/registry.md").read_text(
        encoding="utf-8")  # fmt: skip
    assert f"`{file_hash(N.CONFIG_PATH.read_bytes())}`" in registry
    assert "E6b-narrative-v1.1" in registry


def test_the_key_never_appears_in_logs_or_the_report(reports, monkeypatch, caplog):
    from app.trader.narrative import llm as L

    class FailingClient:
        class models:  # noqa: N801
            @staticmethod
            def generate_content(**kw):
                raise ConnectionError(f"refused for key {FAKE_KEY}")

    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    real = L.provider

    def with_fake_client(cfg, timeout_s):
        p = real(cfg, timeout_s)
        p._client = FailingClient()
        return p

    monkeypatch.setattr(L, "provider", with_fake_client)
    caplog.set_level(logging.DEBUG)
    out = N.narrative_section(reports["priced_bursts"], "en", "auto")
    assert out["fallback_reason"] == "llm_error" and out["source"] == "template"
    assert FAKE_KEY not in caplog.text and FAKE_KEY not in json.dumps(out)
    assert "trader narrative status=fallback reason=llm_error" in caplog.text
    assert "Summary" not in caplog.text  # no text logged


def test_the_request_uses_temperature_zero_and_the_trader_model(monkeypatch):
    from app.trader.narrative import llm as L

    seen = {}

    class Client:
        class models:  # noqa: N801
            @staticmethod
            def generate_content(model, contents, config):
                seen.update(model=model, temperature=config.temperature,
                            max_tokens=config.max_output_tokens)  # fmt: skip
                raise TimeoutError

    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("TRADER_NARRATIVE_MODEL", "trader-model")
    p = L.provider(CFG, 10.0)
    p._client = Client()
    reply = p.write("system", "request")
    assert reply.text is None and reply.why_none == "error: TimeoutError"
    assert seen == {"model": "trader-model", "temperature": 0.0, "max_tokens": 2048}
    monkeypatch.delenv("TRADER_NARRATIVE_MODEL")
    monkeypatch.setenv("GEMINI_MODEL", "team-model")
    assert L.provider(CFG, 10.0).model == "team-model"
    monkeypatch.delenv("GEMINI_API_KEY")
    assert L.provider(CFG, 10.0) is None


# --- A8 report field and route ------------------------------------------------------------------


def test_the_narrative_leaves_every_other_field_unchanged(monkeypatch):
    from datetime import datetime

    when = datetime(2026, 12, 24, 12, 0)
    en = made_up_report(60, generated_at=when)
    ar = made_up_report(60, generated_at=when, lang="ar", narrative="template")
    monkeypatch.setattr(RV3, "narrative_section", lambda *a, **k: {"stub": True})
    stub = made_up_report(60, generated_at=when)
    for r in (en, ar):
        assert validate_report(r, "3") == []
    for key in en:
        if key not in ("narrative", "engine"):
            assert en[key] == ar[key] == stub[key], key
    assert en["engine"] == {"version": "trader-eval/0.7", "not_yet_available": []}
    assert (en["narrative"]["lang"], ar["narrative"]["lang"]) == ("en", "ar")
    assert ar["narrative"]["disclosure"] == CFG["text"]["ar"]["disclosure"]


def test_the_route_takes_lang_and_narrative_and_refuses_others():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.trader import api
    from tests.trader.conftest import fixture_bytes

    client = TestClient(app)
    body = {"file": ("r.html", fixture_bytes("scenario_fxpro_demo.html"))}
    ok = client.post(api.ROUTE + "?lang=ar&narrative=template", files=body)
    assert ok.status_code == 200 and ok.json()["narrative"]["lang"] == "ar"
    assert ok.json()["narrative"]["fallback_reason"] == "template_only"
    for query in ("?lang=fr", "?narrative=llm", "?other=1"):
        bad = client.post(api.ROUTE + query, files=body)
        assert (bad.status_code, bad.json()["detail"]["reason"]) == (400, "invalid_request")


def test_the_config_is_the_frozen_file():
    from app.trader.engine.config import file_hash

    assert file_hash(N.CONFIG_PATH.read_bytes()) == N.CONFIG_SHA256
    assert CFG["narrative"]["engine_version"] == RV3.ENGINE_VERSION


# --- guards -------------------------------------------------------------------------------------


def test_frozen_model_hashes_runtime_imports_and_dependencies_unchanged():
    from tests.trader import test_weak_points_e5c as T5C

    T5C.test_the_frozen_artifacts_keep_their_hashes()
    T5C.test_no_lightgbm_or_sklearn_no_test_split_and_dependencies_unchanged()


def test_the_test_split_was_opened_once():
    from tests.trader.test_price_guard import test_the_test_split_was_opened_once as once

    once()
