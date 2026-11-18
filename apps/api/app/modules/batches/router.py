"""Batches read-only HTTP router (P6)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db_session, get_request_settings
from app.modules.auth.models import User
from app.modules.batches.schemas import BatchItemResponse, BatchListResponse, BatchSummaryResponse
from app.modules.batches.service import get_batch_detail, get_batch_summary, list_batches

router = APIRouter(prefix="/batches", tags=["batches"])


@router.get("", response_model=BatchListResponse)
def batches_list(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> BatchListResponse:
    """List uploaded batches with pagination."""
    return list_batches(db, page=page, page_size=page_size)


@router.get("/{batch_id}", response_model=BatchItemResponse)
def batch_detail(
    batch_id: uuid.UUID,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> BatchItemResponse:
    """Return status, authoritative prediction count, and pinned model version."""
    return get_batch_detail(db, batch_id=batch_id)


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
