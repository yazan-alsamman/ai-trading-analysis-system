"""The chart image analysis with a self-hosted Qwen through Ollama (docs/ai-providers.md).

Same prompt (``prompts/chart_v1.md``), same request text and the same ``ModelChartAnalysis``
answer as Gemini, validated again with Pydantic. The schema is passed as Ollama's ``format``
with every key required, and the request text adds the compactness rules the evaluation needed
(``notebooks/qwen_gemini_evaluation.ipynb``): without them the 4B model left the structured
fields empty or ran out of tokens.
"""

from __future__ import annotations

import time
from functools import lru_cache
from typing import Any

from pydantic import ValidationError

from app.llm import ollama
from app.vision.images import PreparedImage
from app.vision.schemas import ModelChartAnalysis

MAX_TOKENS = 1536
TEMPERATURE = 0.0  # the evaluated setting; Gemini keeps its own 0.2
QWEN_RULES = (
    "Return every schema key. For a chart, put the visible symbol and timeframe, the trend and "
    "a brief summary in their dedicated fields; use null for unreadable labels. Keep the JSON "
    "compact: at most two summary sentences, short reasons and warnings, no repeated "
    "commentary. If the price axis has no readable values, keep both level lists empty and "
    "every idea price null. For an image that is not a chart, set is_chart to false and leave "
    "every analysis field empty or null."
)


@lru_cache
def schema() -> dict[str, Any]:
    data = ModelChartAnalysis.model_json_schema()
    data["required"] = list(data["properties"])
    data["additionalProperties"] = False
    return data


async def analyse(
    image: PreparedImage,
    language: str,
    symbol: str | None,
    timeframe: str | None,
    *,
    timeout: float,
) -> tuple[ModelChartAnalysis, ollama.OllamaReply, int]:
    """(analysis, reply, latency in ms), or :class:`ollama.OllamaError`."""
    from app.vision import gemini  # noqa: PLC0415 - the shared prompt and request text

    text = f"{gemini._request_text(language, symbol, timeframe)}\n{QWEN_RULES}"
    started = time.monotonic()
    reply = await ollama.chat(
        [
            {"role": "system", "content": gemini.prompt()},
            {"role": "user", "content": text},
        ],
        timeout=timeout,
        max_tokens=MAX_TOKENS,
        temperature=TEMPERATURE,
        schema=schema(),
        image=image.data,
    )
    latency_ms = round((time.monotonic() - started) * 1000)
    try:
        analysis = ModelChartAnalysis.model_validate(ollama.parse_json(reply.content))
    except ValidationError as exc:
        raise ollama.OllamaError(
            "invalid_answer", f"the answer did not match the schema ({exc.error_count()} errors)"
        ) from None
    return analysis, reply, latency_ms
