"""Strict CSV template, bounded streaming upload, validation persistence, errors, and retry."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Any

import pandas as pd
from churnbrief_ml.cleaning import clean_dataframe
from churnbrief_ml.schema import (
    ALL_COLUMNS,
    OPTIONAL_COLUMNS,
    REQUIRED_COLUMNS,
    CSVParseError,
    parse_csv_bytes,
)
from churnbrief_ml.validation import validate_csv_bytes, validate_dataframe
from fastapi import UploadFile
from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.core.config import Settings
from app.core.csv_utils import render_csv_rows
from app.core.errors import AppError, ErrorCode
from app.ml_runtime.loader import LoadedModelBundle
from app.modules.auth.models import User
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.batches.schemas import (
    BatchErrorReportResponse,
    BatchPreviewResponse,
    BatchUploadResponse,
    DuplicateBatchMatch,
    ValidationErrorItemSchema,
)
from app.modules.customers.models import Customer
from app.workers.dispatcher import enqueue_batch_scoring

logger = logging.getLogger(__name__)

_STREAM_CHUNK_BYTES = 65_536
_BULK_INSERT_CHUNK = 2_000
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")

_TEMPLATE_SYNTHETIC_ROWS: tuple[tuple[str, ...], ...] = (
    (
        "SYNTH-0001",
        "Female",
        "0",
        "Yes",
        "No",
        "3",
        "Yes",
        "No",
        "Fiber optic",
        "No",
        "No",
        "No",
        "No",
        "Yes",
        "Yes",
        "Month-to-month",
        "Yes",
        "Electronic check",
        "94.40",
        "283.20",
    ),
    (
        "SYNTH-0002",
        "Male",
        "0",
        "Yes",
        "Yes",
        "48",
        "Yes",
        "Yes",
        "DSL",
        "Yes",
        "Yes",
        "Yes",
        "Yes",
        "No",
        "No",
        "Two year",
        "No",
        "Bank transfer (automatic)",
        "68.50",
        "3288.00",
    ),
)


def build_template_csv() -> str:
    """Return the strict CSV template header and two valid synthetic example rows."""
    return render_csv_rows(REQUIRED_COLUMNS, _TEMPLATE_SYNTHETIC_ROWS)


def sanitize_upload_filename(raw_filename: str | None) -> str:
    """Extract a safe .csv basename without directory traversal or control characters."""
    normalized = (raw_filename or "").replace("\\", "/").strip()
    basename = PurePosixPath(normalized).name if normalized else ""
    basename = _CONTROL_CHARS_RE.sub("", basename).strip()
    if (
        not basename
        or basename.startswith(".")
        or not basename.lower().endswith(".csv")
        or len(basename) <= 4
    ):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="Uploaded file must have a valid .csv filename",
        )
    if len(basename) > 255:
        stem = basename[:-4][:251]
        basename = f"{stem}.csv"
    return basename


async def read_bounded_upload(
    upload: UploadFile,
    *,
    max_upload_mb: int,
) -> tuple[bytes, str]:
    """Stream an UploadFile into memory up to max_upload_mb while computing SHA-256."""
    max_bytes = max_upload_mb * 1024 * 1024
    digest = hashlib.sha256()
    chunks: list[bytes] = []
    total_read = 0

    try:
        while True:
            chunk = await upload.read(_STREAM_CHUNK_BYTES)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > max_bytes:
                raise AppError(
                    status_code=413,
                    code=ErrorCode.VALIDATION_ERROR,
                    message=f"Uploaded file exceeds maximum allowed size of {max_upload_mb} MB",
                    details={"max_upload_mb": max_upload_mb},
                )
            digest.update(chunk)
            chunks.append(chunk)
    finally:
        await upload.close()

    return b"".join(chunks), digest.hexdigest()


def dataframe_to_customer_dicts(
    cleaned: pd.DataFrame,
    *,
    batch_id: uuid.UUID,
) -> list[dict[str, Any]]:
    """Convert a cleaned Telco DataFrame into DB-ready Customer mapping dictionaries."""
    has_churn = "Churn" in cleaned.columns
    rows: list[dict[str, Any]] = []
    for row in cleaned.itertuples(index=False):
        rows.append(
            {
                "batch_id": batch_id,
                "external_id": str(row.customerID),
                "gender": str(row.gender),
                "senior_citizen": int(row.SeniorCitizen),
                "partner": str(row.Partner),
                "dependents": str(row.Dependents),
                "tenure": int(row.tenure),
                "phone_service": str(row.PhoneService),
                "multiple_lines": str(row.MultipleLines),
                "internet_service": str(row.InternetService),
                "online_security": str(row.OnlineSecurity),
                "online_backup": str(row.OnlineBackup),
                "device_protection": str(row.DeviceProtection),
                "tech_support": str(row.TechSupport),
                "streaming_tv": str(row.StreamingTV),
                "streaming_movies": str(row.StreamingMovies),
                "contract": str(row.Contract),
                "paperless_billing": str(row.PaperlessBilling),
                "payment_method": str(row.PaymentMethod),
                "monthly_charges": Decimal(f"{float(row.MonthlyCharges):.2f}"),
                "total_charges": Decimal(f"{float(row.TotalCharges):.2f}"),
                "churn_label": bool(int(row.Churn)) if has_churn else None,
            }
        )
    return rows


def _resolve_active_model_version(
    db: Session,
    *,
    bundle: LoadedModelBundle,
) -> ModelVersion:
    mv = db.execute(
        select(ModelVersion).where(ModelVersion.is_current.is_(True))
    ).scalar_one_or_none()
    if mv is None or mv.version != bundle.version:
        raise AppError(
            status_code=503,
            code=ErrorCode.MODEL_UNAVAILABLE,
            message="Active database model version disagrees with loaded runtime bundle",
            details={
                "loaded_version": bundle.version,
                "db_current_version": mv.version if mv is not None else None,
            },
        )
    return mv


def _persist_validation_failed_batch(
    db: Session,
    *,
    filename: str,
    file_sha256: str,
    user: User,
    row_count: int,
    total_errors: int,
    error_report: list[dict[str, Any]],
) -> UploadBatch:
    batch = UploadBatch(
        filename=filename,
        file_sha256=file_sha256,
        uploaded_by=user.id,
        status="validation_failed",
        row_count=row_count if row_count > 0 else None,
        error_count=total_errors,
        error_report=error_report,
        model_version_id=None,
        error_code=ErrorCode.VALIDATION_ERROR.value,
        error_message="Uploaded CSV failed strict schema or field validation",
    )
    db.add(batch)
    db.flush()
    write_audit_log(
        db,
        user_id=user.id,
        action="batch.upload_validation_failed",
        entity_type="upload_batch",
        entity_id=str(batch.id),
        payload={
            "filename": filename,
            "file_sha256": file_sha256[:16],
            "error_count": total_errors,
        },
    )
    db.commit()
    db.refresh(batch)
    logger.info(
        "Batch upload validation failed batch_id=%s error_count=%s sha256_prefix=%s",
        batch.id,
        total_errors,
        file_sha256[:12],
    )
    return batch


def _to_upload_response(
    batch: UploadBatch,
    *,
    model_version_str: str | None,
    dispatched: bool,
    notice: str | None,
) -> BatchUploadResponse:
    return BatchUploadResponse(
        id=batch.id,
        batch_id=batch.id,
        filename=batch.filename,
        status=batch.status,
        row_count=batch.row_count,
        scored_count=0,
        error_count=batch.error_count,
        model_version_id=batch.model_version_id,
        model_version=model_version_str,
        scoring_attempt=batch.scoring_attempt,
        error_code=batch.error_code,
        error_message=batch.error_message,
        created_at=batch.created_at,
        started_at=batch.started_at,
        completed_at=batch.completed_at,
        dispatched=dispatched,
        notice=notice,
    )


def _normalize_col_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.strip().lower())


def _suggest_column_mapping(source_columns: list[str]) -> dict[str, str]:
    """Auto-match source CSV headers to canonical Telco schema columns."""
    mapping: dict[str, str] = {}
    used_sources: set[str] = set()
    source_set = set(source_columns)

    # 1. Exact matches first
    for target in ALL_COLUMNS:
        if target in source_set:
            mapping[target] = target
            used_sources.add(target)

    # 2. Normalized case/punctuation-insensitive matches
    norm_to_source: dict[str, str] = {}
    for src in source_columns:
        if src in used_sources:
            continue
        key = _normalize_col_key(src)
        if key and key not in norm_to_source:
            norm_to_source[key] = src

    for target in ALL_COLUMNS:
        if target in mapping:
            continue
        matched = norm_to_source.get(_normalize_col_key(target))
        if matched is not None and matched not in used_sources:
            mapping[target] = matched
            used_sources.add(matched)

    return mapping


def _parse_column_mapping_json(raw_mapping: str | None) -> dict[str, str] | None:
    if raw_mapping is None or not raw_mapping.strip():
        return None
    try:
        parsed = json.loads(raw_mapping)
    except json.JSONDecodeError as exc:
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="column_mapping must be valid JSON mapping target columns to source headers",
        ) from exc
    if not isinstance(parsed, dict):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="column_mapping must be a JSON object",
        )
    allowed_targets = set(ALL_COLUMNS)
    cleaned: dict[str, str] = {}
    for target, source in parsed.items():
        if not isinstance(target, str) or target not in allowed_targets:
            raise AppError(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message=f"Unsupported target column in column_mapping: {target!r}",
            )
        if source is None:
            continue
        if not isinstance(source, str):
            raise AppError(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message=f"Mapped source column for {target!r} must be a string",
            )
        src_clean = source.strip()
        if src_clean:
            cleaned[target] = src_clean
    return cleaned


def _apply_column_mapping(
    raw_df: pd.DataFrame,
    mapping: dict[str, str],
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Build a canonical-column DataFrame using mapping {target_col: source_col}."""
    source_cols = list(raw_df.columns)
    source_set = set(source_cols)
    used_sources: set[str] = set()
    mapped_data: dict[str, pd.Series] = {}

    for target in ALL_COLUMNS:
        src = mapping.get(target)
        if src is None:
            continue
        if src not in source_set:
            raise AppError(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message=f"Mapped source column {src!r} for {target!r} was not found in CSV header",
            )
        if src in used_sources:
            raise AppError(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message=f"Source column {src!r} cannot be mapped to multiple target columns",
            )
        mapped_data[target] = raw_df[src]
        used_sources.add(src)

    remapped_df = pd.DataFrame(mapped_data, index=raw_df.index, dtype=object)
    unmapped_required = [col for col in REQUIRED_COLUMNS if col not in mapped_data]
    ignored_sources = [col for col in source_cols if col not in used_sources]
    return remapped_df, unmapped_required, ignored_sources


