"""POST /api/v1/ai/signal-detector (docs/signal-detector.md): the model's grounded extraction,
the fallback to the rule parser (model off, failing, out of quota, inventing a price), the live
price (sent, or the latest XAU/USD close), validation and auth. The model is a fake."""

import json

import pytest
from google.genai import errors
from httpx import AsyncClient

from app.assistant import chat
from app.core.config import get_settings
from app.signal_detector import service
from tests.test_ai_chat import alice as alice  # the fixtures
from tests.test_ai_chat import answer
from tests.test_ai_chat import gold as gold
from tests.test_chart_vision import FAKE_KEY, FakeClient

URL = "/api/v1/ai/signal-detector"
TEXT = "XAUUSD BUY @ 2404\nSL: 2402\nTP1: 2410"
GOOD = {
    "symbol": "XAUUSD",
    "direction": "BUY",
    "entry_price": 2404,
    "entry_zone": None,
    "stop_loss": 2402,
    "take_profits": [2410],
    "has_open_or_trailing_sl": False,
    "hype_phrases": [],
    "is_pure_advertisement": False,
}


@pytest.fixture
async def fake(monkeypatch: pytest.MonkeyPatch, redis_client):
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", FAKE_KEY)
    monkeypatch.setattr(settings, "ai_chat_enabled", True)
    client = FakeClient(answer(text=json.dumps(GOOD)))
    monkeypatch.setattr(chat, "get_client", lambda: client)
    async for key in redis_client.scan_iter(f"{chat.QUOTA_PREFIX}*"):
        await redis_client.delete(key)
    yield client
    async for key in redis_client.scan_iter(f"{chat.QUOTA_PREFIX}*"):
        await redis_client.delete(key)


async def used(client: AsyncClient, headers) -> int:
    return (await client.get("/api/v1/ai/chat/quota", headers=headers)).json()["used"]


