"""
APScheduler polling job.

A single AsyncIOScheduler runs in the background. Every `polling_interval_seconds`
seconds (from the Settings store) it:
  1. Reads the polling interval and Deluge credentials from the DB.
  2. Connects to Deluge, fetches all torrents.
  3. Loads enabled rules.
  4. Evaluates rules → executes moves.
  5. Writes MoveLog entries.
  6. Disconnects.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from apscheduler.schedulers.asyncio import (  # type: ignore[import-untyped,unused-ignore]
    AsyncIOScheduler,
)
from sqlalchemy import select

from app.core.broadcast import log_broadcaster
from app.core.database import AsyncSessionLocal
from app.models.move_log import MoveLog
from app.models.rule import Rule
from app.models.setting import Setting
from app.schemas.scheduler import SchedulerStatus
from app.services.deluge import DelugeClient
from app.services.engine import execute_moves, find_matches

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None
_last_run_at: datetime | None = None

_DEFAULT_INTERVAL = 300  # seconds


async def _load_settings() -> dict[str, str]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Setting))
        return {s.key: s.value for s in result.scalars().all()}


async def _load_rules() -> list[Rule]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Rule).order_by(Rule.priority, Rule.id))
        return list(result.scalars().all())


async def _write_logs(results: list[dict[str, Any]]) -> None:
    if not results:
        return
    async with AsyncSessionLocal() as session:
        logs = [MoveLog(**entry) for entry in results]
        session.add_all(logs)
        await session.flush()
        for log in logs:
            await session.refresh(log)
        broadcast_entries: list[dict[str, Any]] = [
            {
                "id": log.id,
                "torrent_hash": log.torrent_hash,
                "torrent_name": log.torrent_name,
                "rule_id": log.rule_id,
                "rule_name": log.rule_name,
                "source_path": log.source_path,
                "destination_path": log.destination_path,
                "status": log.status,
                "error_message": log.error_message,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ]
        await session.commit()

    for entry in broadcast_entries:
        log_broadcaster.publish(entry)


async def run_poll_cycle() -> None:
    """Single poll cycle: connect → evaluate rules → move → log."""
    global _last_run_at
    _last_run_at = datetime.now(UTC)
    logger.info("Poll cycle started.")
    try:
        settings = await _load_settings()
    except asyncio.CancelledError:
        logger.info("Poll cycle cancelled (scheduler shutting down?).")
        return
    except Exception as exc:
        logger.error("Failed to load settings for poll cycle: %s", exc)
        return

    host = settings.get("deluge_host", "")
    if not host:
        logger.debug("Deluge host not configured — skipping poll cycle.")
        return

    if settings.get("rules_paused", "false") == "true":
        logger.info("Rules are paused — skipping poll cycle.")
        return

    port_str = settings.get("deluge_port", "58846")
    try:
        port = int(port_str)
    except ValueError:
        logger.warning("Invalid Deluge port %r — skipping poll cycle.", port_str)
        return

    client = DelugeClient(
        host=host,
        port=port,
        username=settings.get("deluge_username", ""),
        password=settings.get("deluge_password", ""),
    )
    cancelled = False
    try:
        await client.connect()
        torrents = await client.get_torrents()
        rules = await _load_rules()
        matches = find_matches(
            rules,
            torrents,
            pause_if_downloading=(
                settings.get("pause_if_downloading", "false") == "true"
            ),
        )
        if matches:
            logger.info("Rule engine found %d move(s) to execute.", len(matches))
        results = await execute_moves(matches, client)
        await _write_logs(results)
    except asyncio.CancelledError:
        # The job task was cancelled — normally because the scheduler is
        # shutting down (app stop/restart cancels in-flight jobs).
        # CancelledError derives from BaseException, so `except Exception`
        # never sees it, and letting it escape makes APScheduler log a full
        # ERROR traceback. Swallow it here: the cycle is ending intentionally
        # and polling resumes with the next startup.
        cancelled = True
        logger.info("Poll cycle cancelled (scheduler shutting down?).")
    except Exception as exc:
        logger.error("Poll cycle error: %s", exc)
    finally:
        # Best-effort RPC cleanup. During shutdown the loop teardown can
        # cancel this await as well (a second CancelledError); that is
        # expected and must not escape to APScheduler either.
        try:
            await client.disconnect()
        except asyncio.CancelledError:
            cancelled = True
            logger.debug("Disconnect cancelled during shutdown.")

    if not cancelled:
        logger.info("Poll cycle complete.")


def _get_interval(settings: dict[str, str] | None = None) -> int:
    if settings is None:
        return _DEFAULT_INTERVAL
    try:
        return max(10, int(settings.get("polling_interval_seconds", _DEFAULT_INTERVAL)))
    except ValueError:
        return _DEFAULT_INTERVAL


async def get_scheduler_status() -> SchedulerStatus:
    """Read-only snapshot of poll timing for the dashboard.

    `last_run_at` is in-memory only (null until the first cycle after a
    restart); `next_run_at` is null while the scheduler is stopped. Both are
    UTC ISO-8601 strings. The effective interval honours the 10-second floor
    and falls back to the default if settings cannot be read.
    """
    next_run_at: str | None = None
    if _scheduler is not None:
        job = _scheduler.get_job("poll_cycle")
        if job is not None and job.next_run_time is not None:
            next_run_at = job.next_run_time.astimezone(UTC).isoformat()

    settings: dict[str, str] | None = None
    try:
        settings = await _load_settings()
    except Exception as exc:
        logger.debug("Scheduler status: settings unreadable (%s).", exc)

    return SchedulerStatus(
        last_run_at=_last_run_at.isoformat() if _last_run_at is not None else None,
        next_run_at=next_run_at,
        interval_seconds=_get_interval(settings),
    )


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        run_poll_cycle,
        trigger="interval",
        seconds=_DEFAULT_INTERVAL,
        id="poll_cycle",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info("Scheduler started (interval=%ds).", _DEFAULT_INTERVAL)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Scheduler stopped.")


def reschedule(interval_seconds: int) -> None:
    """Update the polling interval at runtime."""
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.reschedule_job(
        "poll_cycle",
        trigger="interval",
        seconds=max(10, interval_seconds),
    )
    logger.info("Scheduler rescheduled to %ds.", interval_seconds)
