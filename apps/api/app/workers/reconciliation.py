"""Periodic and manual reconciliation for stale queued batches and expired scoring leases."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import init_db
from app.core.errors import ErrorCode
from app.modules.batches.models import ModelVersion, UploadBatch
from app.workers.celery_app import celery_app
from app.workers.dispatcher import DispatchResult, enqueue_batch_scoring

logger = logging.getLogger("churnbrief.workers.reconciliation")

STALE_QUEUED_SECONDS = 60


@dataclass(frozen=True, slots=True)
class ReconciliationReport:
    """Summary counts from one reconciliation pass."""

    expired_to_queued: int
    expired_to_failed: int
    stale_queued_found: int
    dispatched_count: int
    dispatch_failures: int
    requeued_ids: list[uuid.UUID] = field(default_factory=list)
    failed_ids: list[uuid.UUID] = field(default_factory=list)


def _dispatch_one(
    enqueue_fn: Callable[..., Any] | None,
    *,
    batch_id: uuid.UUID,
    settings: Settings,
    model_version: str | None,
) -> DispatchResult:
    if enqueue_fn is None:
        return enqueue_batch_scoring(batch_id, settings=settings, model_version=model_version)
    raw = enqueue_fn(batch_id, settings=settings, model_version=model_version)
    if isinstance(raw, DispatchResult):
        return raw
    return DispatchResult(dispatched=bool(raw), task_id=None, notice=None)


def run_reconciliation(
    db: Session,
    *,
    settings: Settings | None = None,
    stale_queued_seconds: int = STALE_QUEUED_SECONDS,
    enqueue_fn: Callable[..., Any] | None = None,
) -> ReconciliationReport:
    """Reclaim expired scoring leases (up to MAX_SCORING_ATTEMPTS) and enqueue queued batches."""
    cfg = settings or get_settings()
    now = datetime.now(UTC)
    stale_cutoff = now - timedelta(seconds=stale_queued_seconds)

    expired_to_queued = 0
    expired_to_failed = 0
    stale_queued_found = 0
    requeued_ids: list[uuid.UUID] = []
    failed_ids: list[uuid.UUID] = []
    dispatch_targets: list[tuple[uuid.UUID, str | None]] = []

    # Step 1: reclaim expired scoring leases atomically under SKIP LOCKED.
    expired_rows = list(
        db.execute(
            select(UploadBatch)
            .where(
                UploadBatch.status == "scoring",
                UploadBatch.lease_expires_at.is_not(None),
                UploadBatch.lease_expires_at < now,
            )
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )

    version_map: dict[uuid.UUID, str] = {}
    if expired_rows:
        mv_ids = {b.model_version_id for b in expired_rows if b.model_version_id is not None}
        if mv_ids:
            for mv_id, mv_ver in db.execute(
                select(ModelVersion.id, ModelVersion.version).where(ModelVersion.id.in_(mv_ids))
            ).all():
                version_map[mv_id] = mv_ver

    for batch in expired_rows:
        mv_ver = version_map.get(batch.model_version_id) if batch.model_version_id else None
        if batch.scoring_attempt >= cfg.max_scoring_attempts:
            batch.status = "failed"
            batch.error_code = ErrorCode.LEASE_EXPIRED.value
            batch.error_message = (
                f"Scoring lease expired after {batch.scoring_attempt} attempts"
            )
            batch.lease_expires_at = None
            batch.celery_task_id = None
            expired_to_failed += 1
            failed_ids.append(batch.id)
            logger.error(
                "Batch failed after reaching max scoring attempts=%s",
                batch.scoring_attempt,
                extra={
                    "batch_id": str(batch.id),
                    "model_version": mv_ver,
                },
            )
        else:
            batch.status = "queued"
            batch.lease_expires_at = None
            batch.started_at = None
            batch.celery_task_id = None
            expired_to_queued += 1
            requeued_ids.append(batch.id)
            dispatch_targets.append((batch.id, mv_ver))
            logger.warning(
                "Reclaimed expired scoring lease back to queued attempt=%s",
                batch.scoring_attempt,
                extra={"batch_id": str(batch.id), "model_version": mv_ver},
            )

    # Step 2: find queued batches older than stale_cutoff that may have missed initial dispatch.
    requeued_set = set(requeued_ids)
    stale_rows = list(
        db.execute(
            select(UploadBatch)
            .where(
                UploadBatch.status == "queued",
                UploadBatch.created_at <= stale_cutoff,
            )
            .order_by(UploadBatch.created_at.asc())
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )
    stale_mv_ids = {
        b.model_version_id
        for b in stale_rows
        if b.model_version_id is not None and b.model_version_id not in version_map
    }
    if stale_mv_ids:
        for mv_id, mv_ver in db.execute(
            select(ModelVersion.id, ModelVersion.version).where(ModelVersion.id.in_(stale_mv_ids))
        ).all():
            version_map[mv_id] = mv_ver

    for batch in stale_rows:
        if batch.id in requeued_set:
            continue
        mv_ver = version_map.get(batch.model_version_id) if batch.model_version_id else None
        stale_queued_found += 1
        dispatch_targets.append((batch.id, mv_ver))

    db.commit()

    # Step 3: publish Celery tasks after committing reclaimed DB states.
    dispatched_count = 0
    dispatch_failures = 0
    dispatched_tasks: list[tuple[uuid.UUID, str]] = []
    for batch_id, mv_ver in dispatch_targets:
        outcome = _dispatch_one(
            enqueue_fn,
            batch_id=batch_id,
            settings=cfg,
            model_version=mv_ver,
        )
        if outcome.dispatched:
            dispatched_count += 1
            if outcome.task_id:
                dispatched_tasks.append((batch_id, outcome.task_id))
        else:
            dispatch_failures += 1

    if dispatched_tasks:
        for batch_id, task_id in dispatched_tasks:
            row = db.get(UploadBatch, batch_id)
            if row is not None and row.status == "queued":
                row.celery_task_id = task_id
        db.commit()

    logger.info(
        "Reconciliation finished expired_to_queued=%s expired_to_failed=%s "
        "stale_queued=%s dispatched=%s failures=%s",
        expired_to_queued,
        expired_to_failed,
        stale_queued_found,
        dispatched_count,
        dispatch_failures,
    )
    return ReconciliationReport(
        expired_to_queued=expired_to_queued,
        expired_to_failed=expired_to_failed,
        stale_queued_found=stale_queued_found,
        dispatched_count=dispatched_count,
        dispatch_failures=dispatch_failures,
        requeued_ids=requeued_ids,
        failed_ids=failed_ids,
    )


@celery_app.task(name="app.workers.reconciliation.reconcile_batches")
def reconcile_batches() -> dict[str, int]:
    """Celery Beat periodic reconciliation task (every 60s)."""
    cfg = get_settings()
    session_factory = init_db(cfg)
    with session_factory() as db:
        report = run_reconciliation(db, settings=cfg)
    return {
        "expired_to_queued": report.expired_to_queued,
        "expired_to_failed": report.expired_to_failed,
        "stale_queued_found": report.stale_queued_found,
        "dispatched_count": report.dispatched_count,
        "dispatch_failures": report.dispatch_failures,
    }


@celery_app.task(name="app.workers.reconciliation.reconcile_campaign_previews")
def reconcile_campaign_previews() -> int:
    """Redispatch durable preview jobs with an expired lease or missing delivery."""
    from app.modules.campaigns.service import dispatch_due_campaign_previews

    cfg = get_settings()
    with init_db(cfg)() as db:
        return dispatch_due_campaign_previews(db, settings=cfg)
