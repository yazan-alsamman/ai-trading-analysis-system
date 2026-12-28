"""Trader report evaluation (POST /api/v1/me/trader/evaluate, docs/ai-contract.md section 15),
through the real app and its middleware stack, against the fake ai-service in-process
(tools/fake_ai_service, the engine's gzip answer) behind a transport that records every call and
can inject timeouts and connection errors.

No database and no Redis: the user is served by a fake session, Redis by an object that records
any use, and conftest's Redis fixtures are replaced in this module."""

import asyncio
import gzip
import importlib.util
import json
import logging
import tempfile
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import starlette.datastructures
import starlette.formparsers
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.ai.client import TRADER_PATH, AIServiceClient
from app.api.deps import get_current_user, resolve_credentials
from app.api.openapi import build
from app.api.v1 import trader
from app.core.config import get_settings
from app.core.redis import set_redis
from app.core.security import create_access_token
from app.db.session import get_session
from app.main import app
from app.models.api_key import ApiKey
from app.models.user import User, UserRole
from app.services import api_key_service
from tests.utils import bearer

URL = "/api/v1/me/trader/evaluate"
ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "fake_ai_service", ROOT / "tools" / "fake_ai_service" / "fake_ai_service.py"
)
fake = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fake)
REPORT = (ROOT / "docs/api/ai-service-examples/trader/evaluate-response.json").read_bytes()
NARRATIVE = json.loads(REPORT)["narrative"]["text"]
SECRET = b"SECRET-TRADER-ROW-7f3a9c"  # stands for the trader's own data in the upload
BOUNDARY = "trader-test-boundary"
CONTENT_TYPE = f"multipart/form-data; boundary={BOUNDARY}"


def multipart(data: bytes, filename: str = "ReportHistory.html") -> bytes:
    head = (
        f"--{BOUNDARY}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        "Content-Type: text/html\r\n\r\n"
    ).encode()
    return head + data + f"\r\n--{BOUNDARY}--\r\n".encode()


def report_html(size: int = 2_000) -> bytes:
    row = b"<tr><td>" + SECRET + b"</td></tr>"
    return b"<html><table>" + row * (size // len(row) + 1) + b"</table></html>"


# --- no database, no Redis ------------------------------------------------------------------


class RecordingRedis:
    """Any use is recorded and fails. Only the middleware's 5xx error counter may touch it
    (``ops.count_error``: a per-minute counter, never report data, failures ignored)."""

    def __init__(self) -> None:
        self.used: list[str] = []

    def __getattr__(self, name: str) -> Any:
        self.used.append(name)
        raise ConnectionError("no Redis in these tests")


@pytest.fixture
def redis_client() -> Iterator[RecordingRedis]:
    """Replaces conftest's autouse fixture of the same name (a real Redis client)."""
    redis = RecordingRedis()
    set_redis(redis)  # type: ignore[arg-type]
    yield redis
    assert set(redis.used) <= {"pipeline"}, redis.used
    set_redis(None)


@pytest.fixture
def _clean_notification_keys() -> None:
    """Replaces conftest's autouse fixture (it scans Redis)."""


class FakeSession:
    """Only what authentication needs: the user by id. Any query fails the test."""

    def __init__(self, users: dict[uuid.UUID, User]) -> None:
        self.users = users

    async def get(self, model: type, key: uuid.UUID) -> User | None:
        assert model is User
        return self.users.get(key)

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"database used: session.{name}")


# --- the engine -----------------------------------------------------------------------------


class Engine(httpx.AsyncBaseTransport):
    """The fake ai-service behind a transport: every call is recorded, ``faults`` are consumed
    one per call first."""

    def __init__(self) -> None:
        self.calls: list[tuple[httpx.URL, httpx.Headers, bytes]] = []
        self.faults: list[Any] = []
        self.entered = asyncio.Event()
        self.release = asyncio.Event()
        self.asgi = httpx.ASGITransport(app=fake.app)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        self.calls.append((request.url, request.headers, body))
        fault = self.faults.pop(0) if self.faults else None
        if fault == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if fault == "connect":
            raise httpx.ConnectError("connection refused", request=request)
        if fault == "read_error":
            raise httpx.ReadError("connection reset", request=request)
        if fault == "slow":
            await asyncio.sleep(5)
        if fault == "boom":
            raise RuntimeError(f"unexpected, quoting {SECRET.decode()} and {NARRATIVE}")
        if fault == "block":
            self.entered.set()
            await self.release.wait()
        if isinstance(fault, int):
            return httpx.Response(fault, text="engine detail that must not leak")
        return await self.asgi.handle_async_request(request)


