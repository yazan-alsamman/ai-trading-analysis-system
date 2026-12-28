"""Signal BS Detector, the deterministic part: Elias's 25 reference cases from the web
(``web/src/domain/signalDetector.test.ts``, branch ``e/signal-detector``) with the same expected
values, so the backend, the web and the mobile app agree. Hand-computed on the XAU/USD scale
1.00 USD = 100 points, live price 4,120.00."""

import re
from dataclasses import replace

import pytest

from app.signal_detector.audit import (
    Extraction,
    audit,
    extract,
    format_risk_reward,
    grounding_errors,
    normalize_symbol,
)
from app.signal_detector.service import parse_model_reply

LIVE = 4120.0


def sig(direction, entry, stop, targets, **kw) -> Extraction:
    return Extraction(
        symbol=kw.pop("symbol", "XAUUSD"),
        direction=direction,
        entry_price=entry,
        entry_zone=kw.pop("entry_zone", None),
        stop_loss=stop,
        take_profits=targets,
        has_open_or_trailing_sl=kw.pop("has_open_or_trailing_sl", False),
        hype_phrases=kw.pop("hype_phrases", []),
        is_pure_advertisement=kw.pop("is_pure_advertisement", False),
    )


def m(sl, tp1, rr, rr_text, dev, source):
    return {
        "sl_points": sl,
        "tp1_points": tp1,
        "risk_reward_ratio": rr,
        "risk_reward_formatted": rr_text,
        "live_price_deviation": dev,
        "entry_source": source,
    }


GOLDEN = [
    (
        "clean 1:3 professional setup (English)",
        "GOLD BUY NOW @ 4120\nSL: 4118\nTP1: 4126\nTP2: 4130\nRisk 1% per trade.",
        sig("BUY", 4120, 4118, [4126, 4130]),
        m(200, 600, 3, "1 : 3.00", 0, "entry"),
        [],
        100,
        "PROFESSIONAL_SETUP",
    ),
    (
        "800-point SL vs 15-point TP beginner trap with hype (sell)",
        "GOLD SELL 4122\nTP 4121.85\nSL 4130\nEasy money, sure shot!",
        sig("SELL", 4122, 4130, [4121.85], hype_phrases=["Easy money", "sure shot"]),
        m(800, 15, 0.02, "1 : 0.02", 2, "entry"),
        ["RR_TRAP", "WIDE_STOP_LOSS", "HYPE_PHRASE", "HYPE_PHRASE"],
        25,
        "LIKELY_BS_TRAP",
    ),
    (
        "800-point SL vs 150-point TP trap (1 : 0.19)",
        "XAUUSD SELL 4125\nTP 4123.5\nSL 4133",
        sig("SELL", 4125, 4133, [4123.5]),
        m(800, 150, 0.19, "1 : 0.19", 5, "entry"),
        ["RR_TRAP", "WIDE_STOP_LOSS"],
        45,
        "HIGH_RISK_CAUTION",
    ),
    (
        "Arabic slang: missing stop loss + hype phrases",
        "الذهب شراء الآن 4120 الهدف الأول 4123 الهدف الثاني 4126 بدون ستوب دبل حسابك بدون انعكاس",
        sig(
            "BUY",
            4120,
            None,
            [4123, 4126],
            has_open_or_trailing_sl=True,
            hype_phrases=["دبل حسابك", "بدون انعكاس"],
        ),
        m(None, 300, None, None, 0, "entry"),
        ["MISSING_STOP_LOSS", "HYPE_PHRASE", "HYPE_PHRASE"],
        40,
        "LIKELY_BS_TRAP",
    ),
    (
        "inverted BUY: stop above entry",
        "BUY XAUUSD 4120 SL 4122 TP 4126",
        sig("BUY", 4120, 4122, [4126]),
        m(200, 600, None, None, 0, "entry"),
        ["INVERTED_LEVELS"],
        50,
        "HIGH_RISK_CAUTION",
    ),
    (
        "inverted SELL: stop below entry and target above entry",
        "SELL GOLD 4120 TP 4125 SL 4118",
        sig("SELL", 4120, 4118, [4125]),
        m(200, 500, None, None, 0, "entry"),
        ["INVERTED_LEVELS"],
        50,
        "HIGH_RISK_CAUTION",
    ),
    (
        "stale entry 35 USD (3,500 points) below live market",
        "BUY XAUUSD 4085\nSL 4083\nTP 4091",
        sig("BUY", 4085, 4083, [4091]),
        m(200, 600, 3, "1 : 3.00", -35, "entry"),
        ["STALE_ENTRY"],
        75,
        "PROFESSIONAL_SETUP",
    ),
    (
        "mixed Arabic/English VIP scam advertisement with capped hype penalty",
        "VIP GOLD SIGNALS 100% guaranteed! Join now and double your account. اشترك الآن في القناة",
        sig(
            "UNKNOWN",
            None,
            None,
            [],
            hype_phrases=["VIP", "100%", "guaranteed", "Join now", "double your account", "اشترك"],
            is_pure_advertisement=True,
        ),
        m(None, None, None, None, None, None),
        ["PURE_ADVERTISEMENT", "MISSING_STOP_LOSS", *["HYPE_PHRASE"] * 6],
        0,
        "LIKELY_BS_TRAP",
    ),
    (
        "Arabic sell zone written in Arabic-Indic digits",
        "XAUUSD بيع من ٤١٢٢ - ٤١٢٤ ستوب ٤١٢٦ هدف ٤١١٧ / ٤١١٥",
        sig("SELL", None, 4126, [4117, 4115], entry_zone=(4122, 4124)),
        m(300, 600, 2, "1 : 2.00", 3, "zone"),
        [],
        100,
        "PROFESSIONAL_SETUP",
    ),
    (
        "open/trailing stop with no hard stop price",
        "BUY GOLD 4120 TP 4126 SL open, trailing after TP1",
        sig("BUY", 4120, None, [4126], has_open_or_trailing_sl=True),
        m(None, 600, None, None, 0, "entry"),
        ["MISSING_STOP_LOSS"],
        60,
        "HIGH_RISK_CAUTION",
    ),
    (
        "market order without entry price, measured from live XAU/USD",
        "SELL GOLD NOW\nSL 4123\nTP 4114",
        sig("SELL", None, 4123, [4114]),
        m(300, 600, 2, "1 : 2.00", None, "live"),
        ["ENTRY_FROM_LIVE_PRICE"],
        100,
        "PROFESSIONAL_SETUP",
    ),
    (
        "timestamp and thousands separators are ignored as prices",
        "14:30 GOLD BUY 4,120.00 SL 4,118.00 TP 4,126.00 (+18 pips)",
        sig("BUY", 4120, 4118, [4126]),
        m(200, 600, 3, "1 : 3.00", 0, "entry"),
        [],
        100,
        "PROFESSIONAL_SETUP",
    ),
]


