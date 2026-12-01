"""docs/ai-providers.md: AI_LLM_PROVIDER=qwen. The assistant chat and the chart analysis ask a
self-hosted Qwen through Ollama first (mocked HTTP here, never a real model), fall back to
Gemini (a fake client) when Qwen fails and a key is set, and map Qwen's errors to the same
codes when it answers alone. gemini (the default) never calls Ollama."""

import json

import httpx
import pytest
from httpx import AsyncClient

from app.assistant import chat
from app.core.config import get_settings
from app.llm import ollama
from app.vision import gemini, qwen
from tests.test_ai_chat import alice, fake  # noqa: F401 - fixtures
from tests.test_ai_chat import answer as chat_answer
from tests.test_chart_vision import FAKE_KEY, FakeClient, answer, image, response

CHAT_URL = "/api/v1/ai/chat"
OLLAMA = "http://ollama:11434"


class Ollama:
    """A mocked ``/api/chat``: answers from a list (a callable raises or builds a response)."""

    def __init__(self, *answers) -> None:
        self.answers, self.requests = list(answers), []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        item = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if callable(item):
            return item(request)
        return httpx.Response(200, json=item)


def reply(content: str, done_reason: str = "stop") -> dict:
    return {
        "model": "qwen3.5:4b-q4_K_M",
        "message": {"role": "assistant", "content": content},
        "done_reason": done_reason,
        "prompt_eval_count": 700,
        "eval_count": 90,
    }


def timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


@pytest.fixture
def qwen_on(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "ai_llm_provider", "qwen")
    monkeypatch.setattr(settings, "ollama_url", OLLAMA)
    monkeypatch.setattr(settings, "chart_analysis_enabled", True)
    monkeypatch.setattr(settings, "ai_chat_enabled", True)
    monkeypatch.setattr(gemini, "BACKOFF_SECONDS", (0.0, 0.0))

    def mock(*answers) -> Ollama:
        server = Ollama(*answers)
        monkeypatch.setattr(ollama, "TRANSPORT", httpx.MockTransport(server))
        return server

    return mock


# --- configuration -------------------------------------------------------------------------------


def test_default_is_gemini_and_ollama_is_never_used(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    assert settings.ai_llm_provider == "gemini"
    monkeypatch.setattr(settings, "ollama_url", OLLAMA)  # a URL alone does not turn it on
    assert ollama.configured() == (False, "AI_LLM_PROVIDER is not qwen")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert gemini.configured() == (False, "GEMINI_API_KEY is not set")
    assert chat.configured() == (False, "GEMINI_API_KEY is not set")


def test_qwen_without_a_gemini_key_is_enabled(qwen_on, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert gemini.configured() == (True, None) and chat.configured() == (True, None)
    assert gemini.model_name() == "qwen3.5:4b-q4_K_M"
    monkeypatch.setattr(settings, "ollama_url", "")
    assert gemini.configured() == (False, "OLLAMA_URL and GEMINI_API_KEY are not set")


# --- chart analysis ------------------------------------------------------------------------------


async def test_chart_with_qwen(qwen_on, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    server = qwen_on(reply(answer().model_dump_json()))
    result = await gemini.analyse(image(), "ar", "XAUUSD", "15m")
    assert result.model == "qwen3.5:4b-q4_K_M" and result.analysis.trend == "up"
    assert (result.input_tokens, result.output_tokens, result.total_tokens) == (700, 90, 790)
    sent = server.requests[0]
    assert sent["format"] == qwen.schema() and set(sent["format"]["required"]) >= {"is_chart"}
    assert sent["think"] is False and sent["options"]["temperature"] == 0
    assert sent["messages"][0]["content"] == gemini.prompt()
    assert "Arabic" in sent["messages"][1]["content"] and sent["messages"][1]["images"]


async def test_chart_falls_back_to_gemini(qwen_on, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", FAKE_KEY)
    for failure in (timeout, reply("not json"), reply('{"is_chart": tru', "length")):
        qwen_on(failure)
        client = FakeClient(response(answer()))
        result = await gemini.analyse(image(), "en", client=client)
        assert result.model == get_settings().chart_vision_model and len(client.calls) == 1


@pytest.mark.parametrize(
    ("failure", "status", "code"),
    [
        (timeout, 503, "timeout"),
        (lambda r: httpx.Response(500), 503, "model_unavailable"),
        (reply("not json"), 422, "invalid_answer"),
        (reply('{"is_chart": "maybe"}'), 422, "invalid_answer"),
        (reply("", "stop"), 422, "empty_answer"),
    ],
)
async def test_chart_qwen_alone_errors(qwen_on, monkeypatch, failure, status, code) -> None:
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    qwen_on(failure)
    with pytest.raises(gemini.VisionError) as err:
        await gemini.analyse(image(), "en")
    assert (err.value.status, err.value.code) == (status, code)


# --- assistant chat ------------------------------------------------------------------------------


async def test_chat_with_qwen(client: AsyncClient, alice, fake, qwen_on) -> None:  # noqa: F811
    _, headers = alice
    server = qwen_on(reply("الذهب مدعوم بضعف الدولار."))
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
    assert data["reply"] == "الذهب مدعوم بضعف الدولار." and data["model"] == "qwen3.5:4b-q4_K_M"
    assert data["usage"]["input_tokens"] == 700 and data["quota"]["used"] == 1
    assert fake.calls == []  # Gemini was not called
    roles = [m["role"] for m in server.requests[0]["messages"]]
    assert roles == ["system", "user", "assistant", "user", "assistant", "user"]
    assert "Answer language: Arabic" in server.requests[0]["messages"][1]["content"]


async def test_chat_falls_back_to_gemini(client: AsyncClient, alice, fake, qwen_on) -> None:  # noqa: F811
    _, headers = alice
    qwen_on(lambda r: httpx.Response(503))
    fake.answers[:] = [chat_answer()]
    body = {"messages": [{"role": "user", "content": "hi"}], "language": "en"}
    res = await client.post(CHAT_URL, json=body, headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["model"] == chat.model_name() and len(fake.calls) == 1


async def test_chat_qwen_alone_timeout_gives_the_unit_back(
    client: AsyncClient,
    alice,  # noqa: F811
    fake,  # noqa: F811
    qwen_on,
    monkeypatch,
) -> None:
    _, headers = alice
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    qwen_on(timeout)
    body = {"messages": [{"role": "user", "content": "hi"}], "language": "en"}
    res = await client.post(CHAT_URL, json=body, headers=headers)
    assert res.status_code == 503 and res.json()["detail"]["code"] == "timeout"
    assert res.headers["Retry-After"]
    assert (await client.get(f"{CHAT_URL}/quota", headers=headers)).json()["used"] == 0
