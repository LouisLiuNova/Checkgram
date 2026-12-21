# syntax=docker/dockerfile:1

FROM node:22-slim AS web-builder

COPY --from=oven/bun:1-slim /usr/local/bin/bun /usr/local/bin/bun

WORKDIR /web

COPY web/package.json web/bun.lock ./
RUN bun install --frozen-lockfile

COPY web ./
ENV NUXT_TELEMETRY_DISABLED=1
RUN bun run generate


FROM python:3.13-slim AS py-builder

COPY --from=ghcr.io/astral-sh/uv:0.9.24 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY checkgram ./checkgram
RUN uv sync --frozen --no-dev --no-editable


FROM python:3.13-slim

RUN groupadd --system --gid 10001 checkgram \
    && useradd --system --uid 10001 --gid 10001 --no-create-home checkgram \
    && mkdir --mode=0700 /data \
    && chown 10001:10001 /data

COPY --from=py-builder --chown=10001:10001 /app/.venv /app/.venv
COPY --from=web-builder --chown=10001:10001 /web/.output/public /app/web-dist

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER 10001:10001
WORKDIR /app

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/v1/health', timeout=3)"]

ENTRYPOINT ["checkgram"]
CMD ["web", "--host", "0.0.0.0", "--port", "8080", "--data-dir", "/data", "--static-dir", "/app/web-dist"]