@pytest.fixture
def engine() -> Engine:
    fake.STATE.reset()
    return Engine()


@pytest.fixture
def user() -> User:
    return User(
        id=uuid.uuid4(),
        email="trader@example.com",
        hashed_password="not-used",
        role=UserRole.trader,
        is_active=True,
    )


@pytest.fixture
def auth(user: User) -> dict[str, str]:
    return bearer(create_access_token(user))


@pytest.fixture
async def api(engine: Engine, user: User) -> AsyncIterator[AsyncClient]:
    async def session() -> AsyncIterator[FakeSession]:
        yield FakeSession({user.id: user})

    async def ai() -> AsyncIterator[AIServiceClient]:
        async with AIServiceClient(transport=engine) as client:
            yield client

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[trader.get_ai_client] = ai
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def post(api: AsyncClient, headers: dict, data: bytes | None = None, **kw) -> httpx.Response:
    body = multipart(report_html() if data is None else data)
    return await api.post(
        kw.pop("url", URL), content=body, headers={"Content-Type": CONTENT_TYPE, **headers}, **kw
    )


def error(res: httpx.Response) -> tuple[int, str]:
    detail = res.json()["detail"]
    assert set(detail) == {"code", "message"}, detail
    return res.status_code, detail["code"]


# --- 200: forwarded and passed through unchanged --------------------------------------------


async def test_report_is_forwarded_and_the_gzip_answer_passed_through(
    api: AsyncClient, auth, engine: Engine
) -> None:
    upload = multipart(report_html())
    async with api.stream(
        "POST", URL, content=upload, headers={"Content-Type": CONTENT_TYPE, **auth}
    ) as res:
        raw = b"".join([chunk async for chunk in res.aiter_raw()])  # not decoded
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/json"
    assert res.headers["content-encoding"] == "gzip"
    assert res.headers["cache-control"] == "no-store"
    assert raw == gzip.compress(REPORT, mtime=0)  # the engine's bytes, byte for byte
    assert json.loads(gzip.decompress(raw)) == json.loads(REPORT)
    assert int(res.headers["content-length"]) == len(raw)
    [(url, headers, body)] = engine.calls
    assert url.path == TRADER_PATH and body == upload  # the multipart body unchanged
    assert headers["content-type"] == CONTENT_TYPE
    assert headers["x-request-id"] == res.headers["x-request-id"]
    assert dict(url.params) == {"lang": "ar", "narrative": "auto"}


async def test_client_query_parameters_are_not_forwarded(
    api: AsyncClient, auth, engine: Engine
) -> None:
    res = await post(api, auth, url=f"{URL}?lang=en&narrative=template&debug=1")
    assert res.status_code == 200
    [(url, _, _)] = engine.calls
    assert dict(url.params) == {"lang": "ar", "narrative": "auto"}


async def test_the_decoded_answer_is_the_report(api: AsyncClient, auth) -> None:
    res = await post(api, auth)  # httpx decodes gzip, as a client does
    assert res.status_code == 200 and res.json() == json.loads(REPORT)


# --- auth -----------------------------------------------------------------------------------


async def test_login_required(api: AsyncClient, engine: Engine) -> None:
    res = await post(api, {})
    assert res.status_code == 401 and not engine.calls


