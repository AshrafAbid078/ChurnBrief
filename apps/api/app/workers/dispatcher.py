"""Broker enqueue helper decoupled from worker execution (reused by P8 upload and P9)."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from celery import Celery

from app.core.config import Settings

logger = logging.getLogger(__name__)

SCORE_BATCH_TASK_NAME = "app.workers.tasks.score_batch"


@dataclass(frozen=True, slots=True)
class DispatchResult:
    """Outcome of attempting to enqueue a committed batch to the Redis broker."""

    dispatched: bool
    task_id: str | None = None
    notice: str | None = None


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
    sender = _build_sender_app(settings.redis_url)
    try:
        with sender.connection_for_write() as conn:
            conn.ensure_connection(max_retries=0)
            async_result = sender.send_task(
                SCORE_BATCH_TASK_NAME,
                args=[str(batch_id)],
                retry=False,
                connection=conn,
            )
        task_id = str(async_result.id) if async_result and async_result.id else None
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
    finally:
        sender.close()
