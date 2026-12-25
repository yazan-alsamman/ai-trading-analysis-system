"""POST /v1/trader/evaluate: one MT5 History Report in (multipart field ``file``), the report
JSON (schema v3: the milestone-1 report plus features, detectors with their validation status,
the trader type, the Layer A rule score, the Layer B outcome score and the final score with its
bootstrap band and grade) out, gzip-compressed (decision 38). Decisions 67, 68, 70-72, 75-77, 81.

Stateless and synchronous. The upload is read into memory only: the body is streamed with a
size cap and the multipart form is split here, because Starlette's form parser spools a file
larger than 1 MB to a temporary file on disk. Nothing about the trader is written, stored or
logged (an unexpected failure logs only the exception's type).

The engine's own upload-safety limits and time budget ([upload] in config/rules_v1.toml) apply
unchanged inside ``analyse``. A refusal answers with a reason code:

    limit_exceeded        413  an upload-safety limit (size, XLSX parts or ratio, rows, columns,
                               XML declarations)
    unsupported_file      422  not a readable MT5 History Report in a supported profile
    time_budget_exceeded  503  the analysis ran past its time budget
    invalid_request       400  not multipart/form-data, no single ``file`` field, or a query
                               parameter that is not valid
    internal_error        500  anything else (no detail is returned)

Query parameters (step E6): ``lang`` ("en", the default, or "ar") for the narrative's language, and
``narrative`` ("auto", the default: the language model when GEMINI_API_KEY is set, else the
template; or "template" for template-only mode).

Logged-in access, rate limit and daily quota are out of scope for now (open item for the team).
This module imports no other ai-service module (decision 68; the narrative uses the team's
google-genai client setup, app/agent/llm.py, the one exception the decision allows).
"""

import gzip
import logging
from email.message import Message
from email.parser import BytesHeaderParser
from email.policy import HTTP
from functools import cache
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

from app.trader.analysis import Sources, dumps
from app.trader.engine.report_v3 import analyse_v3
from app.trader.ledger.config import RulesConfig, load_config
from app.trader.report.errors import ReportParseError

ROUTE = "/v1/trader/evaluate"
FIELD = "file"
# room for the multipart boundaries and part headers around the file itself
MULTIPART_OVERHEAD_BYTES = 64 * 1024

log = logging.getLogger(__name__)
router = APIRouter()


class Refused(Exception):
    def __init__(self, reason: str, status: int, message: str) -> None:
        super().__init__(message)
        self.reason, self.status, self.message = reason, status, message


# ReportParseError carries a short sentence (never text from the file); these words in it name
# an upload-safety limit. Every message the engine can raise is classified in
# tests/trader/test_api.py, so a new message cannot silently fall into the wrong code.
LIMIT_WORDS = ("too large", "too many", "compressed suspiciously", "forbidden XML declaration")
TIME_BUDGET_WORDS = ("took too long",)


def reason_for(error: ReportParseError) -> Refused:
    message = str(error)
    if any(w in message for w in TIME_BUDGET_WORDS):
        return Refused("time_budget_exceeded", 503, message)
    if any(w in message for w in LIMIT_WORDS):
        return Refused("limit_exceeded", 413, message)
    return Refused("unsupported_file", 422, message)


@cache
def config() -> RulesConfig:
    return load_config()


def default_sources() -> Sources:
    """The calendar shipped with the package and the candles chosen by TRADER_PRICE_SOURCE
    (step E12, app/trader/market/backend_candles.py). Unset: as before E12, candles only where
    a development export is configured (TRADER_ANALYSIS_PRIVATE_DIR); "backend" or "hybrid":
    the team's REST endpoint, alone or after the export's last bar. Without candles every
    candle-dependent part of the report says it is unavailable. Called for each request: a
    backend source is new each time; the export and the calendar are built once per process."""
    from app.trader.market.backend_candles import request_sources

    return request_sources(config().market)


def get_sources() -> Sources:
    """The analysis sources (a FastAPI dependency, so tests can replace it)."""
    return default_sources()


def max_body_bytes() -> int:
    return config().upload["max_file_bytes"] + MULTIPART_OVERHEAD_BYTES