async def test_api_keys_refused(
    api: AsyncClient, engine: Engine, user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def authenticate(session, redis, key):
        return user, ApiKey(id=uuid.uuid4(), user_id=user.id, scopes=["market:read"])

    monkeypatch.setattr(api_key_service, "authenticate", authenticate)
    res = await post(api, {"X-API-Key": "tk_test_key"})
    assert res.status_code == 403 and not engine.calls
    assert res.json()["detail"] == "API keys cannot be used for this endpoint"


@pytest.mark.parametrize("role", list(UserRole))
async def test_every_role_may_use_it(api: AsyncClient, user: User, role: UserRole) -> None:
    user.role = role
    res = await post(api, bearer(create_access_token(user)))
    assert res.status_code == 200


# --- request checks -------------------------------------------------------------------------


async def test_switched_off(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "trader_evaluate_enabled", False)
    res = await post(api, auth)
    assert error(res) == (503, "not_configured") and not engine.calls


@pytest.mark.parametrize(
    "content_type", ["application/json", "text/html", "application/x-www-form-urlencoded", None]
)
async def test_not_multipart(api: AsyncClient, auth, engine: Engine, content_type) -> None:
    headers = {**auth, **({"Content-Type": content_type} if content_type else {})}
    res = await api.post(URL, content=b'{"file": "x"}', headers=headers)
    assert error(res) == (400, "invalid_request") and not engine.calls


async def test_too_large_by_content_length(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "trader_report_max_bytes", 1_000)
    data = b"x" * (1_000 + trader.MULTIPART_OVERHEAD_BYTES)  # plus the multipart framing
    res = await post(api, auth, data)
    assert error(res) == (413, "file_too_large") and not engine.calls


async def test_too_large_while_streaming(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No Content-Length (chunked): the body is cut off at the cap, before any call."""
    monkeypatch.setattr(get_settings(), "trader_report_max_bytes", 1_000)

    async def chunks() -> AsyncIterator[bytes]:
        for _ in range(200):
            yield b"y" * 4_096

    res = await api.post(URL, content=chunks(), headers={"Content-Type": CONTENT_TYPE, **auth})
    assert error(res) == (413, "file_too_large") and not engine.calls


async def test_at_the_cap_is_accepted(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "trader_report_max_bytes", 1_000)
    framing = len(multipart(b""))
    data = b"z" * (1_000 + trader.MULTIPART_OVERHEAD_BYTES - framing)
    res = await post(api, auth, data)
    assert res.status_code == 200 and len(engine.calls) == 1


# --- engine answers and failures ------------------------------------------------------------


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("400", (400, "invalid_request")),
        ("413", (413, "file_too_large")),
        ("422", (422, "unsupported_file")),
        ("503", (503, "analysis_timeout")),
        ("500", (502, "analysis_failed")),
    ],
)
async def test_engine_refusals_are_mapped(
    api: AsyncClient, auth, engine: Engine, mode: str, expected
) -> None:
    fake.STATE.modes["trader"] = mode
    res = await post(api, auth)
    assert error(res) == expected
    assert "fake refusal" not in res.text and "reason" not in res.text  # no engine detail
    assert len(engine.calls) == 1  # never retried


@pytest.mark.parametrize("status", [404, 405, 502, 504])
async def test_other_engine_statuses_are_analysis_failed(
    api: AsyncClient, auth, engine: Engine, status: int
) -> None:
    engine.faults = [status]
    res = await post(api, auth)
    assert error(res) == (502, "analysis_failed") and len(engine.calls) == 1
    assert "must not leak" not in res.text


async def test_timeout_is_not_retried(api: AsyncClient, auth, engine: Engine) -> None:
    engine.faults = ["timeout", "timeout"]
    res = await post(api, auth)
    assert error(res) == (503, "trader_unavailable") and len(engine.calls) == 1


async def test_the_whole_exchange_has_a_deadline(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "ai_trader_timeout_seconds", 0.05)
    engine.faults = ["slow"]
    res = await post(api, auth)
    assert error(res) == (503, "trader_unavailable") and len(engine.calls) == 1


async def test_a_dropped_connection_after_sending_is_not_retried(
    api: AsyncClient, auth, engine: Engine
) -> None:
    engine.faults = ["read_error", "read_error"]
    res = await post(api, auth)
    assert error(res) == (503, "trader_unavailable") and len(engine.calls) == 1


async def test_connect_error_is_retried_once(api: AsyncClient, auth, engine: Engine) -> None:
    engine.faults = ["connect"]
    res = await post(api, auth)
    assert res.status_code == 200 and len(engine.calls) == 2
    assert engine.calls[0][2] == engine.calls[1][2]  # the same body


async def test_connect_error_twice_is_unavailable(api: AsyncClient, auth, engine: Engine) -> None:
    engine.faults = ["connect", "connect", "connect"]
    res = await post(api, auth)
    assert error(res) == (503, "trader_unavailable") and len(engine.calls) == 2


async def test_unexpected_failure_logs_only_its_type(
    api: AsyncClient, auth, engine: Engine, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    engine.faults = ["boom"]
    res = await post(api, auth)
    assert error(res) == (502, "analysis_failed") and len(engine.calls) == 1
    assert "RuntimeError" in caplog.text
    assert SECRET.decode() not in caplog.text and NARRATIVE not in caplog.text
    assert SECRET.decode() not in res.text


# --- concurrency ----------------------------------------------------------------------------


async def test_busy_when_every_slot_is_taken(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "trader_max_concurrent", 1)
    engine.faults = ["block"]
    first = asyncio.create_task(post(api, auth))
    await asyncio.wait_for(engine.entered.wait(), 5)
    res = await post(api, auth)
    assert error(res) == (429, "busy") and res.headers["retry-after"] == "10"
    assert len(engine.calls) == 1  # the second never reached ai-service
    engine.release.set()
    assert (await first).status_code == 200
    assert (await post(api, auth)).status_code == 200  # the slot is free again


async def test_the_slot_is_released_after_errors(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "trader_max_concurrent", 1)
    engine.faults = ["timeout", "boom", 500, "connect", "connect"]
    for expected in (503, 502, 502, 503):
        assert (await post(api, auth)).status_code == expected
    fake.STATE.modes["trader"] = "422"
    assert (await post(api, auth)).status_code == 422
    fake.STATE.modes["trader"] = "ok"

    async def chunks() -> AsyncIterator[bytes]:  # 413 while reading, inside the slot
        for _ in range(40):
            yield b"y" * 4_096

    monkeypatch.setattr(settings, "trader_report_max_bytes", 1_000)
    res = await api.post(URL, content=chunks(), headers={"Content-Type": CONTENT_TYPE, **auth})
    assert res.status_code == 413
    monkeypatch.setattr(settings, "trader_report_max_bytes", 20_000_000)
    assert (await post(api, auth)).status_code == 200


# --- privacy --------------------------------------------------------------------------------


async def test_logs_hold_no_report_content(
    api: AsyncClient, auth, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    res = await post(api, auth)
    assert res.status_code == 200
    assert "sent_bytes=" in caplog.text and "received_bytes=" in caplog.text
    assert SECRET.decode() not in caplog.text
    assert NARRATIVE not in caplog.text and "ReportHistory" not in caplog.text
    fake.STATE.modes["trader"] = "422"
    await post(api, auth)
    assert SECRET.decode() not in caplog.text and "fake refusal" not in caplog.text


def _no_disk(*_args: Any, **_kwargs: Any) -> Any:
    raise AssertionError("a temporary file was created")


async def test_nothing_touches_disk(
    api: AsyncClient, auth, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 3 MB upload (Starlette's form parser would spool anything over 1 MB to disk): no
    temporary file, no UploadFile, no form parsing anywhere on the way."""
    for name in ("SpooledTemporaryFile", "NamedTemporaryFile", "TemporaryFile", "mkstemp"):
        monkeypatch.setattr(tempfile, name, _no_disk)
    monkeypatch.setattr(starlette.formparsers, "SpooledTemporaryFile", _no_disk)
    # Starlette 1.x's datastructures module has no SpooledTemporaryFile of its own; its
    # UploadFile (what an upload parameter or request.form() makes) is refused instead
    monkeypatch.setattr(starlette.datastructures, "SpooledTemporaryFile", _no_disk, raising=False)
    monkeypatch.setattr(starlette.datastructures.UploadFile, "__init__", _no_disk)
    monkeypatch.setattr(Request, "form", _no_disk)
    data = report_html(3_000_000)
    res = await post(api, auth, data)
    assert res.status_code == 200
    assert engine.calls[0][2] == multipart(data)


def _calls(dependant, skip: object) -> list:
    out = []
    for dep in dependant.dependencies:
        if dep.call is skip:
            continue
        out.append(dep.call)
        out += _calls(dep, skip)
    return out


def test_the_route_has_no_database_dependency() -> None:
    """Only authentication reads the database (the user row, as on every logged-in route)."""
    from fastapi import routing  # noqa: PLC0415

    [route] = [
        r for r in routing.iter_route_contexts(app.routes) if getattr(r, "path_format", None) == URL
    ]
    route = getattr(route, "route", route)
    params = route.dependant.path_params + route.dependant.query_params
    assert not params and not route.dependant.body_params  # no form or file parameter
    calls = _calls(route.dependant, skip=resolve_credentials)
    assert get_current_user in calls and get_session not in calls
    annotations = trader.evaluate_trader_report.__annotations__.values()
    assert not any("AsyncSession" in str(a) or a is AsyncSession for a in annotations)


def test_openapi_document() -> None:
    op = build(app)["paths"][URL]["post"]
    assert op["operationId"] == "trader_evaluate_trader_report"
    assert op["security"] == [{"BearerJWT": []}]
    assert op["x-rate-limit-cost"] == get_settings().rate_limit_expensive_cost
    schema = op["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert schema["required"] == ["file"] and list(schema["properties"]) == ["file"]
    assert schema["properties"]["file"]["format"] == "binary"
    ok = op["responses"]["200"]
    assert ok["headers"]["Content-Encoding"]["schema"]["enum"] == ["gzip"]
    assert "application/json" in ok["content"]
    assert {"400", "401", "403", "413", "422", "429", "502", "503"} <= set(op["responses"])
