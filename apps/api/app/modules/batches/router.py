"""Batches HTTP router: template, CSV upload, list, detail, error report, summary, and retry."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.deps import (
    get_current_user,
    get_db_session,
    get_loaded_bundle,
    get_request_settings,
    require_role,
)
from app.ml_runtime.loader import LoadedModelBundle
from app.modules.auth.models import User, UserRole
from app.modules.batches.ingest import (
    build_template_csv,
    create_batch_from_upload,
    get_batch_errors,
    preview_batch_upload,
    render_batch_errors_csv,
    retry_failed_batch,
)
from app.modules.batches.schemas import (
    BatchErrorReportResponse,
    BatchItemResponse,
    BatchListResponse,
    BatchPreviewResponse,
    BatchSegmentsResponse,
    BatchSummaryResponse,
    BatchUploadResponse,
)
from app.modules.batches.service import (
    get_batch_detail,
    get_batch_segments,
    get_batch_summary,
    list_batches,
)

router = APIRouter(prefix="/batches", tags=["batches"])


@router.get("/template")
def download_template(
    _user: Annotated[User, Depends(get_current_user)],
) -> Response:
    """Download the strict Telco CSV template with two synthetic example rows."""
    content = build_template_csv()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="churnbrief-telco-template.csv"'
        },
    )


@router.post("/preview", response_model=BatchPreviewResponse)
async def preview_batch(
    request: Request,
    _user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
    file: Annotated[UploadFile, File(...)],
    column_mapping: Annotated[str | None, Form()] = None,
) -> BatchPreviewResponse:
    """Preview column mapping, duplicate checksums, and strict validation without creating rows."""
    settings = get_request_settings(request)
    return await preview_batch_upload(
        db,
        upload=file,
        settings=settings,
        column_mapping_raw=column_mapping,
    )


@router.post("", response_model=BatchUploadResponse, status_code=202)
async def upload_batch(
    request: Request,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
    bundle: Annotated[LoadedModelBundle, Depends(get_loaded_bundle)],
    file: Annotated[UploadFile, File(...)],
    column_mapping: Annotated[str | None, Form()] = None,
) -> BatchUploadResponse:
    """Validate an uploaded Telco CSV strictly, persist queued batch, and dispatch scoring."""
    settings = get_request_settings(request)
    return await create_batch_from_upload(
        db,
        upload=file,
        user=user,
        bundle=bundle,
        settings=settings,
        column_mapping_raw=column_mapping,
    )


@router.get("", response_model=BatchListResponse)
def batches_list(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    status: Annotated[Literal["completed"] | None, Query()] = None,
) -> BatchListResponse:
    """List uploaded batches with pagination."""
    return list_batches(db, page=page, page_size=page_size, status=status)


@router.get("/{batch_id}", response_model=BatchItemResponse)
def batch_detail(
    batch_id: uuid.UUID,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> BatchItemResponse:
    """Return status, authoritative prediction count, and pinned model version."""
    return get_batch_detail(db, batch_id=batch_id)


@router.get(
    "/{batch_id}/errors",
    response_model=BatchErrorReportResponse,
    responses={200: {"content": {"text/csv": {}}}},
)
def batch_errors(
    batch_id: uuid.UUID,
    _user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
    format: Annotated[Literal["json", "csv"], Query()] = "json",
) -> BatchErrorReportResponse | Response:
    """Return bounded validation errors in JSON or formula-escaped CSV format."""
    report = get_batch_errors(db, batch_id=batch_id)
    if format == "csv":
        return Response(
            content=render_batch_errors_csv(report),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="batch-{batch_id}-errors.csv"'
            },
        )
    return report


@router.post("/{batch_id}/retry", response_model=BatchUploadResponse, status_code=202)
def batch_retry(
    batch_id: uuid.UUID,
    request: Request,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
    bundle: Annotated[LoadedModelBundle, Depends(get_loaded_bundle)],
) -> BatchUploadResponse:
    """Re-queue a failed batch under its original pinned model version."""
    settings = get_request_settings(request)
    return retry_failed_batch(
        db,
        batch_id=batch_id,
        user=user,
        bundle=bundle,
        settings=settings,
    )


@router.get("/{batch_id}/summary", response_model=BatchSummaryResponse)
def batch_summary(
    batch_id: uuid.UUID,
    request: Request,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> BatchSummaryResponse:
    """Return SQL-aggregated dashboard KPIs, histogram, tiers, and exposure by contract."""
    settings = get_request_settings(request)
    return get_batch_summary(db, batch_id=batch_id, settings=settings)


@router.get("/{batch_id}/segments", response_model=BatchSegmentsResponse)
def batch_segments(
    batch_id: uuid.UUID,
    request: Request,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> BatchSegmentsResponse:
    """Return named customer segments with group sizes and annualized revenue exposure."""
    settings = get_request_settings(request)
    return get_batch_segments(db, batch_id=batch_id, settings=settings)
