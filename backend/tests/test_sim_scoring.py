"""Coach simulator score and report (docs/coach-simulator.md): every rule moves the score the
documented way, mistakes carry their trade and time, the report rejects invented numbers and
the template always answers. Pure: no database, no model."""

from datetime import UTC, datetime, timedelta

import pytest

from app.sim import engine, report, scoring
from app.sim.engine import Bar
from app.sim.scenarios import BY_KEY

T0 = datetime(2022, 9, 13, 12, 0, tzinfo=UTC)
SC = BY_KEY["gold-rates-2022-09"]


def bar(i: int, o: float, h: float, lo: float, c: float) -> Bar:
    return Bar(ts=T0 + timedelta(minutes=i), open=o, high=h, low=lo, close=c)


def flat(i: int, p: float) -> Bar:
    return bar(i, p, p, p, p)


def fresh() -> engine.SimState:
    state = engine.new_state(SC)
    engine.warm_up(state, flat(-1, 1700))
    return state


def finding(result, key):
    return next(f for f in result["findings"] if f["key"] == key)


def disciplined() -> engine.SimState:
    """Two trades, 0.5% risk each, stops and 2R targets, one winner one loser, no news."""
    s = fresh()
    engine.place_order(s, side="buy", type_="market", lots=0.05, stop_loss=1690, take_profit=1720)
    engine.step(s, bar(0, 1700, 1721, 1699, 1715))  # take profit at 1720
    engine.step(s, flat(30, 1715))
    engine.place_order(s, side="sell", type_="market", lots=0.05, stop_loss=1725, take_profit=1695)
    engine.step(s, bar(31, 1715, 1726, 1714, 1720))  # stop at 1725
    engine.finish(s)
    return s


def test_no_trades_has_no_score_and_a_template_report():
    s = fresh()
    engine.finish(s)
    result = scoring.score(s, scoring.Context())
    assert result["status"] == "no_trades" and result["total"] is None
    r = report.template(result)
    assert "ما فتحت" in r.summary


def test_disciplined_session_scores_high():
    s = disciplined()
    result = scoring.score(s, scoring.Context(trading_days=1))
    assert result["status"] == "scored"
    assert finding(result, "stop_coverage")["points"] == 15
    assert finding(result, "risk_per_trade")["points"] == 10  # about 0.5%
    assert finding(result, "planned_rr")["points"] == 5
    assert finding(result, "stop_widened")["points"] == 8
    assert finding(result, "revenge")["points"] == 7
    assert result["mistakes"] == []
    assert result["total"] >= 70 and result["grade"] in {"A", "B"}
    assert set(result["axes"]) == {"risk", "execution", "discipline", "outcome"}


def test_reckless_session_scores_low_with_named_mistakes():
    s = fresh()
    # 3 lots, no stop, before a CPI release at 12:30
    engine.place_order(s, side="buy", type_="market", lots=3)
    engine.step(s, bar(0, 1700, 1701, 1680, 1685))
    engine.close_position(s, s.positions[0].id)
    # revenge: same size right after the loss, with a stop that is then widened
    engine.place_order(s, side="sell", type_="market", lots=3, stop_loss=1690)
    engine.update_levels(s, s.positions[0].id, stop_loss=1700, take_profit=None)
    engine.step(s, bar(2, 1685, 1701, 1684, 1699))
    engine.finish(s)
    ctx = scoring.Context(events=[(T0 + timedelta(minutes=10), "CPI m/m")], trading_days=1)
    result = scoring.score(s, ctx)
    kinds = {m["kind"] for m in result["mistakes"]}
    assert {"no_stop", "revenge", "stop_widened", "news_risk", "oversized"} <= kinds
    assert finding(result, "stop_coverage")["points"] == pytest.approx(7.5)
    assert finding(result, "stop_widened")["points"] == 4
    assert finding(result, "revenge")["points"] == 3.5
    assert result["total"] < 40 and result["grade"] == "F"
    assert all(m["trade_id"] for m in result["mistakes"])