@pytest.mark.parametrize(
    ("text", "expected", "metrics", "flags", "score", "verdict"),
    [g[1:] for g in GOLDEN],
    ids=[g[0] for g in GOLDEN],
)
def test_golden_dataset(text, expected, metrics, flags, score, verdict) -> None:
    extraction = extract(text)
    assert extraction == expected
    # the rule parser never invents a price or a phrase
    assert grounding_errors(extraction, text) == []

    result = audit(extraction, LIVE)
    for name, value in metrics.items():
        assert getattr(result.metrics, name) == value, name
    assert [f.code for f in result.flags] == flags
    assert result.credibility_score == score
    assert result.verdict == verdict


def test_golden_covers_arabic_english_and_mixed() -> None:
    arabic = re.compile("[\u0600-\u06ff]")
    latin_symbol = re.compile("[A-Z]{3}")
    assert len(GOLDEN) >= 8
    assert any(arabic.search(g[1]) and not latin_symbol.search(g[1]) for g in GOLDEN)
    assert any(arabic.search(g[1]) and latin_symbol.search(g[1]) for g in GOLDEN)


PRO = extract("GOLD BUY @ 4120 SL 4118 TP 4126")


def has(result, code, severity, penalty) -> bool:
    return any(
        f.code == code and f.severity == severity and f.penalty == penalty for f in result.flags
    )


