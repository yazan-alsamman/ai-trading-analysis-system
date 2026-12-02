"""docs/ai-providers.md: AI_LLM_PROVIDER=hosted. The assistant chat and the chart analysis ask
an open-weight model behind an OpenAI-compatible API first (mocked HTTP here, never a real
provider or key), fall back to Gemini when it fails (a 429 from a used-up free quota included)
and a key is set, and map its errors to the same codes when it answers alone."""

import json

import httpx
import pytest
from httpx import AsyncClient

from app.assistant import chat
from app.core.config import get_settings
from app.llm import hosted
from app.vision import gemini, open_model
from tests.test_ai_chat import alice, fake  # noqa: F401 - fixtures
from tests.test_ai_chat import answer as chat_answer
from tests.test_chart_vision import FAKE_KEY, FakeClient, answer, image, response

CHAT_URL = "/api/v1/ai/chat"
BASE = "https://llm.example/api/v1"
MODEL = "vendor/open-vl:free"
KEY = "test-key-not-real"
HI = [{"role": "user", "content": "hi"}]


class Hosted:
    """A mocked ``/chat/completions``: answers from a list (a callable raises or builds one)."""

    def __init__(self, *answers) -> None:
        self.answers, self.requests, self.headers = list(answers), [], []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert str(request.url) == f"{BASE}/chat/completions"
        self.requests.append(json.loads(request.content))
        self.headers.append(request.headers)
        item = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if callable(item):
            return item(request)
        return httpx.Response(200, json=item)


