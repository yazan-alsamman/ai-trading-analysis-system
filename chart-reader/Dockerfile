# chart-reader: the CV-5 chart reader (chart-vision/PREREG_CV5.md). onnxruntime + tesseract, no
# torch and no Ultralytics package. The v4 weights are never in the image or the repository: they
# are mounted read-only at /models from /opt/trading/models/chart-reader-v4 on the server.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MODEL_DIR=/models \
    OMP_NUM_THREADS=1 READER_THREADS=1

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py detector.py cv5_read.py ./
COPY chartvision ./chartvision

EXPOSE 8004
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8004", "--workers", "1"]
