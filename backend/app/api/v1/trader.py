"""Trader report evaluation (docs/ai-contract.md, section 15): a logged-in user uploads an MT5
History Report and gets the Trader Scoring Engine's report back. The backend only forwards it:
the multipart body goes unchanged to ai-service's ``/v1/trader/evaluate`` (always
``lang=ar&narrative=auto``) and the engine's gzip JSON comes back byte for byte.

Stateless: no database, no Redis key, no file. The body is streamed into memory with a cap (no
``UploadFile`` and no ``request.form()``: Starlette spools a file over 1 MB to disk), and only
sizes, statuses and the request id are logged. Not financial advice (the report says so).
"""

import asyncio
import weakref
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response

from app.ai.client import AIServiceClient, AIServiceError, AIUnavailableError
from app.api.deps import CurrentUser
from app.api.limits import EXPENSIVE
from app.core.config import get_settings
from app.core.logging import request_id_var
from app.vision.service import _error

router = APIRouter(prefix="/me/trader", tags=["trader"])

MULTIPART_OVERHEAD_BYTES = 65_536  # boundaries and part headers around the file
BUSY_RETRY_AFTER = 10
# the engine's status -> (our status, code, message); anything else: 502 analysis_failed
ENGINE_ERRORS = {
    400: (status.HTTP_400_BAD_REQUEST, "invalid_request", "the upload is not a valid request"),
    413: (status.HTTP_413_CONTENT_TOO_LARGE, "file_too_large", "the report is too large"),
    422: (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "unsupported_file",
        "not a readable MT5 History Report (.html, .htm or .xlsx)",
    ),
    503: (
        status.HTTP_503_SERVICE_UNAVAILABLE,
        "analysis_timeout",
        "the analysis took too long, try again later",
    ),
}
ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"description": "invalid_request (not multipart/form-data, or no single `file` field)"},
    413: {"description": "file_too_large (over 20 MB, or an upload-safety limit of the engine)"},
    422: {"description": "unsupported_file (not a readable MT5 History Report)"},
    429: {"description": "busy: every analysis slot of this server is taken (Retry-After)"},
    502: {"description": "analysis_failed (the engine failed on this report)"},
    503: {
        "description": "not_configured (switched off), analysis_timeout (the engine's time "
        "budget), trader_unavailable (ai-service unreachable or too slow)"
    },
}
OPENAPI = {
    **EXPENSIVE,
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {
                        "file": {
                            "type": "string",
                            "format": "binary",
                            "description": "MT5 History Report: .html, .htm or .xlsx, at most "
                            "20 MB",
                        }
                    },
                }
            }
        },
    },
    "responses": {
        "200": {
            "description": "The report JSON (schema v3), always gzip-compressed: "
            "`Content-Encoding: gzip`, `Cache-Control: no-store`",
            "headers": {
                "Content-Encoding": {"schema": {"type": "string", "enum": ["gzip"]}},
                "Cache-Control": {"schema": {"type": "string", "enum": ["no-store"]}},
            },
            "content": {"application/json": {"schema": {"type": "object"}}},
        }
    },
}


class _slot:
    """At most ``TRADER_MAX_CONCURRENT`` reports in flight per API worker (each holds up to
    20 MB in memory). No free slot at once: 429 ``busy`` + Retry-After; no queue."""

    _by_loop: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()  # one per event loop

    def __init__(self) -> None:
        loop = asyncio.get_running_loop()
        if loop not in self._by_loop:
            self._by_loop[loop] = asyncio.Semaphore(max(1, get_settings().trader_max_concurrent))
        self.sem: asyncio.Semaphore = self._by_loop[loop]

    async def __aenter__(self) -> None:
        if self.sem.locked():
            raise _error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "busy",
                "trader evaluation is busy, try again shortly",
                retry_after=BUSY_RETRY_AFTER,
            )
        await self.sem.acquire()  # free: returns without waiting

    async def __aexit__(self, *_exc: object) -> None:
        self.sem.release()


async def get_ai_client() -> AsyncIterator[AIServiceClient]:
    """The ai-service client (tests replace it with one on a mock transport)."""
    async with AIServiceClient() as client:
        yield client


def _too_large() -> HTTPException:
    return _error(status.HTTP_413_CONTENT_TOO_LARGE, "file_too_large", "the report is too large")


async def _read_body(request: Request, limit: int) -> bytes:
    """The request body in memory only, refused as soon as it passes ``limit`` (a body without
    a ``Content-Length``, or one longer than it said, is cut off here too)."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise _too_large()
        chunks.append(chunk)
    return b"".join(chunks)


@router.post(
    "/evaluate",
    response_class=Response,
    openapi_extra=OPENAPI,
    responses=ERRORS,
)
async def evaluate_trader_report(
    request: Request,
    user: CurrentUser,
    ai: Annotated[AIServiceClient, Depends(get_ai_client)],
) -> Response:
    """Evaluate one MT5 History Report (multipart field ``file``: .html, .htm or .xlsx, at most
    20 MB) and return the Trader Scoring Engine's report, synchronously (up to about 90 s).
    The answer is the engine's JSON exactly as it sent it, gzip-compressed
    (``Content-Encoding: gzip``; HTTP clients decompress it), with the narrative in Arabic.
    **Nothing is stored**: not the file, not the report. Query parameters are ignored."""
    settings = get_settings()
    if not settings.trader_evaluate_enabled:
        raise _error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "not_configured",
            "trader report evaluation is switched off",
        )
    content_type = request.headers.get("content-type", "")
    if content_type.split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise _error(
            status.HTTP_400_BAD_REQUEST,
            "invalid_request",
            "send the report as multipart/form-data with one field named file",
        )
    limit = settings.trader_report_max_bytes + MULTIPART_OVERHEAD_BYTES
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise _too_large()  # before taking a slot or reading anything
    async with _slot():
        body = await _read_body(request, limit)
        try:
            answer = await ai.trader_evaluate(body, content_type, request_id_var.get() or "")
        except AIUnavailableError:
            raise _error(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "trader_unavailable",
                "the trader analysis service is not available, try again later",
            ) from None
        except AIServiceError:
            raise _error(
                status.HTTP_502_BAD_GATEWAY, "analysis_failed", "the report could not be analysed"
            ) from None
        finally:
            del body  # the report is not kept past the call
    if answer.status != 200:
        code, reason, message = ENGINE_ERRORS.get(
            answer.status,
            (status.HTTP_502_BAD_GATEWAY, "analysis_failed", "the report could not be analysed"),
        )
        raise _error(code, reason, message)
    headers = {"Cache-Control": "no-store"}
    if answer.content_encoding:
        headers["Content-Encoding"] = answer.content_encoding
    return Response(answer.body, media_type="application/json", headers=headers)
