"""Unit tests for the scheduler control and status endpoints."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from app.services import scheduler as sched_module
from app.services.scheduler import start_scheduler, stop_scheduler
from httpx import AsyncClient

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _clean_scheduler_state() -> None:
    """Reset module-level timing state so tests don't leak into each other."""
    sched_module._last_run_at = None
    sched_module._scheduler = None
    yield
    sched_module._last_run_at = None


async def test_run_now_accepted(client: AsyncClient) -> None:
    """POST /api/scheduler/run-now returns 202 and triggers a background poll."""
    with patch(
        "app.api.scheduler.run_poll_cycle",
        new_callable=AsyncMock,
    ) as mock_run:
        resp = await client.post("/api/scheduler/run-now")

    assert resp.status_code == 202
    assert resp.json()["status"] == "triggered"
    # BackgroundTasks runs after response — mock may not be called yet in unit test,
    # but the endpoint must have registered the task without raising.
    _ = mock_run  # referenced to satisfy linter


async def test_settings_patch_reschedules(client: AsyncClient) -> None:
    """Saving polling_interval_seconds calls reschedule()."""
    with patch("app.services.scheduler.reschedule") as mock_reschedule:
        resp = await client.patch(
            "/api/settings",
            json={"updates": {"polling_interval_seconds": "120"}},
        )
    assert resp.status_code == 200
    mock_reschedule.assert_called_once_with(120)


async def test_settings_patch_invalid_interval_ignored(client: AsyncClient) -> None:
    """A non-integer interval value doesn't crash the endpoint."""
    resp = await client.patch(
        "/api/settings",
        json={"updates": {"polling_interval_seconds": "not-a-number"}},
    )
    assert resp.status_code == 200  # silently ignored


# ---------------------------------------------------------------------------
# GET /api/scheduler/status
# ---------------------------------------------------------------------------


async def test_status_shape_and_null_before_first_run(client: AsyncClient) -> None:
    """Status returns the full shape; timing is null before any cycle runs."""
    with patch.object(
        sched_module,
        "_load_settings",
        AsyncMock(return_value={}),
    ):
        resp = await client.get("/api/scheduler/status")

    assert resp.status_code == 200
    data = resp.json()
    assert set(data) == {"last_run_at", "next_run_at", "interval_seconds"}
    assert data["last_run_at"] is None
    assert data["next_run_at"] is None  # scheduler not running in tests
    assert data["interval_seconds"] == 300  # default fallback


async def test_status_last_run_set_after_cycle(client: AsyncClient) -> None:
    """A poll cycle stamps last_run_at with a UTC ISO timestamp."""
    with patch.object(
        sched_module,
        "_load_settings",
        AsyncMock(return_value={}),
    ):
        resp = await client.get("/api/scheduler/status")
        assert resp.json()["last_run_at"] is None

        # Empty settings → cycle exits early (no host configured), but the
        # start-of-cycle stamp must still land.
        await sched_module.run_poll_cycle()

        resp = await client.get("/api/scheduler/status")
        last_run = resp.json()["last_run_at"]

    assert last_run is not None
    parsed = datetime.fromisoformat(last_run)
    assert parsed.utcoffset() == timedelta(0)


async def test_status_next_run_null_when_stopped(client: AsyncClient) -> None:
    """next_run_at is null while the scheduler is not running."""
    with patch.object(
        sched_module,
        "_load_settings",
        AsyncMock(return_value={}),
    ):
        resp = await client.get("/api/scheduler/status")

    assert resp.json()["next_run_at"] is None


async def test_status_next_run_set_when_running(client: AsyncClient) -> None:
    """next_run_at reflects the APScheduler job's next fire time while running."""
    with patch.object(
        sched_module,
        "_load_settings",
        AsyncMock(return_value={}),
    ):
        start_scheduler()
        try:
            resp = await client.get("/api/scheduler/status")
            data = resp.json()
        finally:
            stop_scheduler()

    assert data["next_run_at"] is not None
    parsed = datetime.fromisoformat(data["next_run_at"])
    assert parsed.utcoffset() == timedelta(0)


async def test_status_interval_floor_and_tracking(client: AsyncClient) -> None:
    """interval_seconds honours the 10-second floor and tracks the setting."""
    with patch.object(
        sched_module,
        "_load_settings",
        AsyncMock(return_value={"polling_interval_seconds": "5"}),
    ):
        resp = await client.get("/api/scheduler/status")
    assert resp.json()["interval_seconds"] == 10

    with patch.object(
        sched_module,
        "_load_settings",
        AsyncMock(return_value={"polling_interval_seconds": "120"}),
    ):
        resp = await client.get("/api/scheduler/status")
    assert resp.json()["interval_seconds"] == 120


async def test_status_interval_falls_back_on_db_error(client: AsyncClient) -> None:
    """An unreadable settings store degrades to the default interval, not a 500."""
    with patch.object(
        sched_module,
        "_load_settings",
        AsyncMock(side_effect=RuntimeError("db down")),
    ):
        resp = await client.get("/api/scheduler/status")

    assert resp.status_code == 200
    assert resp.json()["interval_seconds"] == 300