async def preview_batch_upload(
    db: Session,
    *,
    upload: UploadFile,
    settings: Settings,
    column_mapping_raw: str | None = None,
) -> BatchPreviewResponse:
    """Preview column mapping, duplicate checksums, and strict validation without DB writes."""
    safe_filename = sanitize_upload_filename(upload.filename)
    explicit_mapping = _parse_column_mapping_json(column_mapping_raw)
    raw_bytes, file_sha = await read_bounded_upload(
        upload,
        max_upload_mb=settings.max_upload_mb,
    )

    dup_rows = list(
        db.execute(
            select(UploadBatch)
            .where(UploadBatch.file_sha256 == file_sha)
            .order_by(UploadBatch.created_at.desc())
            .limit(5)
        )
        .scalars()
        .all()
    )
    duplicate_batches = [
        DuplicateBatchMatch(
            batch_id=b.id,
            filename=b.filename,
            status=b.status,
            row_count=b.row_count,
            created_at=b.created_at,
        )
        for b in dup_rows
    ]

    try:
        raw_df = parse_csv_bytes(raw_bytes, max_rows=settings.max_upload_rows)
    except CSVParseError as exc:
        return BatchPreviewResponse(
            filename=safe_filename,
            file_sha256=file_sha,
            row_count=0,
            is_exact_duplicate=len(duplicate_batches) > 0,
            duplicate_batches=duplicate_batches,
            source_columns=[],
            required_columns=list(REQUIRED_COLUMNS),
            optional_columns=list(OPTIONAL_COLUMNS),
            suggested_mapping={},
            applied_mapping={},
            unmapped_required_columns=list(REQUIRED_COLUMNS),
            ignored_source_columns=[],
            is_valid=False,
            total_errors=1,
            errors=[
                ValidationErrorItemSchema(
                    row=exc.row,
                    column=exc.column,
                    message=exc.message,
                )
            ],
            sample_rows=[],
        )

    source_columns = [str(c) for c in raw_df.columns]
    suggested_mapping = _suggest_column_mapping(source_columns)
    applied_mapping = explicit_mapping if explicit_mapping is not None else suggested_mapping
    remapped_df, unmapped_required, ignored_sources = _apply_column_mapping(
        raw_df, applied_mapping
    )
    validation = validate_dataframe(remapped_df)

    sample_rows: list[dict[str, str]] = []
    for _, row in remapped_df.head(5).iterrows():
        sample_rows.append({str(col): str(row[col]) for col in remapped_df.columns})

    return BatchPreviewResponse(
        filename=safe_filename,
        file_sha256=file_sha,
        row_count=len(raw_df),
        is_exact_duplicate=len(duplicate_batches) > 0,
        duplicate_batches=duplicate_batches,
        source_columns=source_columns,
        required_columns=list(REQUIRED_COLUMNS),
        optional_columns=list(OPTIONAL_COLUMNS),
        suggested_mapping=suggested_mapping,
        applied_mapping=applied_mapping,
        unmapped_required_columns=unmapped_required,
        ignored_source_columns=ignored_sources,
        is_valid=validation.is_valid,
        total_errors=validation.total_errors,
        errors=[
            ValidationErrorItemSchema(
                row=err.row,
                column=err.column,
                message=err.message,
            )
            for err in validation.errors
        ],
        sample_rows=sample_rows,
    )


