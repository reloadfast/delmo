from __future__ import annotations

from pydantic import BaseModel


class SchedulerStatus(BaseModel):
    """Read-only snapshot of poll-cycle timing.

    In-memory only: `last_run_at` is null until the first cycle runs after a
    restart, and `next_run_at` is null while the scheduler is stopped. Both
    timestamps are UTC ISO-8601 strings.
    """

    last_run_at: str | None = None
    next_run_at: str | None = None
    interval_seconds: int
