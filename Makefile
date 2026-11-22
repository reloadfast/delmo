.PHONY: check lint type-check test install-hooks

## Run all checks that CI runs (lint + type-check + tests).
check: lint type-check test

## Lint only (fast — good for quick feedback).
lint:
	uv run --frozen --extra dev ruff check backend/ alembic/
	uv run --frozen --extra dev ruff format --check backend/ alembic/
	cd frontend && npm run lint
	cd frontend && npm run format:check

## Type-check only.
type-check:
	uv run --frozen --extra dev mypy backend/app/
	cd frontend && npm run type-check

## Full test suite.
test:
	uv run --frozen --extra dev pytest
	cd frontend && npm test

## Configure git to use the tracked hooks in .githooks/.
install-hooks:
	git config core.hooksPath .githooks
	@echo "Hooks installed — pre-push will run 'make lint type-check' before every push."