async def create_batch_from_upload(
    db: Session,
    *,
    upload: UploadFile,
    user: User,
    bundle: LoadedModelBundle,
    settings: Settings,
    column_mapping_raw: str | None = None,
) -> BatchUploadResponse:
    """Validate bounded CSV upload, persist batch + customers in one TX, and dispatch scoring."""
    safe_filename = sanitize_upload_filename(upload.filename)
    explicit_mapping = _parse_column_mapping_json(column_mapping_raw)
    current_mv = _resolve_active_model_version(db, bundle=bundle)

    raw_bytes, file_sha = await read_bounded_upload(
        upload,
        max_upload_mb=settings.max_upload_mb,
    )

    if explicit_mapping is None:
        validation = validate_csv_bytes(raw_bytes, max_rows=settings.max_upload_rows)
        remapped_df: pd.DataFrame | None = None
    else:
        try:
            raw_df = parse_csv_bytes(raw_bytes, max_rows=settings.max_upload_rows)
        except CSVParseError as exc:
            error_dicts = [{"row": exc.row, "column": exc.column, "message": exc.message}]
            failed_batch = _persist_validation_failed_batch(
                db,
                filename=safe_filename,
                file_sha256=file_sha,
                user=user,
                row_count=0,
                total_errors=1,
                error_report=error_dicts,
            )
            raise AppError(
                status_code=422,
                code=ErrorCode.VALIDATION_ERROR,
                message="Uploaded CSV failed strict validation",
                details={
                    "batch_id": str(failed_batch.id),
                    "row_count": 0,
                    "error_count": 1,
                    "errors": error_dicts,
                },
            ) from exc
        remapped_df, _, _ = _apply_column_mapping(raw_df, explicit_mapping)
        validation = validate_dataframe(remapped_df)

    if not validation.is_valid:
        error_dicts = [err.to_dict() for err in validation.errors]
        failed_batch = _persist_validation_failed_batch(
            db,
            filename=safe_filename,
            file_sha256=file_sha,
            user=user,
            row_count=validation.row_count,
            total_errors=validation.total_errors,
            error_report=error_dicts,
        )
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="Uploaded CSV failed strict validation",
            details={
                "batch_id": str(failed_batch.id),
                "row_count": validation.row_count,
                "error_count": validation.total_errors,
                "errors": error_dicts,
            },
        )

    cleaned = clean_dataframe(
        remapped_df
        if remapped_df is not None
        else parse_csv_bytes(raw_bytes, max_rows=settings.max_upload_rows)
    )
    row_count = len(cleaned)
    model_version_str = current_mv.version
    model_version_id = current_mv.id

    # Commit queued batch and validated customers atomically BEFORE broker dispatch.
    batch = UploadBatch(
        filename=safe_filename,
        file_sha256=file_sha,
        uploaded_by=user.id,
        status="queued",
        row_count=row_count,
        error_count=0,
        model_version_id=model_version_id,
    )
    db.add(batch)
    db.flush()

    customer_dicts = dataframe_to_customer_dicts(cleaned, batch_id=batch.id)
    for start in range(0, len(customer_dicts), _BULK_INSERT_CHUNK):
        db.execute(insert(Customer), customer_dicts[start : start + _BULK_INSERT_CHUNK])

    write_audit_log(
        db,
        user_id=user.id,
        action="batch.upload",
        entity_type="upload_batch",
        entity_id=str(batch.id),
        payload={
            "filename": safe_filename,
            "file_sha256": file_sha[:16],
            "row_count": row_count,
            "model_version": model_version_str,
        },
    )
    db.commit()
    db.refresh(batch)
    logger.info(
        "Batch queued batch_id=%s row_count=%s model_version=%s",
        batch.id,
        row_count,
        model_version_str,
    )

    dispatch = enqueue_batch_scoring(
        batch.id,
        settings=settings,
        model_version=model_version_str,
    )
    if dispatch.dispatched and dispatch.task_id:
        batch.celery_task_id = dispatch.task_id
        db.commit()
        db.refresh(batch)

    return _to_upload_response(
        batch,
        model_version_str=model_version_str,
        dispatched=dispatch.dispatched,
        notice=dispatch.notice,
    )


