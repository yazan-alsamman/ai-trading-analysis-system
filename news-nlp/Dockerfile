# news-nlp: the gold headline sentiment classifier (PREREG_SENTIMENT §11). ONNX on CPU, no torch.
# The weights are never in the image or the repository: they are mounted read-only at /models
# from /opt/trading/models/finbert-gold-v1 on the server (docs/news-nlp.md).
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MODEL_DIR=/models

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py ./

EXPOSE 8003
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8003", "--workers", "1"]
