#!/usr/bin/env bash
set -euo pipefail
uv sync --frozen --extra dev --python 3.12
uv run --frozen --extra dev ruff check backend/ alembic/
uv run --frozen --extra dev ruff format --check backend/ alembic/
uv run --frozen --extra dev mypy backend/app/
DELMO_DATA_DIR=$(mktemp -d)
export DELMO_DATA_DIR
trap 'rm -rf "$DELMO_DATA_DIR"' EXIT
uv run --frozen --extra dev pytest
uv run --frozen --extra dev python -c "import xml.etree.ElementTree as E; E.parse('unraid/delmo.xml')"
(
  cd frontend
  npm ci --no-audit --no-fund
  npm run lint
  npm run format:check
  npm run type-check
  npm test
  npm run build
)
shellcheck scripts/ci/*.sh
