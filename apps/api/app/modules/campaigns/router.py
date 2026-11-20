"""HTTP routers for action catalog (/actions) and campaigns (/campaigns)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db_session, require_role
from app.modules.auth.models import User, UserRole
from app.modules.campaigns.schemas import (
    ActionCatalogCreateRequest,
    ActionCatalogItemResponse,
    ActionCatalogListResponse,
    CampaignApproveRequest,
    CampaignDetailResponse,
    CampaignListResponse,
    CampaignStatus,
    CampaignWriteRequest,
)
from app.modules.campaigns.service import (
    approve_campaign,
    archive_campaign,
    create_campaign,
    create_catalog_action,
    export_campaign_csv,
    get_campaign_detail,
    list_campaigns,
    list_catalog_actions,
    preview_campaign,
    update_campaign,
)

actions_router = APIRouter(prefix="/actions", tags=["actions"])
campaigns_router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@actions_router.get("", response_model=ActionCatalogListResponse)
def get_actions(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> ActionCatalogListResponse:
    """List active placeholder actions from the action catalog."""
    return list_catalog_actions(db)


@actions_router.post("", response_model=ActionCatalogItemResponse, status_code=201)
def post_action(
    payload: ActionCatalogCreateRequest,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
) -> ActionCatalogItemResponse:
    """Create a new placeholder action in the catalog (analyst only)."""
    return create_catalog_action(db, payload=payload, user=user)


@campaigns_router.get("", response_model=CampaignListResponse)
def get_campaigns(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    batch_id: Annotated[uuid.UUID | None, Query()] = None,
    status: Annotated[CampaignStatus | None, Query()] = None,
) -> CampaignListResponse:
    """List retention campaigns with pagination and optional batch/status filters."""
    return list_campaigns(
        db,
        page=page,
        page_size=page_size,
        batch_id=batch_id,
        status=status,
    )


@campaigns_router.post("", response_model=CampaignDetailResponse, status_code=201)
def post_campaign(
    payload: CampaignWriteRequest,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    """Create a draft campaign with campaign-owned action snapshots (analyst only)."""
    return create_campaign(db, payload=payload, user=user)


@campaigns_router.get("/{campaign_id}", response_model=CampaignDetailResponse)
def get_campaign(
    campaign_id: uuid.UUID,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    """Return full campaign assumptions, actions, preview totals, and frozen assignments."""
    return get_campaign_detail(db, campaign_id=campaign_id)


@campaigns_router.put("/{campaign_id}", response_model=CampaignDetailResponse)
def put_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignWriteRequest,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    """Edit a draft/previewed campaign, incrementing revision and clearing preview snapshot."""
    return update_campaign(db, campaign_id=campaign_id, payload=payload, user=user)


@campaigns_router.post("/{campaign_id}/preview", response_model=CampaignDetailResponse)
def post_campaign_preview(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    """Run deterministic greedy selection and freeze preview assignments."""
    return preview_campaign(db, campaign_id=campaign_id, user=user)


@campaigns_router.post("/{campaign_id}/approve", response_model=CampaignDetailResponse)
def post_campaign_approve(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(require_role(UserRole.MANAGER))],
    db: Annotated[Session, Depends(get_db_session)],
    payload: Annotated[CampaignApproveRequest | None, Body()] = None,
) -> CampaignDetailResponse:
    """Atomically approve a previewed campaign under row lock (manager only)."""
    return approve_campaign(db, campaign_id=campaign_id, user=user, payload=payload)


@campaigns_router.post("/{campaign_id}/archive", response_model=CampaignDetailResponse)
def post_campaign_archive(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    """Archive an approved campaign (analyst or manager)."""
    return archive_campaign(db, campaign_id=campaign_id, user=user)


@campaigns_router.get(
    "/{campaign_id}/export",
    responses={200: {"content": {"text/csv": {}}}},
)
def get_campaign_export(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Export frozen approved assignments with assumptions metadata and formula escaping."""
    filename, content = export_campaign_csv(db, campaign_id=campaign_id, user=user)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
