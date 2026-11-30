"""Resilient idempotent Celery batch scoring task with fenced leases and chunked upserts."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import init_db
from app.core.errors import ErrorCode
from app.ml_runtime.loader import ModelRuntimeError, ModelVersionMismatchError
from app.modules.batches.models import ModelVersion
from app.modules.customers.models import Customer
from app.modules.scoring.service import count_batch_predictions, score_batch_chunk
from app.workers.celery_app import celery_app, get_worker_bundle
from app.workers.dispatcher import PREVIEW_CAMPAIGN_TASK_NAME, SCORE_BATCH_TASK_NAME

logger = logging.getLogger("churnbrief.workers.tasks")

CHUNK_SIZE = 1000
LEASE_SECONDS = 300


class StaleClaimError(RuntimeError):
    """Raised when another worker reclaimed the batch or bumped the fencing attempt."""


@dataclass(frozen=True, slots=True)
class ClaimedBatch:
    """Fenced lease claim returned by atomic claim_batch_for_scoring."""

    id: uuid.UUID
    scoring_attempt: int
    model_version_id: uuid.UUID
    row_count: int


@dataclass(frozen=True, slots=True)
class ScoreBatchResult:
    """Structured outcome returned by execute_score_batch."""

    batch_id: uuid.UUID
    claimed: bool
    status: str
    scored_count: int
    scoring_attempt: int | None
    error_code: str | None = None


def claim_batch_for_scoring(
    db: Session,
    *,
    batch_id: uuid.UUID,
    lease_seconds: int = LEASE_SECONDS,
) -> ClaimedBatch | None:
    """Atomically claim a queued batch using SQL compare-and-swap + fencing attempt increment."""
    row = db.execute(
        text(
            """
            UPDATE upload_batches
            SET status = 'scoring',
                scoring_attempt = scoring_attempt + 1,
                started_at = now(),
                lease_expires_at = now() + (:lease_seconds * interval '1 second'),
                error_code = NULL,
                error_message = NULL
            WHERE id = :batch_id
              AND status = 'queued'
              AND model_version_id IS NOT NULL
            RETURNING id, scoring_attempt, model_version_id, row_count
            """
        ),
        {"batch_id": batch_id, "lease_seconds": lease_seconds},
    ).one_or_none()
    if row is None:
        return None
    return ClaimedBatch(
        id=row.id,
        scoring_attempt=int(row.scoring_attempt),
        model_version_id=row.model_version_id,
        row_count=int(row.row_count),
    )


def renew_scoring_lease(
    db: Session,
    *,
    batch_id: uuid.UUID,
    scoring_attempt: int,
    lease_seconds: int = LEASE_SECONDS,
) -> bool:
    """Verify active fenced ownership and renew lease inside the chunk transaction."""
    row = db.execute(
        text(
            """
            UPDATE upload_batches
            SET lease_expires_at = now() + (:lease_seconds * interval '1 second')
            WHERE id = :batch_id
              AND status = 'scoring'
              AND scoring_attempt = :scoring_attempt
            RETURNING id
            """
        ),
        {
            "batch_id": batch_id,
            "scoring_attempt": scoring_attempt,
            "lease_seconds": lease_seconds,
        },
    ).one_or_none()
    return row is not None


def _fail_fenced_batch(
    db: Session,
    *,
    batch_id: uuid.UUID,
    scoring_attempt: int,
    error_code: str,
    error_message: str,
) -> bool:
    row = db.execute(
        text(
            """
            UPDATE upload_batches
            SET status = 'failed',
                error_code = :error_code,
                error_message = :error_message,
                lease_expires_at = NULL
            WHERE id = :batch_id
              AND status = 'scoring'
              AND scoring_attempt = :scoring_attempt
            RETURNING id
            """
        ),
        {
            "batch_id": batch_id,
            "scoring_attempt": scoring_attempt,
            "error_code": error_code,
            "error_message": error_message[:500],
        },
    ).one_or_none()
    return row is not None


def _complete_fenced_batch(
    db: Session,
    *,
    batch_id: uuid.UUID,
    scoring_attempt: int,
) -> bool:
    row = db.execute(
        text(
            """
            UPDATE upload_batches
            SET status = 'completed',
                completed_at = :completed_at,
                lease_expires_at = NULL,
                error_code = NULL,
                error_message = NULL
            WHERE id = :batch_id
              AND status = 'scoring'
              AND scoring_attempt = :scoring_attempt
            RETURNING id
            """
        ),
        {
            "batch_id": batch_id,
            "scoring_attempt": scoring_attempt,
            "completed_at": datetime.now(UTC),
        },
    ).one_or_none()
    return row is not None


def execute_score_batch(
    batch_id: uuid.UUID,
    *,
    settings: Settings | None = None,
    chunk_size: int = CHUNK_SIZE,
    lease_seconds: int = LEASE_SECONDS,
    on_before_chunk: Callable[[int], None] | None = None,
    job_id: str | None = None,
) -> ScoreBatchResult:
    """Claim, verify pinned model, score in 1,000-row chunks with lease fencing, and finalize."""
    cfg = settings or get_settings()
    session_factory = init_db(cfg)

    with session_factory() as db, db.begin():
        claimed = claim_batch_for_scoring(db, batch_id=batch_id, lease_seconds=lease_seconds)

    if claimed is None:
        logger.info(
            "Skipping score_batch: batch not queued or already claimed",
            extra={"batch_id": str(batch_id), "job_id": job_id},
        )
        return ScoreBatchResult(
            batch_id=batch_id,
            claimed=False,
            status="skipped",
            scored_count=0,
            scoring_attempt=None,
        )

    # Verify pinned model version matches the worker's verified bundle strictly.
    with session_factory() as db, db.begin():
        pinned_mv = db.get(ModelVersion, claimed.model_version_id)
        pinned_version = pinned_mv.version if pinned_mv is not None else None
        try:
            bundle = get_worker_bundle(cfg)
        except ModelVersionMismatchError as exc:
            _fail_fenced_batch(
                db,
                batch_id=batch_id,
                scoring_attempt=claimed.scoring_attempt,
                error_code=ErrorCode.MODEL_VERSION_MISMATCH.value,
                error_message=f"Worker bundle version mismatch ({type(exc).__name__})",
            )
            logger.warning(
                "Worker model bundle version mismatch",
                extra={
                    "batch_id": str(batch_id),
                    "model_version": pinned_version,
                    "job_id": job_id,
                },
            )
            return ScoreBatchResult(
                batch_id=batch_id,
                claimed=True,
                status="failed",
                scored_count=0,
                scoring_attempt=claimed.scoring_attempt,
                error_code=ErrorCode.MODEL_VERSION_MISMATCH.value,
            )
        except ModelRuntimeError as exc:
            _fail_fenced_batch(
                db,
                batch_id=batch_id,
                scoring_attempt=claimed.scoring_attempt,
                error_code=ErrorCode.MODEL_UNAVAILABLE.value,
                error_message=f"Worker failed to load verified model bundle ({type(exc).__name__})",
            )
            logger.error(
                "Worker model bundle unavailable",
                extra={
                    "batch_id": str(batch_id),
                    "model_version": pinned_version,
                    "job_id": job_id,
                },
            )
            return ScoreBatchResult(
                batch_id=batch_id,
                claimed=True,
                status="failed",
                scored_count=0,
                scoring_attempt=claimed.scoring_attempt,
                error_code=ErrorCode.MODEL_UNAVAILABLE.value,
            )

        if pinned_version is None or bundle.version != pinned_version:
            _fail_fenced_batch(
                db,
                batch_id=batch_id,
                scoring_attempt=claimed.scoring_attempt,
                error_code=ErrorCode.MODEL_VERSION_MISMATCH.value,
                error_message=(
                    f"Batch pinned model version {pinned_version!r} differs from worker "
                    f"loaded version {bundle.version!r}"
                ),
            )
            logger.warning(
                "Model version mismatch on batch scoring",
                extra={
                    "batch_id": str(batch_id),
                    "model_version": pinned_version,
                    "job_id": job_id,
                },
            )
            return ScoreBatchResult(
                batch_id=batch_id,
                claimed=True,
                status="failed",
                scored_count=0,
                scoring_attempt=claimed.scoring_attempt,
                error_code=ErrorCode.MODEL_VERSION_MISMATCH.value,
            )

    logger.info(
        "Claimed batch for scoring attempt=%s row_count=%s",
        claimed.scoring_attempt,
        claimed.row_count,
        extra={"batch_id": str(batch_id), "model_version": bundle.version, "job_id": job_id},
    )

    try:
        last_customer_id: uuid.UUID | None = None
        chunk_index = 0
        while True:
            with session_factory() as db:
                stmt = (
                    select(Customer)
                    .where(Customer.batch_id == batch_id)
                    .order_by(Customer.id.asc())
                    .limit(chunk_size)
                )
                if last_customer_id is not None:
                    stmt = stmt.where(Customer.id > last_customer_id)
                chunk = list(db.execute(stmt).scalars().all())
                for customer in chunk:
                    db.expunge(customer)

            if not chunk:
                break

            if on_before_chunk is not None:
                on_before_chunk(chunk_index)

            with session_factory() as db, db.begin():
                still_owner = renew_scoring_lease(
                    db,
                    batch_id=batch_id,
                    scoring_attempt=claimed.scoring_attempt,
                    lease_seconds=lease_seconds,
                )
                if not still_owner:
                    raise StaleClaimError(
                        f"Lost scoring lease fence on attempt {claimed.scoring_attempt}"
                    )
                score_batch_chunk(
                    db,
                    bundle=bundle,
                    model_version_id=claimed.model_version_id,
                    customers=chunk,
                )

            last_customer_id = chunk[-1].id
            chunk_index += 1

        with session_factory() as db, db.begin():
            scored_count = count_batch_predictions(
                db,
                batch_id=batch_id,
                model_version_id=claimed.model_version_id,
            )
            if scored_count != claimed.row_count:
                _fail_fenced_batch(
                    db,
                    batch_id=batch_id,
                    scoring_attempt=claimed.scoring_attempt,
                    error_code="SCORING_INCOMPLETE",
                    error_message=(
                        f"Expected {claimed.row_count} distinct predictions, found {scored_count}"
                    ),
                )
                return ScoreBatchResult(
                    batch_id=batch_id,
                    claimed=True,
                    status="failed",
                    scored_count=scored_count,
                    scoring_attempt=claimed.scoring_attempt,
                    error_code="SCORING_INCOMPLETE",
                )

            completed_ok = _complete_fenced_batch(
                db,
                batch_id=batch_id,
                scoring_attempt=claimed.scoring_attempt,
            )
            if not completed_ok:
                raise StaleClaimError("Lost scoring lease fence during completion")

        logger.info(
            "Batch scoring completed scored_count=%s",
            scored_count,
            extra={"batch_id": str(batch_id), "model_version": bundle.version, "job_id": job_id},
        )
        return ScoreBatchResult(
            batch_id=batch_id,
            claimed=True,
            status="completed",
            scored_count=scored_count,
            scoring_attempt=claimed.scoring_attempt,
        )

    except StaleClaimError:
        logger.warning(
            "Aborted stale scoring attempt=%s without overwriting newer claim",
            claimed.scoring_attempt,
            extra={"batch_id": str(batch_id), "model_version": bundle.version, "job_id": job_id},
        )
        return ScoreBatchResult(
            batch_id=batch_id,
            claimed=True,
            status="failed",
            scored_count=0,
            scoring_attempt=claimed.scoring_attempt,
            error_code="STALE_CLAIM",
        )

    except Exception as exc:
        safe_code = "SCORING_ERROR"
        safe_msg = f"Scoring interrupted ({type(exc).__name__})"
        with session_factory() as db, db.begin():
            _fail_fenced_batch(
                db,
                batch_id=batch_id,
                scoring_attempt=claimed.scoring_attempt,
                error_code=safe_code,
                error_message=safe_msg,
            )
        logger.error(
            "Batch scoring failed attempt=%s error_code=%s",
            claimed.scoring_attempt,
            safe_code,
            extra={"batch_id": str(batch_id), "model_version": bundle.version, "job_id": job_id},
        )
        return ScoreBatchResult(
            batch_id=batch_id,
            claimed=True,
            status="failed",
            scored_count=0,
            scoring_attempt=claimed.scoring_attempt,
            error_code=safe_code,
        )


@celery_app.task(name=SCORE_BATCH_TASK_NAME, bind=True)
def score_batch(self, batch_id: str) -> dict[str, object]:
    """Celery entrypoint wrapping execute_score_batch."""
    parsed_id = uuid.UUID(str(batch_id))
    job_id = getattr(getattr(self, "request", None), "id", None)
    result = execute_score_batch(parsed_id, job_id=str(job_id) if job_id else None)
    return {
        "batch_id": str(result.batch_id),
        "claimed": result.claimed,
        "status": result.status,
        "scored_count": result.scored_count,
        "scoring_attempt": result.scoring_attempt,
        "error_code": result.error_code,
    }


@celery_app.task(name=PREVIEW_CAMPAIGN_TASK_NAME, ignore_result=True)
def preview_campaign(campaign_id: str, job_id: str) -> None:
    """Execute a durable, attempt-fenced campaign preview."""
    from app.modules.campaigns.service import run_pending_campaign_preview

    with init_db(get_settings())() as db:
        run_pending_campaign_preview(
            db, campaign_id=uuid.UUID(campaign_id), job_id=uuid.UUID(job_id)
        )
