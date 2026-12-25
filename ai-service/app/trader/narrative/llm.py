"""A5: the language-model call, through the team's google-genai client setup (decision 68).

``app.agent.llm.Gemini`` builds the client (key, per-call timeout, one HTTP attempt) and parses the
structured answer; importing it loads only pydantic (checked in step E6, PART 0.3). Its own
``write`` uses the team's temperature (0.2) and output limit, so this subclass sends the request
with the narrative's settings (temperature 0, its own output limit) and logs nothing: the key,
the payload and the text are never logged.
"""

from __future__ import annotations

import os
import time

from app.agent.llm import DEFAULT_MODEL, Answer, Gemini, Reply, parse


class NarrativeGemini(Gemini):
    def __init__(self, api_key: str, model: str, timeout_s: float, temperature: float,
                 max_output_tokens: int, client=None):  # fmt: skip
        super().__init__(api_key, model, timeout_s, client)
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens

    def write(self, system: str, request: str) -> Reply:
        from google.genai import types

        t0 = time.monotonic()
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=self.temperature,
            max_output_tokens=self.max_output_tokens,
            response_mime_type="application/json",
            response_schema=Answer,
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        )
        try:
            resp = self.client().models.generate_content(
                model=self.model, contents=request, config=config
            )
        except Exception as e:  # network, timeout, 4xx / 5xx: the template answers
            return Reply(None, self.model, f"error: {type(e).__name__}",
                         int((time.monotonic() - t0) * 1000))  # fmt: skip
        text, why = parse(resp)
        return Reply(text, self.model, why, int((time.monotonic() - t0) * 1000))


def model_name(cfg: dict) -> str:
    """A trader-specific model if named, else the team's default (GEMINI_MODEL or its default)."""
    named = os.environ.get(cfg["llm"]["model_env"], "").strip()
    team = os.environ.get("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    return named or team


def provider(cfg: dict, timeout_s: float):
    """A provider for one call, or None when GEMINI_API_KEY is not set."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    llm = cfg["llm"]
    return NarrativeGemini(key, model_name(cfg), timeout_s, llm["temperature"],
                           llm["max_output_tokens"])  # fmt: skip
