"""A self-hosted model through Ollama's ``/api/chat`` (docs/ai-providers.md).

``AI_LLM_PROVIDER=qwen`` and ``OLLAMA_URL`` (an internal address, never a public port) turn it
on for the assistant chat and the chart image analysis; ``gemini`` (the default) leaves both
features exactly as before. When Qwen fails or is slower than ``OLLAMA_*_TIMEOUT_SECONDS``, the
caller falls back to Gemini if ``GEMINI_API_KEY`` is set.

One call, no retries here: the callers own the time budget. ``think`` is off and the
temperature and seed are fixed, as in the evaluation (``notebooks/qwen_gemini_evaluation.ipynb``).
Logged by the callers: model, token counts, latency. Never the prompt, the image or the answer.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any, Literal

import httpx

from app.core.config import get_settings

Provider = Literal["gemini", "qwen"]
SEED = 42
# tests only: an httpx mock transport for every call
TRANSPORT: httpx.AsyncBaseTransport | None = None


class OllamaError(Exception):
    """A failed call. ``code``: ``timeout``, ``unavailable`` (network, 5xx), ``rejected`` (4xx),
    ``empty_answer``, ``too_long`` (the token limit cut the answer) or ``invalid_answer``."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class OllamaReply:
    content: str
    model: str
    input_tokens: int | None
    output_tokens: int | None


def provider() -> Provider:
    return "qwen" if get_settings().ai_llm_provider.strip().lower() == "qwen" else "gemini"


def configured() -> tuple[bool, str | None]:
    """(Qwen usable, why not)."""
    if provider() != "qwen":
        return False, "AI_LLM_PROVIDER is not qwen"
    if not get_settings().ollama_url.strip():
        return False, "OLLAMA_URL is not set"
    return True, None


def model_name() -> str:
    return get_settings().ollama_model.strip()


async def chat(
    messages: list[dict[str, Any]],
    *,
    timeout: float,
    max_tokens: int,
    temperature: float,
    schema: dict[str, Any] | None = None,
    image: bytes | None = None,
) -> OllamaReply:
    """One ``/api/chat`` call. ``image`` is attached to the last user message. With ``schema``
    the answer is constrained to that JSON schema (it is still validated by the caller)."""
    settings = get_settings()
    if image is not None:
        messages = [*messages[:-1], {**messages[-1], "images": [base64.b64encode(image).decode()]}]
    payload: dict[str, Any] = {
        "model": model_name(),
        "messages": messages,
        "stream": False,
        "think": False,
        "keep_alive": settings.ollama_keep_alive,
        "options": {
            "temperature": temperature,
            "seed": SEED,
            "num_ctx": settings.ollama_num_ctx,
            "num_predict": max_tokens,
        },
    }
    if schema is not None:
        payload["format"] = schema
    url = settings.ollama_url.strip().rstrip("/") + "/api/chat"
    try:
        # trust_env=False: an internal address, never through a proxy from the environment
        async with httpx.AsyncClient(
            timeout=timeout, trust_env=False, transport=TRANSPORT
        ) as client:
            response = await client.post(url, json=payload)
    except httpx.TimeoutException:
        raise OllamaError("timeout", "the self-hosted model did not answer in time") from None
    except (httpx.HTTPError, OSError) as exc:
        raise OllamaError("unavailable", f"the self-hosted model is unreachable ({exc})") from None
    if response.status_code >= 500:
        raise OllamaError("unavailable", f"the self-hosted model answered {response.status_code}")
    if response.status_code >= 400:
        raise OllamaError("rejected", f"the self-hosted model answered {response.status_code}")
    try:
        body = response.json()
        content = (body.get("message") or {}).get("content") or ""
    except (ValueError, AttributeError):
        raise OllamaError("invalid_answer", "the self-hosted model sent invalid JSON") from None
    if body.get("done_reason") == "length":
        raise OllamaError("too_long", "the self-hosted model reached its token limit")
    content = content.strip()
    if not content:
        raise OllamaError("empty_answer", "the self-hosted model returned an empty answer")
    return OllamaReply(
        content=content,
        model=str(body.get("model") or model_name()),
        input_tokens=body.get("prompt_eval_count"),
        output_tokens=body.get("eval_count"),
    )


def parse_json(content: str) -> Any:
    try:
        return json.loads(content)
    except ValueError:
        raise OllamaError("invalid_answer", "the self-hosted model's answer is not JSON") from None
