"""A hosted open-weight model through any OpenAI-compatible ``/chat/completions`` API
(docs/ai-providers.md), e.g. OpenRouter.

``AI_LLM_PROVIDER=hosted`` with ``LLM_BASE_URL``, ``LLM_API_KEY`` and ``LLM_MODEL`` turns it on
for the assistant chat and the chart image analysis; ``gemini`` (the default) leaves both
features exactly as before. When the hosted model fails, is rate limited (a used-up free quota)
or is slower than ``LLM_*_TIMEOUT_SECONDS``, the caller falls back to Gemini if
``GEMINI_API_KEY`` is set. One call, no retries here: the callers own the time budget.

The key lives only in the server ``.env``; it is never logged. Logged by the callers: model,
token counts, latency. Never the prompt, the image or the answer.

``LLM_RESPONSE_FORMAT`` says how a JSON answer (the chart analysis) is asked for:
``json_schema`` (structured outputs, the default), ``json_object`` (JSON mode, the schema is
added to the request text) or ``none`` (only the request text). Not every free model supports
structured outputs; the answer is validated by the caller either way.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)
Provider = Literal["gemini", "hosted"]
SEED = 42
# tests only: an httpx mock transport for every call
TRANSPORT: httpx.AsyncBaseTransport | None = None


class HostedError(Exception):
    """A failed call. ``code``: ``timeout``, ``unavailable`` (network, 5xx, 401/402/403/429),
    ``rejected`` (other 4xx), ``empty_answer``, ``too_long`` (the token limit cut the answer) or
    ``invalid_answer``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class HostedReply:
    content: str
    model: str
    input_tokens: int | None
    output_tokens: int | None


def provider() -> Provider:
    return "hosted" if get_settings().ai_llm_provider.strip().lower() == "hosted" else "gemini"


def api_keys() -> list[str]:
    """``LLM_API_KEY``: one key, or several separated by commas, tried in order."""
    return [key.strip() for key in get_settings().llm_api_key.split(",") if key.strip()]


def _now() -> float:
    return time.monotonic()


# key index -> monotonic time until which it is skipped (its quota is used up or it is refused);
# per process, so each worker learns it with one fast extra call
_RESTING: dict[int, float] = {}
QUOTA_STATUSES = (401, 402, 403, 429)


def configured() -> tuple[bool, str | None]:
    """(the hosted model is usable, why not)."""
    settings = get_settings()
    if provider() != "hosted":
        return False, "AI_LLM_PROVIDER is not hosted"
    if not settings.llm_base_url.strip():
        return False, "LLM_BASE_URL is not set"
    if not api_keys():
        return False, "LLM_API_KEY is not set"
    if not models():
        return False, "LLM_MODEL is not set"
    return True, None


def models() -> list[str]:
    """``LLM_MODEL``: one model, or several separated by commas. With several, OpenRouter's
    ``models`` list routes a request to the next one when the first is rate limited or down."""
    return [m.strip() for m in get_settings().llm_model.split(",") if m.strip()]


def model_name() -> str:
    """The model asked first (the stored row and the admin status; an answer carries the model
    that actually answered)."""
    names = models()
    return names[0] if names else ""


def _with_image(message: dict[str, Any], image: bytes) -> dict[str, Any]:
    data = base64.b64encode(image).decode()
    # the image is re-encoded as PNG or JPEG upstream (app/vision/images.py); the data URL's
    # type only needs to be a valid image type for the provider
    mime = "image/png" if image[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    return {
        **message,
        "content": [
            {"type": "text", "text": message["content"]},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}},
        ],
    }


