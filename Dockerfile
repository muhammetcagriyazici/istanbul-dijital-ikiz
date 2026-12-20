# İstanbul Trafik Dijital İkizi — sunucu imajı
# Yerelde Docker gerekmez: `gcloud builds submit` imajı Google Cloud Build'de oluşturur.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PORT=8080
WORKDIR /app

COPY requirements-sunucu.txt .
RUN pip install -r requirements-sunucu.txt

# Kod + arayüz
COPY ikiz ikiz
COPY web web
# Modele hazır veri (gold, ~17 MB) ve ONNX model — eğitim çıktıları, git'te değil
COPY data/lake/gold data/lake/gold
COPY data/modeller/stgnn.onnx data/modeller/normalizasyon.json data/modeller/

RUN useradd --create-home ikiz && chown -R ikiz /app
USER ikiz

EXPOSE 8080
CMD exec uvicorn ikiz.api.app:app --host 0.0.0.0 --port ${PORT} --workers 1
