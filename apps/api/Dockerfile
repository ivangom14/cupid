# syntax=docker/dockerfile:1
FROM python:3.13-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

FROM python:3.13-slim AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --no-create-home app
# Persistent photo store: owned by the non-root user so the named volume mounted here inherits it.
RUN mkdir -p /var/lib/cupii/media && chown -R app:app /var/lib/cupii && chmod 700 /var/lib/cupii/media
ENV MEDIA_ROOT=/var/lib/cupii/media
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY alembic.ini ./
COPY migrations ./migrations
COPY --chmod=0755 entrypoint.sh ./
# Phase 15 (ADR 0036): public pages (/legal, /cuenta/eliminar, /assets) come from apps/public-web
# through the named build context `publicweb` (compose: additional_contexts; CLI:
# `docker build --build-context publicweb=apps/public-web apps/api`). Staging and production refuse
# to start if they are enabled and missing. Do NOT declare a stage named `publicweb` as a fallback:
# BuildKit then caches this COPY by the stage, not by the context content, and a later build with the
# context can reuse an empty layer (seen in the Phase 15 P23 validation).
COPY --from=publicweb . /app/public-web
ENV PUBLIC_PAGES_DIR=/app/public-web
USER app
EXPOSE 8000
ENTRYPOINT ["./entrypoint.sh"]