def test_stop_set_within_grace_counts():
    s = fresh()
    engine.place_order(s, side="buy", type_="market", lots=0.05)
    engine.step(s, flat(0, 1700))
    engine.update_levels(s, s.positions[0].id, stop_loss=1690, take_profit=None)
    engine.finish(s)
    result = scoring.score(s, scoring.Context())
    assert finding(result, "stop_coverage")["points"] == 15


def test_entry_timing_uses_atr():
    s = disciplined()
    ids = [t.id for t in s.trades]
    good = scoring.score(s, scoring.Context(atr_at_entry=dict.fromkeys(ids, 50.0)))
    bad = scoring.score(s, scoring.Context(atr_at_entry=dict.fromkeys(ids, 0.1)))
    assert finding(good, "entry_timing")["points"] == 4
    assert finding(bad, "entry_timing")["points"] < 4  # the stopped trade went 10 against


def test_report_number_check():
    s = disciplined()
    result = scoring.score(s, scoring.Context())
    facts = report.facts(SC, s, result)
    ok = report.Report(
        summary=f"درجتك {result['total']} من 100 والصفقة #1 كانت جيدة.",
        strengths=["وقف على كل صفقة"],
        mistakes=[],
        drills=["تمرين 1", "تمرين 2", "تمرين 3"],
    )
    assert report.invented(ok, facts) == []
    bad = ok.model_copy(update={"summary": "ربحت 4321 دولار بسعر 1987.5"})
    assert 4321.0 in report.invented(bad, facts)
    arabic = ok.model_copy(update={"summary": "درجتك ٩٩٫٧ من ١٠٠"})
    assert report.invented(arabic, facts) == [99.7]


def test_template_report_cites_mistakes():
    s = fresh()
    engine.place_order(s, side="buy", type_="market", lots=3)
    engine.step(s, bar(0, 1700, 1701, 1690, 1695))
    engine.finish(s)
    result = scoring.score(s, scoring.Context())
    r = report.template(result)
    assert r.mistakes and "#" in r.mistakes[0].detail
    assert len(r.drills) == 3
    assert report.invented(r, report.facts(SC, s, result)) == []


