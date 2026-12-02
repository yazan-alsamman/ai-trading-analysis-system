# AI model providers (Gemini or a hosted open-weight model)

The assistant chat (`docs/ai-chat.md`) and the chart image analysis (`docs/chart-analysis.md`)
can use either Google Gemini (the default) or an open-weight model served by a hosted API that
speaks the OpenAI `/chat/completions` format, such as [OpenRouter](https://openrouter.ai).
Nothing runs on our own servers for this: no model download, no GPU, no extra container. The API
contract does not change: the same routes, request and response bodies and error codes. Only the
`model` field of a chat answer and of a stored analysis shows which model answered.

Code: `backend/app/llm/hosted.py` (the client), `backend/app/vision/open_model.py` (chart
analysis with the hosted model), the provider switch in `backend/app/assistant/chat.py:ask` and
`backend/app/vision/gemini.py:analyse`. Tests: `backend/tests/test_llm_hosted.py` (the API is an
httpx mock, Gemini a fake client; no real provider or key is ever called).

The setup explanations of the ai-service (`ai-service/app/agent/llm.py`) still use Gemini; that
service is not changed here.

A self-hosted Qwen3.5-4B through Ollama was tried first (`notebooks/qwen_gemini_evaluation.ipynb`)
and dropped: the model (~3.3 GB) does not fit the 2 vCPU production VPS.

## Settings

| Setting | Default | |
|---|---|---|
| `AI_LLM_PROVIDER` | `gemini` | `gemini` or `hosted` |
| `LLM_BASE_URL` | empty | e.g. `https://openrouter.ai/api/v1` |
| `LLM_API_KEY` | empty | one key, or several separated by commas (tried in order); **server `.env` only, never in git**; never logged |
| `LLM_MODEL` | empty | a model that accepts images, e.g. `google/gemma-4-31b-it:free`; several separated by commas are sent as OpenRouter's `models` fallback list |
| `LLM_KEY_REST_SECONDS` | `600` | how long a key that answered 429/401/402/403 is skipped |
| `LLM_REASONING` | `off` | thinking of reasoning models (OpenRouter's `reasoning` field): `off`, `low`/`medium`/`high`, or `default` (not sent) |
| `LLM_MIN_OUTPUT_TOKENS` | `4096` | the smallest `max_tokens` sent; thinking counts against it |
| `LLM_RESPONSE_FORMAT` | `json_schema` | how the chart JSON is asked for: `json_schema`, `json_object` or `none` |
| `LLM_CHAT_TIMEOUT_SECONDS` | `25` | the hosted model's share of `AI_CHAT_TIMEOUT_SECONDS` (40) |
| `LLM_CHART_TIMEOUT_SECONDS` | `30` | its share of `CHART_VISION_TIMEOUT_SECONDS` (45) |

The hosted model is on only when `AI_LLM_PROVIDER=hosted` and all of `LLM_BASE_URL`,
`LLM_API_KEY` and `LLM_MODEL` are set.

`LLM_RESPONSE_FORMAT`: `json_schema` sends the `ModelChartAnalysis` schema as structured
outputs (strict, every key required). Not every free model supports it; with `json_object` (JSON
mode) or `none` the schema is added to the request text instead. The answer is validated with
Pydantic in every mode, and a Markdown code fence around the JSON is removed.

## Behaviour with `AI_LLM_PROVIDER=hosted`

1. The hosted model answers first: the same system prompts as Gemini (`assistant_v1`,
   `chart_v1`), chat temperature 0.4 as with Gemini, chart temperature 0, seed 42. The chart
   image is sent as a base64 `data:` URL in an `image_url` part of the user message.
2. **Several keys.** With `LLM_API_KEY=key1,key2` the first key is used until it answers 429
   (its quota is used up), 401, 402 or 403; then the second key is tried at once, inside the same
   time budget. A key rests for `LLM_KEY_REST_SECONDS` only when its daily free quota is used
   up (`free-models-per-day`) or it is refused (401/402/403). A 429 because the model is
   rate limited upstream (OpenRouter's shared pool for popular free models) is the same for
   every key, so no key rests; list several models in `LLM_MODEL` for that case. The provider's
   reason is logged with each 429. Each
   backend worker keeps this in memory. Keys appear in logs by position (`key #1`), never by value.
3. **Fallback.** When the hosted model times out, is unreachable, answers 5xx, 401/402/403 or
   **429 (the free quota of every key is used up)**, returns an error object, empty or invalid JSON, or hits
   its token limit, and `GEMINI_API_KEY` is set, Gemini answers with the rest of the feature's
   budget (chat 40 − 25 = at least 15 s, chart 45 − 30 = at least 15 s).
4. **Hosted model alone** (no Gemini key): it gets the whole budget, and its failures map to the
   usual codes: 503 `timeout` / `model_unavailable` with `Retry-After`, 422 `empty_answer`,
   `invalid_answer` or `could_not_analyse`. Quota give-back is unchanged.
5. A feature is enabled when its flag is on and either the hosted model or a Gemini key is
   configured.

## Free limits (OpenRouter, checked 2026-12-02)

Models with the `:free` suffix: 20 requests per minute, and **50 requests per day per account**
until 10 USD of credits have been bought once, then 1,000 per day
([limits](https://openrouter.ai/docs/api/reference/limits)). The per-user daily limits of the chat
and the chart analysis still apply on top. Beyond the free quota OpenRouter answers 429 and
the next key or Gemini takes over. The daily limit belongs to the **account**, so a second key
only adds quota when it comes from a different OpenRouter account. Free providers may log prompts; do not send personal data in prompts.

## Turning it on (production)

In `/opt/trading/.env` on the server (back the file up first), then recreate the backend:

```bash
AI_LLM_PROVIDER=hosted
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=sk-or-first...,sk-or-second...
LLM_MODEL=google/gemma-4-31b-it:free
```

```bash
docker compose -p trading -f docker-compose.yml --env-file .env --env-file image.env \
  up -d --no-deps --force-recreate backend
```

To turn it off, set `AI_LLM_PROVIDER=gemini` and recreate the backend again.
