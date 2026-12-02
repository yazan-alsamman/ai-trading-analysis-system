"""POST /news/sentiment/classify: the backend side of the news-nlp classifier (docs/news-nlp.md).
news-nlp itself is mocked (its own tests: news-nlp/tests)."""

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.models.user import UserRole
from app.news import classifier
from tests.api_key_utils import create_key, xkey

URL = "/api/v1/news/sentiment/classify"


def fake_result(n: int) -> dict:
    row = {
        "label": "positive",
        "probabilities": {"negative": 0.05, "neutral": 0.1, "positive": 0.85},
        "score": 0.8,
    }
    return {"model": "finbert-gold-v1", "results": [row] * n, "elapsed_ms": 3.0}


@pytest.fixture
def nlp(monkeypatch: pytest.MonkeyPatch):
    """news-nlp switched on and answered by a mock; returns the requests it received."""
    settings = get_settings()
    monkeypatch.setattr(
        classifier,
        "get_settings",
        lambda: settings.model_copy(update={"news_nlp_enabled": True}),
    )
    seen: list[dict] = []

    def respond(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content)
        seen.append(body)
        assert request.url.path == "/classify"
        return httpx.Response(200, json=fake_result(len(body["texts"])))

    monkeypatch.setattr(classifier, "transport", httpx.MockTransport(respond))
    return seen


async def test_classify_one_headline(client: AsyncClient, trader_headers, nlp):
    r = await client.post(URL, json={"text": "Gold rises as dollar slips"}, headers=trader_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["model"] == "finbert-gold-v1"
    assert body["results"][0] == {
        "text": "Gold rises as dollar slips",
        "label": "positive",
        "probabilities": {"negative": 0.05, "neutral": 0.1, "positive": 0.85},
        "score": 0.8,
    }
    assert "overconfident" in body["note"]
    assert nlp == [{"texts": ["Gold rises as dollar slips"]}]


async def test_classify_batch_and_api_key(client: AsyncClient, make_user, login, nlp):
    await make_user("analyst@example.com", role=UserRole.analyst)
    token = (await login("analyst@example.com"))["access_token"]
    key = await create_key(client, {"Authorization": f"Bearer {token}"}, scopes=("news:read",))
    r = await client.post(URL, json={"texts": ["a", "b", "c"]}, headers=xkey(key["key"]))
    assert r.status_code == 200, r.text
    assert [x["text"] for x in r.json()["results"]] == ["a", "b", "c"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"text": "a", "texts": ["b"]},
        {"text": ""},
        {"text": "   "},
        {"texts": []},
        {"texts": ["x"] * 33},
        {"text": "x" * 1001},
        {"text": "a", "extra": 1},
    ],
)
async def test_rejects_bad_input(client: AsyncClient, trader_headers, nlp, payload):
    r = await client.post(URL, json=payload, headers=trader_headers)
    assert r.status_code == 422
    assert nlp == []


async def test_needs_login(client: AsyncClient, nlp):
    assert (await client.post(URL, json={"text": "gold"})).status_code == 401


async def test_off_by_default_503(client: AsyncClient, trader_headers):
    r = await client.post(URL, json={"text": "gold"}, headers=trader_headers)
    assert r.status_code == 503
    assert "NEWS_NLP_ENABLED" in r.json()["detail"]


@pytest.mark.parametrize("status", [503, 500])
async def test_news_nlp_errors_become_503(
    client: AsyncClient, trader_headers, nlp, monkeypatch, status
):
    monkeypatch.setattr(
        classifier,
        "transport",
        httpx.MockTransport(lambda request: httpx.Response(status, json={"detail": "x"})),
    )
    r = await client.post(URL, json={"text": "gold"}, headers=trader_headers)
    assert r.status_code == 503


async def test_news_nlp_unreachable_503(client: AsyncClient, trader_headers, nlp, monkeypatch):
    def fail(request):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(classifier, "transport", httpx.MockTransport(fail))
    r = await client.post(URL, json={"text": "gold"}, headers=trader_headers)
    assert r.status_code == 503
    assert "unreachable" in r.json()["detail"]
