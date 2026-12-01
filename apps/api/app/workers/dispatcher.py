"""Broker enqueue helper decoupled from worker execution (reused by P8 upload and P9)."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from threading import Lock, Thread
from urllib.error import HTTPError
from urllib.request import urlopen

from celery import Celery

from app.core.config import Settings

logger = logging.getLogger(__name__)

SCORE_BATCH_TASK_NAME = "app.workers.tasks.score_batch"
PREVIEW_CAMPAIGN_TASK_NAME = "app.workers.tasks.preview_campaign"
_worker_wake_lock = Lock()


@dataclass(frozen=True, slots=True)
class DispatchResult:
    """Outcome of attempting to enqueue a committed batch to the Redis broker."""

    dispatched: bool
    task_id: str | None = None
    notice: str | None = None


def _wake_worker(settings: Settings) -> None:
    """Start an idle hosted worker without blocking the upload or preview request."""
    url = settings.worker_wake_url
    if not url or not _worker_wake_lock.acquire(blocking=False):
        return

    def wake() -> None:
        try:
            with urlopen(f"{url.rstrip('/')}/health", timeout=120):
                pass
        except HTTPError as exc:
            logger.warning("Hosted worker wake returned status=%s", exc.code)
        except (OSError, ValueError) as exc:
            logger.warning("Hosted worker wake failed error=%s", type(exc).__name__)
        finally:
            _worker_wake_lock.release()

    try:
        Thread(target=wake, name="churnbrief-worker-wake", daemon=True).start()
    except RuntimeError:
        _worker_wake_lock.release()
        logger.warning("Could not start the hosted worker wake thread")


def _build_sender_app(redis_url: str) -> Celery:
    sender = Celery("churnbrief_dispatch", broker=redis_url)
    sender.conf.update(
        broker_connection_retry=False,
        broker_connection_retry_on_startup=False,
        broker_connection_max_retries=0,
        broker_transport_options={
            "socket_connect_timeout": 1.0,
            "socket_timeout": 1.0,
            "retry_on_timeout": False,
        },
    )
    return sender


def _send_task(settings: Settings, name: str, args: list[str]) -> str | None:
    sender = _build_sender_app(settings.redis_url)
    try:
        with sender.connection_for_write() as conn:
            conn.ensure_connection(max_retries=0)
            result = sender.send_task(name, args=args, retry=False, connection=conn)
        return str(result.id) if result and result.id else None
    finally:
        sender.close()


def enqueue_batch_scoring(
    batch_id: uuid.UUID,
    *,
    settings: Settings,
    model_version: str | None = None,
) -> DispatchResult:
    """Attempt best-effort Celery task enqueue after DB commit.

    Never raises on broker failure: batch stays queued in PostgreSQL so P9
    reconciliation can dispatch it later.
    """
    _wake_worker(settings)
    try:
        task_id = _send_task(settings, SCORE_BATCH_TASK_NAME, [str(batch_id)])
        logger.info(
            "Batch scoring task dispatched batch_id=%s model_version=%s task_id=%s",
            batch_id,
            model_version or "unknown",
            task_id,
        )
        return DispatchResult(dispatched=True, task_id=task_id, notice=None)
    except Exception as exc:
        logger.warning(
            "Broker dispatch failed; leaving batch queued batch_id=%s model_version=%s error=%s",
            batch_id,
            model_version or "unknown",
            type(exc).__name__,
        )
        return DispatchResult(
            dispatched=False,
            task_id=None,
            notice=(
                "Batch saved and queued; scoring dispatch is delayed until the "
                "background broker recovers."
            ),
        )


def enqueue_campaign_preview(
    campaign_id: uuid.UUID, job_id: uuid.UUID, *, settings: Settings
) -> bool:
    """Dispatch a persisted preview; reconciliation will retry broker failures."""
    _wake_worker(settings)
    try:
        _send_task(settings, PREVIEW_CAMPAIGN_TASK_NAME, [str(campaign_id), str(job_id)])
    except Exception as exc:
        logger.warning(
            "Campaign preview dispatch delayed campaign_id=%s job_id=%s error=%s",
            campaign_id,
            job_id,
            type(exc).__name__,
        )
        return False
    return True