async def test_model_extraction_with_the_latest_gold_price(
    client: AsyncClient,
    alice,
    gold,
    fake,
) -> None:
    _, headers = alice
    res = await client.post(URL, json={"text": TEXT}, headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["meta"]["method"] == "model" and data["meta"]["note"] is None
    assert data["meta"]["model"] == chat.model_name()
    assert data["extraction"] == {**GOOD, "take_profits": [2410.0]}
    # the fixture's latest 1m close is 2,404.50
    assert data["meta"]["live_price_source"] == "market" and data["meta"]["live_price_at"]
    assert data["metrics"] == {
        "entry_reference": 2404.0,
        "entry_source": "entry",
        "sl_points": 200.0,
        "tp1_points": 600.0,
        "risk_reward_ratio": 3.0,
        "risk_reward_formatted": "1 : 3.00",
        "live_price": 2404.5,
        "live_price_deviation": -0.5,
        "live_price_deviation_points": 50.0,
    }
    assert data["flags"] == []
    assert data["credibility_score"] == 100 and data["verdict"] == "PROFESSIONAL_SETUP"
    assert "credibility score 100 out of 100" in data["explanation"]["en"]
    assert "درجة المصداقية 100 من 100" in data["explanation"]["ar"]
    assert data["disclaimer"] == "Educational risk analysis only, not financial advice."

    call = fake.calls[0]
    assert call["config"].system_instruction == service.SYSTEM_PROMPT
    assert call["config"].temperature == 0
    assert call["contents"][0].parts[0].text == f"<message>\n{TEXT}\n</message>"
    assert await used(client, headers) == 1


async def test_live_price_from_the_request_and_stale_entry(
    client: AsyncClient,
    alice,
    gold,
    fake,
) -> None:
    _, headers = alice
    res = await client.post(URL, json={"text": TEXT, "live_price": 2440}, headers=headers)
    data = res.json()
    assert data["meta"]["live_price_source"] == "request" and data["meta"]["live_price_at"] is None
    assert data["metrics"]["live_price_deviation"] == -36.0
    assert [f["code"] for f in data["flags"]] == ["STALE_ENTRY"]
    flag = data["flags"][0]
    assert flag["severity"] == "warning" and flag["penalty"] == 25
    assert flag["title"]["ar"] and flag["en"] and flag["ar"]
    assert data["credibility_score"] == 75


async def test_an_invented_price_falls_back_to_the_rules(
    client: AsyncClient,
    alice,
    fake,
) -> None:
    _, headers = alice
    fake.answers[:] = [answer(text=json.dumps({**GOOD, "take_profits": [2410, 2420]}))]
    res = await client.post(URL, json={"text": TEXT, "live_price": 2404}, headers=headers)
    data = res.json()
    assert data["meta"]["method"] == "rules"
    assert "not in the message: 2420" in data["meta"]["note"]
    assert data["extraction"]["take_profits"] == [2410.0]
    assert data["credibility_score"] == 100
    assert await used(client, headers) == 1  # the model ran


async def test_model_errors_fall_back_and_give_the_unit_back(
    client: AsyncClient,
    alice,
    fake,
) -> None:
    _, headers = alice
    fake.answers[:] = [errors.ServerError(503, {"error": {"code": 503, "message": "down"}})]
    res = await client.post(URL, json={"text": TEXT}, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["meta"]["method"] == "rules" and "could not be used" in data["meta"]["note"]
    assert data["extraction"]["entry_price"] == 2404.0
    # no XAU/USD candles in this test: no live price, the stale-entry rule is skipped
    assert data["metrics"]["live_price"] is None and data["meta"]["live_price_source"] is None
    fake.answers[:] = [answer(text="I cannot help with that.")]
    data = (await client.post(URL, json={"text": TEXT}, headers=headers)).json()
    assert data["meta"]["note"].startswith("The model did not return a JSON object.")
    assert await used(client, headers) == 1  # only the answered call counted


async def test_quota_used_up_falls_back(
    client: AsyncClient,
    alice,
    fake,
    monkeypatch,
) -> None:
    _, headers = alice
    monkeypatch.setattr(get_settings(), "ai_chat_daily_limit_trader", 0)
    res = await client.post(URL, json={"text": TEXT}, headers=headers)
    assert res.status_code == 200
    assert "quota is used up" in res.json()["meta"]["note"]
    assert fake.calls == []


async def test_not_configured_uses_the_rules(
    client: AsyncClient,
    alice,
    monkeypatch,
) -> None:
    _, headers = alice
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    text = "VIP GOLD SIGNALS 100% guaranteed! Join now and double your account. اشترك الآن"
    data = (await client.post(URL, json={"text": text}, headers=headers)).json()
    assert data["meta"] == {
        "method": "rules",
        "model": None,
        "note": "The AI model is not configured on the server. The built-in rules read the "
        "message.",
        "live_price_source": None,
        "live_price_at": None,
    }
    assert data["extraction"]["is_pure_advertisement"] is True
    assert data["credibility_score"] == 0 and data["verdict"] == "LIKELY_BS_TRAP"


async def test_another_symbol_is_not_compared_with_gold(
    client: AsyncClient,
    alice,
    gold,
    monkeypatch,
) -> None:
    _, headers = alice
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    data = (
        await client.post(
            URL, json={"text": "EURUSD BUY 1.0850 SL 1.0830 TP 1.0900"}, headers=headers
        )
    ).json()
    assert data["extraction"]["symbol"] == "EURUSD"
    assert data["metrics"]["live_price"] is None
    assert "XAU/USD only" in data["meta"]["note"]


async def test_validation_and_auth(client: AsyncClient, alice) -> None:
    _, headers = alice
    for body in (
        {"text": ""},
        {"text": "   "},
        {"text": "x" * 801},
        {"text": TEXT, "live_price": 0},
        {"text": TEXT, "extra": 1},
        {},
    ):
        assert (await client.post(URL, json=body, headers=headers)).status_code == 422, body
    assert (await client.post(URL, json={"text": TEXT})).status_code == 401