async def test_build_falls_back_to_template_without_a_model(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    monkeypatch.setattr(get_settings(), "ai_llm_provider", "gemini")
    s = disciplined()
    result = scoring.score(s, scoring.Context())
    built = await report.build(SC, s, result)
    assert built["source"] == "template" and built["model"] is None
    assert built["summary"]


async def test_build_uses_a_valid_model_answer(monkeypatch):
    s = disciplined()
    result = scoring.score(s, scoring.Context())
    answer = report.Report(
        summary=f"درجتك {result['total']} من 100.",
        strengths=["التزمت بالوقف"],
        mistakes=[{"title": "خروج", "detail": "الصفقة #3 خسرت."}],
        drills=["أ", "ب", "ج"],
    )

    async def fake(data, budget):
        return report._parse(answer.model_dump_json(), data), "test-model"

    monkeypatch.setattr(report, "_ask", fake)
    built = await report.build(SC, s, result)
    assert built["source"] == "model" and built["model"] == "test-model"
    assert built["mistakes"][0]["detail"] == "الصفقة #3 خسرت."


# --- Fadi's review (2026-12-12) ----------------------------------------------------------------


def test_a_missing_stop_is_counted_once():
    """One stopless trade among disciplined ones loses the stop points only, not the risk,
    R:R or news points again."""
    s = fresh()
    engine.place_order(s, side="buy", type_="market", lots=0.05, stop_loss=1690, take_profit=1720)
    engine.step(s, bar(0, 1700, 1721, 1699, 1715))
    engine.place_order(s, side="buy", type_="market", lots=0.01)  # no stop, tiny
    engine.step(s, flat(1, 1716))
    engine.finish(s)
    result = scoring.score(s, scoring.Context(events=[(T0 + timedelta(minutes=5), "CPI")]))
    assert finding(result, "stop_coverage")["points"] == 7.5
    assert finding(result, "risk_per_trade")["points"] == 10
    assert finding(result, "planned_rr")["points"] == 5
    assert finding(result, "news")["points"] == 5


def test_a_stopless_or_oversized_trade_caps_the_total():
    s = fresh()
    engine.place_order(s, side="buy", type_="market", lots=0.02)  # no stop, small, wins
    engine.step(s, bar(0, 1700, 1760, 1699, 1750))
    engine.close_position(s, s.positions[0].id)
    engine.finish(s)
    result = scoring.score(s, scoring.Context())
    assert result["cap"] == scoring.RISK_CAP
    assert result["total"] <= scoring.RISK_CAP
    assert "انحدّت" in report.template(result).summary
    tidy = scoring.score(disciplined(), scoring.Context())
    assert tidy["cap"] is None and tidy["capped"] is False


def test_outcome_is_in_r():
    """The same 1R loss scores the same whatever the dollar size."""
    totals = []
    for lots, sl in ((0.05, 1690), (0.01, 1650)):  # $50 at 10 points, $50 at 50 points
        s = fresh()
        engine.place_order(s, side="buy", type_="market", lots=lots, stop_loss=sl)
        engine.step(s, bar(0, 1700, 1700, sl - 1, sl))
        engine.finish(s)
        result = scoring.score(s, scoring.Context())
        totals.append(finding(result, "return"))
    assert totals[0]["points"] == totals[1]["points"]
    assert -1.2 < totals[0]["value"] < -0.9


def test_waiting_out_a_release_keeps_the_news_points():
    s = disciplined()
    far = T0 + timedelta(hours=5)
    result = scoring.score(s, scoring.Context(events=[(far, "NFP")]))
    assert finding(result, "news")["points"] == 5


def winner_then_back(manage: str | None) -> engine.SimState:
    """A 1R stop, the price runs 2R for it, then comes back to the stop (or to the entry)."""
    s = fresh()
    engine.place_order(s, side="buy", type_="market", lots=0.05, stop_loss=1690, take_profit=1740)
    (p,) = s.positions
    engine.step(s, bar(0, 1700, 1721, 1699, 1720))  # +2R
    if manage == "breakeven":
        engine.update_levels(s, p.id, stop_loss=1700, take_profit=1740)
    elif manage == "partial":
        engine.close_position(s, p.id, lots=0.03)
    elif manage == "early_partial":
        engine.step(s, flat(1, 1705))
        engine.close_position(s, p.id, lots=0.03)
    engine.step(s, bar(2, 1705, 1706, 1680, 1685))  # back through the entry
    engine.finish(s)
    return s


@pytest.mark.parametrize(
    ("manage", "points"),
    [(None, 0.0), ("breakeven", 5.0), ("partial", 5.0), ("early_partial", 2.5)],
)
def test_management_rewards_securing_a_winner(manage, points):
    result = scoring.score(winner_then_back(manage), scoring.Context(trading_days=1))
    f = finding(result, "management")
    assert f["points"] == points and f["max"] == 5
    gave_back = [m for m in result["mistakes"] if m["kind"] == "gave_back"]
    assert bool(gave_back) == (manage is None)


def test_a_partial_close_is_scored_with_its_position():
    result = scoring.score(winner_then_back("partial"), scoring.Context(trading_days=1))
    assert result["trades"] == 1
    assert "التحريكات" not in finding(result, "management")["detail_ar"]


def test_level_moves_are_listed():
    result = scoring.score(winner_then_back("breakeven"), scoring.Context(trading_days=1))
    assert "الوقف 1690" in finding(result, "management")["detail_ar"]


def test_management_full_when_the_1r_is_kept_or_never_reached():
    result = scoring.score(disciplined(), scoring.Context(trading_days=1))
    assert finding(result, "management")["points"] == 5
    assert sum(a["max"] for a in result["axes"].values()) == 100
