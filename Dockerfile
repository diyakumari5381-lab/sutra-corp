# SUTRA-Corp Cloud Deployment Dockerfile (Hugging Face Spaces / Render / Free CPU Cloud — Port 7860)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SUTRA_HOST=0.0.0.0 \
    SUTRA_PORT=7860 \
    SUTRA_DATA_DIR=/app/SUTRA_DATA_VAULT

WORKDIR /app

# Install Python runtime dependencies (FastAPI + Uvicorn + NumPy + Pillow + Flask fallback)
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

# Copy backend + pre-built zero-CDN frontend/out static bundle
COPY backend /app/backend
COPY frontend/out /app/frontend/out

RUN mkdir -p /app/SUTRA_DATA_VAULT

EXPOSE 7860

WORKDIR /app/backend
CMD ["sh", "-c", "uvicorn app.api:app --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]