def get_batch_errors(db: Session, *, batch_id: uuid.UUID) -> BatchErrorReportResponse:
    """Return bounded validation error report for one uploaded batch."""
    batch = db.get(UploadBatch, batch_id)
    if batch is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Batch not found")

    raw_items = batch.error_report if isinstance(batch.error_report, list) else []
    errors = [
        ValidationErrorItemSchema(
            row=item.get("row") if isinstance(item, dict) else None,
            column=str(item.get("column", "__file__")) if isinstance(item, dict) else "__file__",
            message=str(item.get("message", "")) if isinstance(item, dict) else str(item),
        )
        for item in raw_items
    ]
    return BatchErrorReportResponse(
        batch_id=batch.id,
        filename=batch.filename,
        status=batch.status,
        error_count=batch.error_count,
        errors=errors,
    )


def render_batch_errors_csv(report: BatchErrorReportResponse) -> str:
    """Serialize bounded validation errors as formula-escaped CSV."""
    rows = [
        ["" if err.row is None else str(err.row), err.column, err.message]
        for err in report.errors
    ]
    return render_csv_rows(["row", "column", "message"], rows)


def retry_failed_batch(
    db: Session,
    *,
    batch_id: uuid.UUID,
    user: User,
    bundle: LoadedModelBundle,
    settings: Settings,
) -> BatchUploadResponse:
    """Re-queue a failed batch under its original pinned model version without rescoring others."""
    batch = db.execute(
        select(UploadBatch).where(UploadBatch.id == batch_id).with_for_update()
    ).scalar_one_or_none()
    if batch is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Batch not found")

    if batch.status != "failed":
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message=f"Only failed batches can be retried (current status: {batch.status!r})",
        )

    if batch.model_version_id is None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Batch has no pinned model version",
        )

    pinned_mv = db.get(ModelVersion, batch.model_version_id)
    if pinned_mv is None or pinned_mv.version != bundle.version:
        pinned_ver = pinned_mv.version if pinned_mv is not None else None
        raise AppError(
            status_code=409,
            code=ErrorCode.MODEL_VERSION_MISMATCH,
            message=(
                f"Batch pinned model version {pinned_ver!r} differs from loaded "
                f"model version {bundle.version!r}"
            ),
            details={"pinned_version": pinned_ver, "loaded_version": bundle.version},
        )

    batch.status = "queued"
    batch.error_code = None
    batch.error_message = None
    batch.started_at = None
    batch.lease_expires_at = None
    batch.completed_at = None
    batch.celery_task_id = None

    write_audit_log(
        db,
        user_id=user.id,
        action="batch.retry",
        entity_type="upload_batch",
        entity_id=str(batch.id),
        payload={
            "model_version": pinned_mv.version,
            "previous_attempt": batch.scoring_attempt,
        },
    )
    db.commit()
    db.refresh(batch)
    logger.info(
        "Failed batch re-queued batch_id=%s model_version=%s attempt=%s",
        batch.id,
        pinned_mv.version,
        batch.scoring_attempt,
    )

    dispatch = enqueue_batch_scoring(
        batch.id,
        settings=settings,
        model_version=pinned_mv.version,
    )
    if dispatch.dispatched and dispatch.task_id:
        batch.celery_task_id = dispatch.task_id
        db.commit()
        db.refresh(batch)

    return _to_upload_response(
        batch,
        model_version_str=pinned_mv.version,
        dispatched=dispatch.dispatched,
        notice=dispatch.notice,
    )