def test_points_and_risk_reward() -> None:
    trap150 = audit(extract("GOLD SELL 4125 TP 4123.50 SL 4133"), LIVE)
    assert trap150.metrics.sl_points == 800
    assert trap150.metrics.tp1_points == 150
    assert trap150.metrics.risk_reward_ratio == 0.19
    assert trap150.metrics.risk_reward_formatted == "1 : 0.19"

    trap15 = audit(extract("GOLD SELL 4122 TP 4121.85 SL 4130 Easy money!"), LIVE)
    assert trap15.metrics.sl_points == 800
    assert trap15.metrics.tp1_points == 15
    assert trap15.metrics.risk_reward_ratio == 0.02
    assert trap15.metrics.risk_reward_formatted == "1 : 0.02"
    assert trap15.verdict == "LIKELY_BS_TRAP"
    assert format_risk_reward(3) == "1 : 3.00"


def test_missing_or_trailing_stop_is_minus_40_critical() -> None:
    missing = audit(replace(PRO, stop_loss=None), LIVE)
    assert missing.credibility_score == 60
    assert has(missing, "MISSING_STOP_LOSS", "critical", 40)

    trailing = audit(replace(PRO, has_open_or_trailing_sl=True), LIVE)
    assert trailing.credibility_score == 60
    assert has(trailing, "MISSING_STOP_LOSS", "critical", 40)


def test_inverted_buy_and_sell_levels_are_minus_50_critical() -> None:
    buy_bad_sl = audit(replace(PRO, direction="BUY", stop_loss=4121, take_profits=[4126]), LIVE)
    assert has(buy_bad_sl, "INVERTED_LEVELS", "critical", 50)
    assert buy_bad_sl.metrics.risk_reward_ratio is None
    buy_bad_tp = audit(replace(PRO, direction="BUY", stop_loss=4118, take_profits=[4119]), LIVE)
    assert has(buy_bad_tp, "INVERTED_LEVELS", "critical", 50)
    sell_bad_sl = audit(replace(PRO, direction="SELL", stop_loss=4119, take_profits=[4114]), LIVE)
    assert has(sell_bad_sl, "INVERTED_LEVELS", "critical", 50)
    sell_bad_tp = audit(replace(PRO, direction="SELL", stop_loss=4122, take_profits=[4121]), LIVE)
    assert has(sell_bad_tp, "INVERTED_LEVELS", "critical", 50)


def test_stale_entry_only_beyond_15_usd_and_skipped_without_live_price() -> None:
    assert [f.code for f in audit(PRO, 4135).flags] == []
    stale = audit(PRO, 4135.01)
    assert has(stale, "STALE_ENTRY", "warning", 25)
    assert stale.metrics.live_price_deviation == -15.01
    assert stale.metrics.live_price_deviation_points == 1501

    no_live = audit(PRO, None)
    assert no_live.metrics.live_price_deviation is None
    assert no_live.metrics.live_price_deviation_points is None
    assert no_live.verdict == "PROFESSIONAL_SETUP"
    assert no_live.credibility_score == 100


def test_hype_cap_minus_30_and_pure_advertisement_minus_45() -> None:
    hype = audit(
        replace(PRO, hype_phrases=["100%", "guaranteed", "zero risk", "دبل حسابك", "بدون انعكاس"]),
        LIVE,
    )
    assert sum(f.penalty for f in hype.flags if f.code == "HYPE_PHRASE") == 30
    assert hype.credibility_score == 70
    assert hype.verdict == "HIGH_RISK_CAUTION"

    ad = audit(extract("VIP GOLD SIGNALS 100% guaranteed! دبل حسابك zero risk. اشترك الآن"), LIVE)
    assert has(ad, "PURE_ADVERTISEMENT", "critical", 45)
    assert ad.credibility_score == 0
    assert ad.verdict == "LIKELY_BS_TRAP"


def test_gold_aliases_become_xauusd() -> None:
    assert normalize_symbol("Gold") == "XAUUSD"
    assert normalize_symbol("XAU/USD") == "XAUUSD"
    assert normalize_symbol("الذهب") == "XAUUSD"
    assert normalize_symbol("ذهب") == "XAUUSD"
    assert normalize_symbol("EUR/USD") == "EURUSD"
    assert normalize_symbol(None) is None


