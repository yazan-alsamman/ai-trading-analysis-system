"""Evaluate the local C4-L baseline via a loopback-only llama-server."""

import httpx

from app.research.sentiment.baselines import GEMINI_PROMPT, LABELS, SEED, evaluate, load_development
from app.research.sentiment.data import Config

MODEL = "qwen3.5-4b-c4l"
INVALID = "invalid"


def classify(client: httpx.Client, headline: str) -> str:
    response = client.post(
        "/v1/chat/completions",
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": GEMINI_PROMPT.format(headline=headline)}],
            "temperature": 0,
            "seed": SEED,
            "max_tokens": 12,
            "reasoning_effort": "none",
        },
    )
    response.raise_for_status()
    message = response.json()["choices"][0]["message"]
    label = (message.get("content") or "").strip().lower()
    if label not in LABELS or message.get("reasoning_content"):
        return INVALID
    return label


def run(cfg: Config, port: int, *, check: bool = False) -> dict:
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}", timeout=60, trust_env=False
    ) as client:
        if check:
            return {"label": classify(client, "Gold rose as the dollar weakened.")}
        _, validation = load_development(cfg)
        predicted = [classify(client, headline) for headline in validation["headline"]]
    return {
        "baseline": "C4-L",
        "validation_rows": len(validation),
        "invalid_responses": predicted.count(INVALID),
        **evaluate(validation["label"], predicted),
        "invalid_by_actual_label": {
            label: sum(
                actual == label and prediction == INVALID
                for actual, prediction in zip(validation["label"], predicted, strict=True)
            )
            for label in LABELS
        },
    }