async def chat(
    messages: list[dict[str, Any]],
    *,
    timeout: float,
    max_tokens: int,
    temperature: float,
    schema: dict[str, Any] | None = None,
    image: bytes | None = None,
) -> HostedReply:
    """One ``/chat/completions`` call. ``image`` is attached to the last user message. With
    ``schema`` a JSON answer is asked for (``LLM_RESPONSE_FORMAT``); the caller validates it."""
    settings = get_settings()
    response_format = settings.llm_response_format.strip().lower()
    if schema is not None and response_format != "json_schema":
        last = messages[-1]
        messages = [
            *messages[:-1],
            {
                **last,
                "content": f"{last['content']}\nAnswer with one JSON object only, matching this "
                f"JSON schema:\n{json.dumps(schema, separators=(',', ':'))}",
            },
        ]
    if image is not None:
        messages = [*messages[:-1], _with_image(messages[-1], image)]
    payload: dict[str, Any] = {
        "model": model_name(),
        **({"models": models()} if len(models()) > 1 else {}),
        "messages": messages,
        # reasoning models spend output tokens on thinking first; never cut the answer short
        "max_tokens": max(max_tokens, settings.llm_min_output_tokens),
        "temperature": temperature,
        "stream": False,
        "seed": SEED,
    }
    reasoning = settings.llm_reasoning.strip().lower()
    if reasoning in ("off", "none", "false"):
        # OpenRouter's unified switch; a model that cannot turn thinking off ignores it
        payload["reasoning"] = {"enabled": False}
    elif reasoning in ("low", "medium", "high"):
        payload["reasoning"] = {"effort": reasoning, "exclude": True}
    if schema is not None and response_format == "json_schema":
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": "answer", "strict": True, "schema": schema},
        }
    elif schema is not None and response_format == "json_object":
        payload["response_format"] = {"type": "json_object"}
    url = settings.llm_base_url.strip().rstrip("/") + "/chat/completions"
    response = await _post_with_keys(url, payload, timeout)
    # 429: every key's free quota is used up; treated like an outage so Gemini can take over
    if response.status_code >= 500 or response.status_code in QUOTA_STATUSES:
        raise HostedError("unavailable", f"the hosted model answered {response.status_code}")
    if response.status_code >= 400:
        raise HostedError("rejected", f"the hosted model answered {response.status_code}")
    try:
        body = response.json()
        if body.get("error"):
            # some gateways answer 200 with an upstream error object
            raise HostedError("unavailable", "the hosted model returned an error")
        choice = (body.get("choices") or [{}])[0]
        content = (choice.get("message") or {}).get("content") or ""
        usage = body.get("usage") or {}
    except (ValueError, AttributeError, IndexError, TypeError):
        raise HostedError("invalid_answer", "the hosted model sent invalid JSON") from None
    if choice.get("finish_reason") == "length":
        raise HostedError("too_long", "the hosted model reached its token limit")
    content = _strip_fence(content.strip()) if schema is not None else content.strip()
    if not content:
        raise HostedError("empty_answer", "the hosted model returned an empty answer")
    return HostedReply(
        content=content,
        model=str(body.get("model") or model_name()),
        input_tokens=usage.get("prompt_tokens"),
        output_tokens=usage.get("completion_tokens"),
    )


async def _post_with_keys(url: str, payload: dict[str, Any], timeout: float) -> httpx.Response:
    """POST with the first key that is not resting. A key answered 429 (its free quota is used
    up), 401, 402 or 403 rests for ``LLM_KEY_REST_SECONDS`` and the next key is tried at once,
    within the same ``timeout``. The last answer is returned when every key is used up; the
    caller then falls back to Gemini. Keys are logged by position only, never by value."""
    keys = api_keys()
    deadline = _now() + timeout
    rest = get_settings().llm_key_rest_seconds
    ready = [i for i in range(len(keys)) if _RESTING.get(i, 0.0) <= _now()]
    order = ready or list(range(len(keys)))  # all resting: try them again rather than fail
    response: httpx.Response | None = None
    for i in order:
        left = deadline - _now()
        if left <= 0:
            raise HostedError("timeout", "the hosted model did not answer in time")
        try:
            async with httpx.AsyncClient(timeout=left, transport=TRANSPORT) as client:
                response = await client.post(
                    url, json=payload, headers={"Authorization": f"Bearer {keys[i]}"}
                )
        except httpx.TimeoutException:
            raise HostedError("timeout", "the hosted model did not answer in time") from None
        except (httpx.HTTPError, OSError) as exc:
            # the exception text never holds the key (it is a header, not part of the URL)
            raise HostedError("unavailable", f"the hosted model is unreachable ({exc})") from None
        if response.status_code not in QUOTA_STATUSES:
            _RESTING.pop(i, None)
            return response
        reason = _error_message(response)
        # Only a used-up daily quota or a refused key makes the key rest. A per-minute limit or a
        # model that is rate limited upstream (common for popular free models) passes on its own
        # and is the same for every key.
        resting = response.status_code != 429 or "per-day" in reason.lower()
        if resting:
            _RESTING[i] = _now() + rest
        logger.warning(
            "hosted model: key #%d answered %d (%s)%s",
            i + 1, response.status_code, reason, f", resting {rest}s" if resting else "",
        )  # fmt: skip
    assert response is not None
    return response


def _error_message(response: httpx.Response) -> str:
    """The provider's short reason (e.g. "Rate limit exceeded: free-models-per-day" or "... is
    temporarily rate-limited upstream"), for the log. Never holds the key: keys travel only in
    the request header."""
    try:
        error = response.json().get("error") or {}
        message = str(error.get("message") or "")
        raw = (error.get("metadata") or {}).get("raw")
        if raw:
            message = f"{message}: {raw}"
    except (ValueError, AttributeError):
        message = ""
    return " ".join(message.split())[:200] or "no reason given"


def _strip_fence(content: str) -> str:
    """Without structured outputs some models wrap JSON in a Markdown code fence."""
    if content.startswith("```"):
        content = content.split("\n", 1)[1] if "\n" in content else ""
        if content.rstrip().endswith("```"):
            content = content.rstrip()[:-3]
    return content.strip()


def parse_json(content: str) -> Any:
    try:
        return json.loads(content)
    except ValueError:
        raise HostedError("invalid_answer", "the hosted model's answer is not JSON") from None
