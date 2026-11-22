#!/usr/bin/env bash
set -euo pipefail
gitleaks dir . --config .gitleaks.toml --redact --verbose --exit-code 1
uv run --frozen --extra dev bandit -r backend/app -c pyproject.toml
audit_work=$(mktemp -d)
trap 'rm -rf "$audit_work"' EXIT
# Exclude only this unpublished local application, audit every installed dependency.
uv pip freeze --exclude-editable > "$audit_work/requirements.txt"
uv run --frozen --extra dev pip-audit --strict --disable-pip --no-deps \
  --progress-spinner off --cache-dir "$audit_work/cache" -r "$audit_work/requirements.txt"
(cd frontend && npm audit --audit-level=high)
