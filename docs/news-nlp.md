# Headline sentiment classifier (news-nlp)

The frozen F2 FinBERT model from the sentiment study (`ai-service/docs/sentiment/PREREG_SENTIMENT.md`,
result in `classifier_result.md`) served on the production server, as registered in §11:

- a separate container `news-nlp` (`news-nlp/`), **no torch**: the ONNX export of the model, fp32,
  onnxruntime on CPU (1 thread, `mem_limit 1200m`);
- weights only on the server in `/opt/trading/models/finbert-gold-v1/`, mounted read-only; never
  in the image or in this public repository (`.gitignore` refuses `*.onnx` and `*.safetensors`);
- off by default: `NEWS_NLP_ENABLED=false` in `.env`.

Model version `finbert-gold-v1` = candidate F2 (FinBERT, stage 1 on FinancialPhraseBank, then gold
headlines), learning rate 5e-5, seed **20261118**. The registered score is the mean of five seeds
(test macro-F1 0.891); one model is served, and the seed is the first registered seed, fixed before
looking at per-seed test scores (its own test macro-F1: 0.8885, accuracy 89.3%).

## API

`POST /api/v1/news/sentiment/classify` (login, or an API key with `news:read`; rate-limit cost 5):

```json
{"text": "Gold rises as dollar weakens after soft US jobs data"}
```

or up to 32 headlines in `{"texts": [...]}`. Answer:

```json
{
  "model": "finbert-gold-v1",
  "results": [
    {
      "text": "Gold rises as dollar weakens after soft US jobs data",
      "label": "positive",
      "probabilities": {"negative": 0.01, "neutral": 0.02, "positive": 0.97},
      "score": 0.96
    }
  ],
  "note": "Sentiment toward gold. The probabilities are overconfident ..."
}
```

`label` is the sentiment **for the gold price**, not the tone of the text. `score` = P(positive) −
P(negative), the value the §11 scoring task stores in `sentiment_score`. Nothing is stored by this
endpoint. 503 while the classifier is off, unreachable or has no model.

The probabilities are overconfident (ECE 0.058 on the test split; around 0.84 it is right 65% of
the time), so the product shows the label only, never a confidence percentage.

## Installing the model on the server (once per model version)

The model folder holds `model.onnx`, `tokenizer.json`, `config.json` and `model_info.json`. It is
made from the fine-tuned weights (`finetune-weights/F2/lr-5e-05-seed-20261118/` in the Colab
Drive folder `trading-sentiment`) by `news-nlp/export_onnx.py`, in a throwaway container that has
torch. The export fails and writes nothing unless ONNX and PyTorch probabilities agree within
1e-4 (§11). Its parity texts are written for the check; the §11 parity on the test headlines needs
the test data and runs separately (Colab).

```bash
W=/opt/trading/models/work/f2            # model.safetensors + config/tokenizer files from Drive
docker run --rm --memory 2500m --cpus 1 \
  -v /opt/trading/models/work:/work -v /opt/trading/news-nlp-src:/src:ro \
  -v /opt/trading/models/finbert-gold-v1:/out python:3.12-slim bash -c '
    pip install -q --index-url https://download.pytorch.org/whl/cpu torch &&
    pip install -q transformers onnx onnxruntime &&
    python /src/export_onnx.py --weights /work/f2 --out /out --seed 20261118'
rm -rf /opt/trading/models/work           # keep only the exported folder
```

Then, after a `.env` backup, `NEWS_NLP_ENABLED=true` and recreate `backend` and `news-nlp`.

## Automatic scoring of stored headlines

`news.classify` (Celery beat, minutes 2, 7, 12, ... so it runs 2 minutes after each `news.fetch`,
on the `maintenance` queue served by `worker-backtest`) labels new headlines when
`NEWS_NLP_ENABLED=true` (`backend/app/news/scoring.py`):

- It picks English articles with no `sentiment_label` yet, published in the last 30 days, newest
  first, at most 64 per run, within `NEWS_NLP_SCOPE`:
  - `gold_strict` (default): tagged to a gold instrument (`XAU/USD` or `XAUUSD`) and the title
    names gold (gold, bullion, XAU, precious metals). General market wraps the tagger linked to
    gold are left out.
  - `gold`: tagged to a gold instrument.
  - `all`: every English article (labels outside gold are only a rough tone).
  Switching the scope never deletes stored labels; set it in `.env` and restart `worker-backtest`.
- It sends the titles to news-nlp in batches of 32 and stores `sentiment_label`,
  `sentiment_score` (P(positive) - P(negative)), `sentiment_model` (`finbert-gold-v1`) and
  `sentiment_at`.
- It never overwrites a stored label (one pushed through `POST /ingest/news/sentiment` wins).
- If news-nlp is down, the run logs a warning and the next run retries.

These labels feed `GET /news/sentiment` and the assistant's "News sentiment (FinBERT)" line.

## Not done yet (§11)

- The daily sentiment index.
- Showing the label in the web and mobile news screens.
