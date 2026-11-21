FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AUTOMATU_MODE=cloud \
    AUTOMATU_HOST=0.0.0.0 \
    PORT=8080

WORKDIR /app

COPY pyproject.toml ./
COPY automatu ./automatu
COPY web ./web
COPY calibration.json ./

RUN pip install --no-cache-dir ".[gcp]" \
    && useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8080

CMD ["python", "-m", "automatu.cli", "serve", "--no-watch", "--port", "8080"]
