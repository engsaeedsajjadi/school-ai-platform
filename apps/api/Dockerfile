# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.11.32 AS uv

FROM python:3.13-slim-trixie AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.13-slim-trixie AS runtime
# Optional engines for reading photos and reading text aloud on this server (REM-007):
# `docker compose build --build-arg MEDIA_ENGINES=1 api`. Off by default, so the standard image
# and its scan do not change.
ARG MEDIA_ENGINES=""
# Security fixes released after the base image was built, and no package manager left in the
# image: the app never runs pip, and pip's own vendored libraries carried known CVEs (Trivy).
RUN apt-get update --error-on=any && apt-get -y upgrade \
 && if [ "$MEDIA_ENGINES" = "1" ]; then apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-fas tesseract-ocr-eng espeak-ng; fi \
 && rm -rf /var/lib/apt/lists/* \
 && rm -rf /usr/local/lib/python3.13/site-packages/pip* /usr/local/lib/python3.13/ensurepip \
    /usr/local/bin/pip* \
 && useradd --system --uid 10001 --home /app school
WORKDIR /app
COPY --from=build --chown=school:school /app/.venv ./.venv
COPY --chown=school:school alembic.ini ./
COPY --chown=school:school migrations ./migrations
# The worker's heartbeat lives here; it is the only path the app writes, so the root file
# system can be mounted read-only (with a tmpfs here and on /tmp).
RUN mkdir -p /app/run && chown school:school /app/run
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    SCHOOL_WORKER_HEARTBEAT_FILE=/app/run/worker-heartbeat
USER school
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/platform/health/live', timeout=2).status == 200 else 1)"]
# uvicorn with --proxy-headers and --no-access-log, SCHOOL_API_WORKERS processes (default 1);
# see `school-api serve`. FORWARDED_ALLOW_IPS must list only the reverse proxy / web tier, or
# client IPs can be spoofed.
CMD ["school-api", "serve", "--host", "0.0.0.0", "--port", "8000"]
