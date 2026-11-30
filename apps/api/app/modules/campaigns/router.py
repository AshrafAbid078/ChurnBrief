"""HTTP routers for action catalog (/actions) and campaigns (/campaigns)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_db_session, get_request_settings, require_role
from app.modules.auth.models import User, UserRole
from app.modules.campaigns.outcomes import (
    export_campaign_outcomes_csv,
    initialize_campaign_outcomes,
    list_campaign_outcomes,
    update_campaign_outcome,
)
from app.modules.campaigns.schemas import (
    ActionCatalogCreateRequest,
    ActionCatalogItemResponse,
    ActionCatalogListResponse,
    CampaignApproveRequest,
    CampaignAssignmentPage,
    CampaignComparisonResponse,
    CampaignDetailResponse,
    CampaignDuplicateRequest,
    CampaignListResponse,
    CampaignOutcomeInitializeRequest,
    CampaignOutcomeItemResponse,
    CampaignOutcomeListResponse,
    CampaignOutcomeSummaryResponse,
    CampaignOutcomeUpdateRequest,
    CampaignReturnRequest,
    CampaignStatus,
    CampaignWriteRequest,
    OutcomeCohort,
    OutcomeFilterStatus,
)
from app.modules.campaigns.service import (
    approve_campaign,
    archive_campaign,
    compare_campaigns,
    create_campaign,
    create_catalog_action,
    duplicate_campaign,
    export_campaign_csv,
    export_campaign_pdf_report,
    get_campaign_detail,
    list_campaign_assignments,
    list_campaigns,
    list_catalog_actions,
    request_campaign_preview,
    return_campaign,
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


@campaigns_router.get("/compare", response_model=CampaignComparisonResponse)
def get_campaign_comparison(
    left_id: Annotated[uuid.UUID, Query()],
    right_id: Annotated[uuid.UUID, Query()],
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignComparisonResponse:
    """Compare two campaigns side by side on the same batch and pinned model version."""
    return compare_campaigns(db, left_id=left_id, right_id=right_id)


@campaigns_router.get("/{campaign_id}", response_model=CampaignDetailResponse)
def get_campaign(
    campaign_id: uuid.UUID,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    include_assignments: Annotated[bool, Query()] = True,
) -> CampaignDetailResponse:
    """Return full campaign assumptions, actions, preview totals, and frozen assignments."""
    return get_campaign_detail(
        db, campaign_id=campaign_id, include_assignments=include_assignments
    )


@campaigns_router.get("/{campaign_id}/assignments", response_model=CampaignAssignmentPage)
def get_campaign_assignments(
    campaign_id: uuid.UUID,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    selection_run_id: Annotated[uuid.UUID, Query()],
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    search: Annotated[str | None, Query(max_length=64)] = None,
    action_id: Annotated[uuid.UUID | None, Query()] = None,
) -> CampaignAssignmentPage:
    """List a bounded page of assignments tied to one frozen preview."""
    return list_campaign_assignments(
        db, campaign_id=campaign_id, selection_run_id=selection_run_id,
        page=page, page_size=page_size, search=search, action_id=action_id,
    )


@campaigns_router.post(
    "/{campaign_id}/duplicate",
    response_model=CampaignDetailResponse,
    status_code=201,
)
def post_campaign_duplicate(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
    payload: Annotated[CampaignDuplicateRequest | None, Body()] = None,
    include_assignments: Annotated[bool, Query()] = False,
) -> CampaignDetailResponse:
    """Duplicate a campaign and its snapshotted actions into a new independent draft."""
    return duplicate_campaign(
        db,
        campaign_id=campaign_id,
        user=user,
        payload=payload,
        include_assignments=include_assignments,
    )


@campaigns_router.put("/{campaign_id}", response_model=CampaignDetailResponse)
def put_campaign(
    campaign_id: uuid.UUID,
    payload: CampaignWriteRequest,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignDetailResponse:
    """Edit a draft/previewed campaign, incrementing revision and clearing preview snapshot."""
    return update_campaign(db, campaign_id=campaign_id, payload=payload, user=user)


@campaigns_router.post(
    "/{campaign_id}/preview",
    response_model=CampaignDetailResponse,
    responses={202: {"model": CampaignDetailResponse, "description": "Preview job accepted"}},
)
def post_campaign_preview(
    campaign_id: uuid.UUID,
    request: Request,
    response: Response,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
    include_assignments: Annotated[bool, Query()] = True,
) -> CampaignDetailResponse:
    """Run deterministic greedy selection and freeze preview assignments."""
    queued, detail = request_campaign_preview(
        db, campaign_id=campaign_id, user=user,
        settings=get_request_settings(request), include_assignments=include_assignments,
    )
    if queued:
        response.status_code = 202
    return detail


@campaigns_router.post("/{campaign_id}/approve", response_model=CampaignDetailResponse)
def post_campaign_approve(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(require_role(UserRole.MANAGER))],
    db: Annotated[Session, Depends(get_db_session)],
    payload: Annotated[CampaignApproveRequest | None, Body()] = None,
    include_assignments: Annotated[bool, Query()] = True,
) -> CampaignDetailResponse:
    """Atomically approve a previewed campaign under row lock (manager only)."""
    return approve_campaign(
        db, campaign_id=campaign_id, user=user, payload=payload,
        include_assignments=include_assignments,
    )


@campaigns_router.post("/{campaign_id}/return", response_model=CampaignDetailResponse)
def post_campaign_return(
    campaign_id: uuid.UUID,
    payload: CampaignReturnRequest,
    user: Annotated[User, Depends(require_role(UserRole.MANAGER))],
    db: Annotated[Session, Depends(get_db_session)],
    include_assignments: Annotated[bool, Query()] = False,
) -> CampaignDetailResponse:
    """Return a previewed campaign with a comment for analyst revision (manager only)."""
    return return_campaign(
        db,
        campaign_id=campaign_id,
        user=user,
        payload=payload,
        include_assignments=include_assignments,
    )


@campaigns_router.post("/{campaign_id}/archive", response_model=CampaignDetailResponse)
def post_campaign_archive(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    include_assignments: Annotated[bool, Query()] = True,
) -> CampaignDetailResponse:
    """Archive an approved campaign (analyst or manager)."""
    return archive_campaign(
        db, campaign_id=campaign_id, user=user, include_assignments=include_assignments
    )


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


@campaigns_router.get(
    "/{campaign_id}/report.pdf",
    responses={200: {"content": {"application/pdf": {}}}},
)
def get_campaign_pdf_report(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Download a one-page PDF summary report generated from the approved snapshot."""
    filename, pdf_bytes = export_campaign_pdf_report(db, campaign_id=campaign_id, user=user)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@campaigns_router.post(
    "/{campaign_id}/outcomes/initialize",
    response_model=CampaignOutcomeSummaryResponse,
    status_code=201,
)
def post_campaign_outcomes_initialize(
    campaign_id: uuid.UUID,
    payload: CampaignOutcomeInitializeRequest,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignOutcomeSummaryResponse:
    """Initialize pilot outcome tracking with a seeded randomized holdout group."""
    return initialize_campaign_outcomes(
        db, campaign_id=campaign_id, payload=payload, user=user
    )


@campaigns_router.get(
    "/{campaign_id}/outcomes",
    response_model=CampaignOutcomeListResponse,
)
def get_campaign_outcomes(
    campaign_id: uuid.UUID,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
    cohort: Annotated[OutcomeCohort | None, Query()] = None,
    status: Annotated[OutcomeFilterStatus | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=64)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> CampaignOutcomeListResponse:
    """List pilot outcome tracking rows and treatment/holdout summary for a campaign."""
    return list_campaign_outcomes(
        db,
        campaign_id=campaign_id,
        cohort=cohort,
        status=status,
        search=search,
        page=page,
        page_size=page_size,
    )


@campaigns_router.patch(
    "/{campaign_id}/outcomes/{outcome_id}",
    response_model=CampaignOutcomeItemResponse,
)
def patch_campaign_outcome(
    campaign_id: uuid.UUID,
    outcome_id: uuid.UUID,
    payload: CampaignOutcomeUpdateRequest,
    user: Annotated[User, Depends(require_role(UserRole.ANALYST))],
    db: Annotated[Session, Depends(get_db_session)],
) -> CampaignOutcomeItemResponse:
    """Record outreach, acceptance, or follow-up churn outcome for a tracked customer."""
    return update_campaign_outcome(
        db,
        campaign_id=campaign_id,
        outcome_id=outcome_id,
        payload=payload,
        user=user,
    )


@campaigns_router.get(
    "/{campaign_id}/outcomes/export",
    responses={200: {"content": {"text/csv": {}}}},
)
def get_campaign_outcomes_export(
    campaign_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db_session)],
) -> Response:
    """Export formula-escaped pilot outcome tracking CSV."""
    filename, content = export_campaign_outcomes_csv(db, campaign_id=campaign_id, user=user)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
