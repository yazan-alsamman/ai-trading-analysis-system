# AI model providers (Gemini or self-hosted Qwen)

The assistant chat (`docs/ai-chat.md`) and the chart image analysis (`docs/chart-analysis.md`)
can use either Google Gemini (the default) or a self-hosted **Qwen3.5-4B** through
[Ollama](https://ollama.com). The API contract does not change: the same routes, request and
response bodies and error codes. Only the `model` field of a chat answer and of a stored
analysis shows which model answered.

Code: `backend/app/llm/ollama.py` (the Ollama client), `backend/app/vision/qwen.py` (chart
analysis with Qwen), the provider switch in `backend/app/assistant/chat.py:ask` and
`backend/app/vision/gemini.py:analyse`. Tests: `backend/tests/test_llm_provider.py` (Ollama is
an httpx mock, Gemini a fake client).

The setup explanations of the ai-service (`ai-service/app/agent/llm.py`) still use Gemini; that
service is not changed here.

## Settings

| Setting | Default | |
|---|---|---|
| `AI_LLM_PROVIDER` | `gemini` | `gemini` or `qwen` |
| `OLLAMA_URL` | empty | internal address of Ollama, e.g. `http://ollama:11434`; empty: Qwen off |
| `OLLAMA_MODEL` | `qwen3.5:4b-q4_K_M` | the evaluated model (text and images) |
| `OLLAMA_NUM_CTX` | `4096` | context tokens, as evaluated |
| `OLLAMA_KEEP_ALIVE` | `30m` | how long Ollama keeps the model loaded after a call |
| `OLLAMA_CHAT_TIMEOUT_SECONDS` | `25` | Qwen's share of `AI_CHAT_TIMEOUT_SECONDS` (40) |
| `OLLAMA_CHART_TIMEOUT_SECONDS` | `30` | Qwen's share of `CHART_VISION_TIMEOUT_SECONDS` (45) |

## Behaviour with `AI_LLM_PROVIDER=qwen`

1. Qwen answers first: `think` off, seed 42, the same system prompts as Gemini
   (`assistant_v1`, `chart_v1`). Chat temperature 0.4 as with Gemini; chart temperature 0, with
   the `ModelChartAnalysis` JSON schema as Ollama's `format` (every key required) and the
   compactness rules the evaluation needed. The answer is validated with Pydantic as before.
2. **Fallback.** When Qwen times out, is unreachable, answers 4xx/5xx, returns empty or invalid
   JSON, or hits its token limit, and `GEMINI_API_KEY` is set, Gemini answers with the rest of
   the feature's budget (chat 40 − 25 = at least 15 s, chart 45 − 30 = at least 15 s). The
   chart route stays inside Nginx's 60 s.
3. **Qwen alone** (no Gemini key): Qwen gets the whole budget, and its failures map to the
   usual codes: 503 `timeout` / `model_unavailable` with `Retry-After`, 422 `empty_answer`,
   `invalid_answer` or `could_not_analyse`. Quota give-back is unchanged.
4. A feature is enabled when its flag is on and either Qwen (`qwen` + `OLLAMA_URL`) or a Gemini
   key is configured.

## Running Ollama

Both compose files have an `ollama` service under the `qwen` profile, so it never starts by
default, and it has no published port.

```bash
# development
docker compose --profile qwen up -d ollama
docker compose exec ollama ollama pull qwen3.5:4b-q4_K_M
# .env: AI_LLM_PROVIDER=qwen, OLLAMA_URL=http://ollama:11434
```

In production it would start only with `COMPOSE_PROFILES=qwen` in the server `.env`
(`mem_limit: 6g`, `cpus: 2`). **Do not enable it on the current VPS**: it has 2 vCPUs, about
3.5 GB free memory and no swap, and the model alone is about 3.3 GB. Ollama can also run on a
separate server reached over a private network; then set only `OLLAMA_URL`.

## Evaluation status (2026-12-01)

From `notebooks/qwen_gemini_evaluation.ipynb` (branch `y/research-disclosure`):

- 11/11 synthetic cases and 7/7 representative checks passed after prompt and schema tuning on
  those same cases. No comparison with Gemini on real chart images or real questions yet.
- Latency on an RTX 3050 laptop GPU: chart 43–60 s, chat 3–24 s, explanation about 23 s. A
  CPU-only server is expected to be several times slower; nothing has been measured on a server.

Before switching production to Qwen: measure chat and chart latency on the target host (the
first call after a model load separately), and compare Qwen and Gemini on the same real,
labelled examples.