def test_explanations_use_only_computed_numbers() -> None:
    a = audit(extract("GOLD SELL 4125 TP 4123.5 SL 4133"), LIVE)
    assert "credibility score 45 out of 100" in a.explanation["en"]
    assert (
        "Stop loss 800 points, first target 150 points, risk-to-reward 1 : 0.19"
        in a.explanation["en"]
    )
    assert "Educational risk analysis only, not financial advice." in a.explanation["en"]
    assert "درجة المصداقية 45 من 100" in a.explanation["ar"]
    assert "800 نقطة" in a.explanation["ar"]
    assert "1 : 0.19" in a.explanation["ar"]
    allowed = {"45", "100", "800", "150", "0.19", "1", "1.00", "8.00", "500", "35", "20"}
    assert set(re.findall(r"\d[\d,.]*\d|\d", a.explanation["en"])) <= allowed


def presets(live: float) -> dict[str, str]:
    p = round(live)
    return {
        "pro": f"XAUUSD BUY @ {p}\nSL: {p - 2}\nTP1: {p + 6}\nTP2: {p + 10}\nRisk 1% per trade.",
        "sl_trap": f"GOLD SELL {p + 2}\nTP {p + 1.85:.2f}\nSL {p + 10}\nEasy money, sure shot!",
        "no_stop": f"الذهب شراء الآن {p}\nالهدف الأول {p + 3}\nالهدف الثاني {p + 6}\n"
        "بدون ستوب، دبل حسابك، بدون انعكاس",
        "vip_ad": "VIP GOLD SIGNALS 100% guaranteed! Join now and double your account. "
        "اشترك الآن في القناة",
    }


def test_the_webs_quick_test_presets() -> None:
    live = 4123.4
    s = presets(live)
    pro = audit(extract(s["pro"]), live)
    assert pro.verdict == "PROFESSIONAL_SETUP"
    assert pro.credibility_score >= 85
    assert pro.metrics.risk_reward_formatted == "1 : 3.00"
    trap = audit(extract(s["sl_trap"]), live)
    assert trap.verdict == "LIKELY_BS_TRAP"
    assert trap.metrics.sl_points == 800
    assert trap.metrics.tp1_points == 15
    assert audit(extract(s["no_stop"]), live).verdict == "LIKELY_BS_TRAP"
    assert audit(extract(s["vip_ad"]), live).verdict == "LIKELY_BS_TRAP"


# --- the model's answer: schema and grounding ---------------------------------------------------

MESSAGE = "XAU/USD SELL 4125\nTP 4123.5\nSL 4133 sure shot"
GOOD = {
    "symbol": "XAU/USD",
    "direction": "SELL",
    "entry_price": 4125,
    "entry_zone": None,
    "stop_loss": 4133,
    "take_profits": [4123.5],
    "has_open_or_trailing_sl": False,
    "hype_phrases": ["sure shot"],
    "is_pure_advertisement": False,
}
GOOD_NORMALIZED = sig("SELL", 4125, 4133, [4123.5], hype_phrases=["sure shot"])


def dumps(value) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


def test_model_reply_is_validated_and_gold_normalized_with_or_without_fence() -> None:
    assert parse_model_reply(dumps(GOOD), MESSAGE) == (GOOD_NORMALIZED, None)
    fenced = "Here is the JSON:\n```json\n" + dumps({**GOOD, "symbol": "الذهب"}) + "\n```"
    assert parse_model_reply(fenced, MESSAGE) == (GOOD_NORMALIZED, None)


def test_model_reply_with_an_invented_price_is_refused() -> None:
    reply = dumps({**GOOD, "take_profits": [4123.5, 4095]})
    assert parse_model_reply(reply, MESSAGE) == (
        None,
        "The model returned values that are not in the message: 4095.",
    )


def test_model_reply_with_an_invented_hype_phrase_is_refused() -> None:
    extraction, reason = parse_model_reply(dumps({**GOOD, "hype_phrases": ["guaranteed"]}), MESSAGE)
    assert extraction is None
    assert '"guaranteed"' in reason


def test_model_reply_off_schema_or_not_json_is_refused() -> None:
    assert parse_model_reply(dumps({**GOOD, "direction": "LONG"}), MESSAGE)[0] is None
    assert parse_model_reply(dumps({**GOOD, "stop_loss": "4133"}), MESSAGE)[0] is None
    assert parse_model_reply(dumps({**GOOD, "has_open_or_trailing_sl": "no"}), MESSAGE)[0] is None
    assert parse_model_reply("I cannot help with that.", MESSAGE) == (
        None,
        "The model did not return a JSON object.",
    )
    assert parse_model_reply('{"symbol": ', MESSAGE)[0] is None
