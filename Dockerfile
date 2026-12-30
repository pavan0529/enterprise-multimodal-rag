FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/home/appuser/.cache/huggingface \
    TIKTOKEN_CACHE_DIR=/home/appuser/.cache/tiktoken \
    HF_HUB_DISABLE_TELEMETRY=1 \
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=2
WORKDIR /app

# CPU embeddings only: do not install CUDA wheels or Office/ingestion packages.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-chat.txt requirements.txt /app/
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch==2.16.0" \
    && pip install --no-cache-dir -r /app/requirements-chat.txt -c /app/requirements.txt

COPY shared /app/shared
COPY chat_service /app/chat_service
RUN useradd --create-home appuser \
    && mkdir -p /app/data/screenshots /home/appuser/.cache/huggingface /home/appuser/.cache/tiktoken \
    && chown -R appuser:appuser /app /home/appuser/.cache

USER appuser
EXPOSE 8000
CMD ["uvicorn", "chat_service.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
