FROM docker.io/library/node:24.19.0-alpine@sha256:2a49bdf71e9fd965a58c1703fd9ddd205b34e5782b692a72dd1d248abb0beb43 AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv
FROM forgejo.moseisley.es/wind/readingview-python@sha256:69ebe56e2a764c399514a0a6117131cb730cc4d0e71e85c08deb9af74cbb9f41 AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY backend/ ./backend/
RUN uv sync --frozen --no-dev --no-editable --compile-bytecode --python /usr/local/bin/python

FROM forgejo.moseisley.es/wind/readingview-python@sha256:69ebe56e2a764c399514a0a6117131cb730cc4d0e71e85c08deb9af74cbb9f41 AS runtime
ARG GIT_SHA=development
LABEL org.opencontainers.image.source="https://forgejo.moseisley.es/Wind/delmo" \
      org.opencontainers.image.description="Automatic torrent data mover via Deluge RPC" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.revision=$GIT_SHA
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    DELMO_DATA_DIR=/data DELMO_FRONTEND_DIR=/app/frontend/dist
RUN apk upgrade --no-cache \
    && adduser -D -H -u 99 -G users delmo \
    && mkdir -p /data && chown 99:100 /data
COPY --from=dependencies /app/.venv /app/.venv
COPY alembic ./alembic
COPY alembic.ini ./
COPY --from=frontend-builder /frontend/dist ./frontend/dist
USER 99:100
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
