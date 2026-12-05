# syntax=docker/dockerfile:1
# V1.32 (#153) — provider-neutral container image for the secured API.
#
# Multi-stage: the builder installs the pinned dependencies once and the
# runtime image only carries the installed packages plus the source.
# The image runs the FastAPI app from src/api/app.py (the secured app
# with V1.30 auth, scopes, rate limiting and audit logging), never the
# legacy src/main.py app, which has none of those controls.
#
# Configuration comes from environment variables only (see
# src/config/runtime.py and .env.example). No secret is baked into the
# image: the entrypoint fails closed when the runtime configuration is
# invalid (python -m src.config.runtime --strict).
#
# Build:
#   docker build -t llm-data-intelligence-system:latest .
# Run (development, API key from .env):
#   docker compose up --build
#
# Note: the image is large because the project pins ML dependencies
# (torch, sentence-transformers, ...). A slim inference-only variant is
# future work, not a blocker for local and staging deployments.

FROM python:3.12-slim AS builder

WORKDIR /build

# Install the pinned dependencies into an isolated prefix that the
# runtime stage copies over. --no-cache-dir keeps the layer small.
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

# Non-root user: the process never runs as root inside the container.
RUN useradd --create-home --uid 10001 appuser

WORKDIR /app

COPY --from=builder /install /usr/local
COPY src/ ./src/
COPY docker/entrypoint.sh ./docker/entrypoint.sh

RUN chmod +x ./docker/entrypoint.sh && \
    mkdir -p /home/appuser/.cache/huggingface && \
    chown -R appuser:appuser /home/appuser /app

USER appuser

EXPOSE 8000

# The secured app exposes GET /health (src/api/health.py, wired into
# src/api/app.py in #153). The probe uses the stdlib only so the image
# needs no curl.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"

ENTRYPOINT ["./docker/entrypoint.sh"]