def completion(content: str, finish_reason: str = "stop") -> dict:
    return {
        "model": MODEL,
        "choices": [
            {"message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}
        ],
        "usage": {"prompt_tokens": 1200, "completion_tokens": 150},
    }


def timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


@pytest.fixture
def hosted_on(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_llm_provider", "hosted")
    monkeypatch.setattr(settings, "llm_base_url", BASE + "/")
    monkeypatch.setattr(settings, "llm_api_key", KEY)
    monkeypatch.setattr(settings, "llm_model", MODEL)
    monkeypatch.setattr(settings, "chart_analysis_enabled", True)
    monkeypatch.setattr(settings, "ai_chat_enabled", True)
    monkeypatch.setattr(gemini, "BACKOFF_SECONDS", (0.0, 0.0))
    monkeypatch.setattr(hosted, "_RESTING", {})

    def mock(*answers) -> Hosted:
        server = Hosted(*answers)
        monkeypatch.setattr(hosted, "TRANSPORT", httpx.MockTransport(server))
        return server

    return mock


# --- configuration -------------------------------------------------------------------------------


def test_default_is_gemini_and_the_hosted_model_is_never_used(monkeypatch) -> None:
    settings = get_settings()
    assert settings.ai_llm_provider == "gemini"
    monkeypatch.setattr(settings, "llm_base_url", BASE)  # settings alone do not turn it on
    monkeypatch.setattr(settings, "llm_api_key", KEY)
    monkeypatch.setattr(settings, "llm_model", MODEL)
    assert hosted.configured() == (False, "AI_LLM_PROVIDER is not hosted")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert gemini.configured() == (False, "GEMINI_API_KEY is not set")
    assert chat.configured() == (False, "GEMINI_API_KEY is not set")


def test_hosted_configuration(hosted_on, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert hosted.configured() == (True, None) and chat.configured() == (True, None)
    assert gemini.model_name() == MODEL
    monkeypatch.setattr(settings, "llm_api_key", "")
    assert hosted.configured() == (False, "LLM_API_KEY is not set")
    assert gemini.configured() == (
        False,
        "LLM_BASE_URL/LLM_API_KEY/LLM_MODEL and GEMINI_API_KEY are not set",
    )


# --- several keys -------------------------------------------------------------------------------


def key_quota(used_up: set[str]):
    """A response that answers 429 for the keys in ``used_up`` and a chat answer otherwise."""

    def respond(request: httpx.Request) -> httpx.Response:
        if request.headers["authorization"].removeprefix("Bearer ") in used_up:
            message = "Rate limit exceeded: free-models-per-day"
            return httpx.Response(429, json={"error": {"code": 429, "message": message}})
        return httpx.Response(200, json=completion("ok"))

    return respond


async def test_second_key_takes_over_when_the_first_is_used_up(hosted_on, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "llm_api_key", " key-one , key-two ")
    assert hosted.api_keys() == ["key-one", "key-two"]
    server = hosted_on(key_quota({"key-one"}))
    reply = await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    assert reply.content == "ok"
    assert [h["authorization"] for h in server.headers] == ["Bearer key-one", "Bearer key-two"]
    # the used-up key rests: the next call goes straight to the second key
    await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    assert server.headers[-1]["authorization"] == "Bearer key-two" and len(server.headers) == 3
    # after the rest, the first key is tried again
    monkeypatch.setattr(hosted, "_now", lambda: 10**9)
    await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    assert server.headers[-2]["authorization"] == "Bearer key-one"


async def test_an_upstream_rate_limit_does_not_rest_the_key(hosted_on, monkeypatch, caplog) -> None:
    monkeypatch.setattr(get_settings(), "llm_api_key", "key-one,key-two")
    upstream = {
        "error": {
            "code": 429,
            "message": "Provider returned error",
            "metadata": {"raw": "google/gemma:free is temporarily rate-limited upstream"},
        }
    }
    server = hosted_on(
        lambda r: httpx.Response(429, json=upstream), completion("ok"), completion("ok")
    )
    reply = await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    assert reply.content == "ok" and hosted._RESTING == {}
    assert "rate-limited upstream" in caplog.text and "key-one" not in caplog.text
    await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    assert server.headers[-1]["authorization"] == "Bearer key-one"


async def test_several_models_are_sent_as_a_fallback_list(hosted_on, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "llm_model", f"{MODEL}, other/vl:free")
    server = hosted_on(completion("ok"))
    assert hosted.model_name() == MODEL and hosted.configured() == (True, None)
    await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    sent = server.requests[0]
    assert sent["model"] == MODEL and sent["models"] == [MODEL, "other/vl:free"]
    monkeypatch.setattr(get_settings(), "llm_model", MODEL)
    await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    assert "models" not in server.requests[1]


async def test_gemini_answers_when_every_key_is_used_up(hosted_on, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_api_key", "key-one,key-two")
    monkeypatch.setattr(settings, "gemini_api_key", FAKE_KEY)
    server = hosted_on(key_quota({"key-one", "key-two"}))
    client = FakeClient(response(answer()))
    result = await gemini.analyse(image(), "en", client=client)
    assert result.model == settings.chart_vision_model and len(client.calls) == 1
    assert len(server.headers) == 2  # each key once, then Gemini


# --- chart analysis ------------------------------------------------------------------------------


async def test_chart_with_hosted_model(hosted_on, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    server = hosted_on(completion(answer().model_dump_json()))
    result = await gemini.analyse(image(), "ar", "XAUUSD", "15m")
    assert result.model == MODEL and result.analysis.trend == "up"
    assert (result.input_tokens, result.output_tokens, result.total_tokens) == (1200, 150, 1350)
    sent = server.requests[0]
    assert server.headers[0]["authorization"] == f"Bearer {KEY}"
    assert sent["model"] == MODEL and sent["temperature"] == 0 and sent["stream"] is False
    assert sent["seed"] == hosted.SEED and sent["reasoning"] == {"enabled": False}
    assert sent["max_tokens"] == get_settings().llm_min_output_tokens  # 1536 asked, raised
    assert sent["response_format"]["type"] == "json_schema"
    assert sent["response_format"]["json_schema"]["schema"] == open_model.schema()
    assert sent["messages"][0] == {"role": "system", "content": gemini.prompt()}
    parts = sent["messages"][1]["content"]
    assert parts[0]["type"] == "text" and "Arabic" in parts[0]["text"]
    assert parts[1]["image_url"]["url"].startswith("data:image/")


@pytest.mark.parametrize("mode", ["json_object", "none"])
async def test_chart_without_structured_outputs(hosted_on, monkeypatch, mode) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "llm_response_format", mode)
    fenced = f"```json\n{answer().model_dump_json()}\n```"
    server = hosted_on(completion(fenced))
    result = await gemini.analyse(image(), "en")
    assert result.analysis.trend == "up"
    sent = server.requests[0]
    assert ("response_format" in sent) == (mode == "json_object")
    assert "matching this JSON schema" in sent["messages"][1]["content"][0]["text"]


async def test_chart_falls_back_to_gemini(hosted_on, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", FAKE_KEY)
    quota = lambda r: httpx.Response(429, json={"error": {"message": "rate limited"}})  # noqa: E731
    cut = completion('{"is_chart": tru', "length")
    for failure in (timeout, quota, completion("not json"), cut):
        hosted_on(failure)
        client = FakeClient(response(answer()))
        result = await gemini.analyse(image(), "en", client=client)
        assert result.model == get_settings().chart_vision_model and len(client.calls) == 1


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (timeout, 503, "timeout"),
        (lambda r: httpx.Response(429), 503, "model_unavailable"),
        (lambda r: httpx.Response(200, json={"error": {"code": 502}}), 503, "model_unavailable"),
        (lambda r: httpx.Response(400), 422, "could_not_analyse"),
        (completion("not json"), 422, "invalid_answer"),
        (completion(""), 422, "empty_answer"),
    ],
)
async def test_chart_hosted_alone_errors(hosted_on, monkeypatch, failure, status, code) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    hosted_on(failure)
    with pytest.raises(gemini.VisionError) as err:
        await gemini.analyse(image(), "en")
    assert (err.value.status, err.value.code) == (status, code)


# --- assistant chat ------------------------------------------------------------------------------


async def test_chat_with_hosted_model(
    client: AsyncClient,
    alice,  # noqa: F811
    fake,  # noqa: F811
    hosted_on,
) -> None:
    _, headers = alice
    server = hosted_on(completion("الذهب مدعوم بضعف الدولار."))
    body = {
        "messages": [
            {"role": "user", "content": "مرحبا"},
            {"role": "assistant", "content": "أهلاً"},
            {"role": "user", "content": "ليش الذهب طالع؟"},
        ],
        "language": "ar",
    }
    res = await client.post(CHAT_URL, json=body, headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["reply"] == "الذهب مدعوم بضعف الدولار." and data["model"] == MODEL
    assert data["usage"]["input_tokens"] == 1200 and data["quota"]["used"] == 1
    assert fake.calls == []  # Gemini was not called
    sent = server.requests[0]
    assert "response_format" not in sent and isinstance(sent["messages"][-1]["content"], str)
    assert [m["role"] for m in sent["messages"]] == [
        "system", "user", "assistant", "user", "assistant", "user",
    ]  # fmt: skip


async def test_chat_falls_back_to_gemini_on_used_up_quota(
    client: AsyncClient,
    alice,  # noqa: F811
    fake,  # noqa: F811
    hosted_on,
) -> None:
    _, headers = alice
    hosted_on(lambda r: httpx.Response(429))
    fake.answers[:] = [chat_answer()]
    body = {"messages": [{"role": "user", "content": "hi"}], "language": "en"}
    res = await client.post(CHAT_URL, json=body, headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["model"] == chat.model_name() and len(fake.calls) == 1


async def test_chat_hosted_alone_timeout_gives_the_unit_back(
    client: AsyncClient,
    alice,  # noqa: F811
    fake,  # noqa: F811
    hosted_on,
    monkeypatch,
) -> None:
    _, headers = alice
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    hosted_on(timeout)
    body = {"messages": [{"role": "user", "content": "hi"}], "language": "en"}
    res = await client.post(CHAT_URL, json=body, headers=headers)
    assert res.status_code == 503 and res.json()["detail"]["code"] == "timeout"
    assert res.headers["Retry-After"]
    assert (await client.get(f"{CHAT_URL}/quota", headers=headers)).json()["used"] == 0


@pytest.mark.parametrize(
    ("setting", "sent"),
    [
        ("off", {"enabled": False}),
        ("low", {"effort": "low", "exclude": True}),
        ("default", None),
    ],
)
async def test_reasoning_setting(hosted_on, monkeypatch, setting, sent) -> None:
    monkeypatch.setattr(get_settings(), "llm_reasoning", setting)
    server = hosted_on(completion("ok"))
    await hosted.chat(HI, timeout=5, max_tokens=10, temperature=0)
    assert server.requests[0].get("reasoning") == sent