async def read_body(request: Request, limit: int) -> bytes:
    """The request body in memory, refused as soon as it passes ``limit``."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise Refused("limit_exceeded", 413, "The file is too large.")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise Refused("limit_exceeded", 413, "The file is too large.")
    return bytes(body)


def file_from_multipart(content_type: str, body: bytes) -> bytes:
    """The bytes of the single ``file`` part of a multipart/form-data body, exactly as sent."""
    header = Message()
    header["content-type"] = content_type
    boundary = header.get_param("boundary")
    if header.get_content_type() != "multipart/form-data" or not isinstance(boundary, str):
        raise Refused("invalid_request", 400, "Send the report as multipart/form-data.")
    if not boundary or len(boundary) > 200:
        raise Refused("invalid_request", 400, "The multipart boundary is not valid.")
    delimiter = b"\r\n--" + boundary.encode("latin-1")
    pieces = (b"\r\n" + body).split(delimiter)
    # pieces[0] is the preamble; the last piece must be the close delimiter's "--"
    if len(pieces) < 3 or not pieces[-1].startswith(b"--"):
        raise Refused("invalid_request", 400, "The multipart body is incomplete.")
    found: list[bytes] = []
    for piece in pieces[1:-1]:
        head, separator, content = piece.partition(b"\r\n\r\n")
        if not separator:
            raise Refused("invalid_request", 400, "A multipart part has no headers.")
        # the rest of the delimiter line (transport padding) ends at the first line break
        headers = BytesHeaderParser(policy=HTTP).parsebytes(head.partition(b"\r\n")[2] + b"\r\n")
        disposition = headers.get("content-disposition")
        if disposition is not None and disposition.params.get("name") == FIELD:
            found.append(content)
    if len(found) != 1:
        raise Refused("invalid_request", 400, f"Send exactly one '{FIELD}' field.")
    return found[0]


def refusal(error: Refused) -> JSONResponse:
    return JSONResponse(
        {"detail": {"reason": error.reason, "message": error.message}},
        status_code=error.status,
        headers={"Cache-Control": "no-store"},
    )


LANGUAGES = ("en", "ar")
NARRATIVE_MODES = ("auto", "template")


def options(request: Request) -> tuple[str, str]:
    """(lang, narrative mode) from the query string; refused when not valid."""
    query = request.query_params
    unknown = set(query) - {"lang", "narrative"}
    lang, mode = query.get("lang", "en"), query.get("narrative", "auto")
    if unknown or lang not in LANGUAGES or mode not in NARRATIVE_MODES:
        raise Refused("invalid_request", 400,
                      "Query parameters: lang=en|ar and narrative=auto|template.")  # fmt: skip
    return lang, mode


def evaluate_bytes(file_bytes: bytes, sources: Sources, lang: str = "en",
                   narrative: str = "auto") -> dict:  # fmt: skip
    """The schema-v3 report, with its narrative in ``lang``."""
    return analyse_v3(file_bytes, sources, config(), lang=lang, narrative=narrative)


MULTIPART_SCHEMA = {
    "parameters": [
        {
            "name": "lang",
            "in": "query",
            "required": False,
            "schema": {"type": "string", "enum": list(LANGUAGES), "default": "en"},
            "description": "Language of the narrative",
        },
        {
            "name": "narrative",
            "in": "query",
            "required": False,
            "schema": {"type": "string", "enum": list(NARRATIVE_MODES), "default": "auto"},
            "description": "auto: the language model when configured, else the template",
        },
    ],  # fmt: skip
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": [FIELD],
                    "properties": {
                        FIELD: {
                            "type": "string",
                            "format": "binary",
                            "description": "MT5 History Report, .html or .xlsx",
                        }
                    },
                }
            }
        },
    },
    "responses": {
        "200": {
            "description": "Report JSON (schema v3), gzip-compressed",
            "content": {"application/json": {}},
        },
        "400": {"description": "invalid_request"},
        "413": {"description": "limit_exceeded"},
        "422": {"description": "unsupported_file"},
        "503": {"description": "time_budget_exceeded"},
    },
}


@router.post(ROUTE, openapi_extra=MULTIPART_SCHEMA, response_class=Response)
async def evaluate_report(
    request: Request, sources: Annotated[Sources, Depends(get_sources)]
) -> Response:
    """Analyse one uploaded MT5 History Report; nothing is stored."""
    try:
        lang, mode = options(request)
        body = await read_body(request, max_body_bytes())
        file_bytes = file_from_multipart(request.headers.get("content-type", ""), body)
        del body
        try:
            report = await run_in_threadpool(evaluate_bytes, file_bytes, sources, lang, mode)
        except ReportParseError as error:
            raise reason_for(error) from None
    except Refused as error:
        return refusal(error)
    except Exception as error:  # never let a trace carry file content into a log
        log.error("trader evaluate failed: %s", type(error).__name__)
        return refusal(Refused("internal_error", 500, "The report could not be analysed."))
    payload = gzip.compress(dumps(report).encode("utf-8"), mtime=0)
    return Response(
        payload,
        media_type="application/json",
        headers={"Content-Encoding": "gzip", "Cache-Control": "no-store"},
    )
