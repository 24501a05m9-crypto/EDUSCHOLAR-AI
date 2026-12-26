import asyncio
from datetime import datetime, timedelta, timezone
import logging
from uuid import uuid4

from app.core.config import settings
from app.repositories.collection_repository import get_latest_collection_run
from app.repositories.notification_repository import (
    acquire_scheduler_lock,
    release_scheduler_lock,
)
from app.services.collection_service import (
    expire_past_deadline_scholarships,
    run_collection_for_all_active_sources,
)
from app.services.notification_service import (
    process_pending_emails,
    send_deadline_reminders,
)

logger = logging.getLogger("eduscholar.scheduler")

LOCK_NAME = "notification_scheduler_tick"
COLLECTION_LOCK_NAME = "scholarship_collection_tick"
_WORKER_ID = f"worker-{uuid4().hex[:12]}"


def _is_collection_due() -> bool:
    last_run = get_latest_collection_run()
    if last_run is None:
        return True
    started_at = last_run.get("started_at")
    if not isinstance(started_at, datetime):
        return True
    start_utc = (
        started_at.replace(tzinfo=timezone.utc)
        if started_at.tzinfo is None
        else started_at.astimezone(timezone.utc)
    )
    interval = timedelta(minutes=max(1, settings.COLLECTION_INTERVAL_MINUTES))
    return (datetime.now(timezone.utc) - start_utc) >= interval


def run_collection_scheduler_tick(*, force: bool = False) -> bool:
    """
    Execute scheduled scholarship collection + expiry archival using a dedicated
    MongoDB lease lock inside the existing single scheduler loop (no competing loops).
    """
    if not settings.COLLECTION_SCHEDULER_ENABLED and not force:
        return False
    if not force and not _is_collection_due():
        return False

    lease_seconds = 300
    if not acquire_scheduler_lock(COLLECTION_LOCK_NAME, _WORKER_ID, lease_seconds=lease_seconds):
        return False

    try:
        expiry_stats = expire_past_deadline_scholarships(actor_id="scheduler")
        run_results = run_collection_for_all_active_sources(
            trigger_type="SCHEDULED",
            actor_id=None,
        )
        logger.info(
            "Collection tick complete: sources_run=%d expiry=%s",
            len(run_results),
            expiry_stats,
        )
        return True
    except Exception:
        logger.exception("Scheduled scholarship collection tick failed.")
        return True
    finally:
        release_scheduler_lock(COLLECTION_LOCK_NAME, _WORKER_ID)


def run_scheduler_tick() -> bool:
    """
    Execute one scheduler tick if this worker acquires the MongoDB lease lock.
    Returns True if the tick executed, False if another worker holds the lock.
    """
    lease_seconds = max(30, settings.NOTIFICATION_SCHEDULER_INTERVAL_SECONDS - 5)
    if not acquire_scheduler_lock(LOCK_NAME, _WORKER_ID, lease_seconds=lease_seconds):
        return False

    try:
        reminder_stats = send_deadline_reminders()
        email_stats = process_pending_emails(limit=50)
        if reminder_stats["sent"] or email_stats["processed"]:
            logger.info(
                "Notification tick complete: reminders=%s emails=%s",
                reminder_stats,
                email_stats,
            )
        if settings.COLLECTION_SCHEDULER_ENABLED:
            run_collection_scheduler_tick()
        return True
    except Exception:
        logger.exception("Notification scheduler tick failed.")
        return True
    finally:
        release_scheduler_lock(LOCK_NAME, _WORKER_ID)


async def notification_scheduler_loop(stop_event: asyncio.Event) -> None:
    interval = max(15, settings.NOTIFICATION_SCHEDULER_INTERVAL_SECONDS)
    logger.info(
        "Unified scheduler started (interval=%ss, collection_enabled=%s).",
        interval,
        settings.COLLECTION_SCHEDULER_ENABLED,
    )
    while not stop_event.is_set():
        await asyncio.to_thread(run_scheduler_tick)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
    logger.info("Unified scheduler stopped.")
