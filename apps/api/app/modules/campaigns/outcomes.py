"""Campaign pilot outcome tracking and randomized holdout assignment service."""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.core.csv_utils import render_csv_rows
from app.core.errors import AppError, ErrorCode
from app.modules.auth.models import User
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.campaigns.models import (
    Campaign,
    CampaignAction,
    CampaignAssignment,
    CampaignOutcome,
)
from app.modules.campaigns.schemas import (
    CampaignOutcomeCohortStats,
    CampaignOutcomeInitializeRequest,
    CampaignOutcomeItemResponse,
    CampaignOutcomeListResponse,
    CampaignOutcomeSummaryResponse,
    CampaignOutcomeUpdateRequest,
)
from app.modules.customers.models import Customer

OutcomeCohort = Literal["treatment", "holdout"]
OutcomeFilterStatus = Literal["pending", "contacted", "accepted", "churned", "retained"]

_BULK_INSERT_CHUNK = 1000
_PILOT_DISCLAIMER = (
    "Pilot outcome tracking records observed outreach and follow-up results for an approved "
    "campaign. The bundled IBM Telco dataset is a static snapshot; real retention effect "
    "measurement requires actual pilot follow-up data."
)


def _compute_cohort_stats(
    rows: list[CampaignOutcome], *, followup_window: timedelta | None
) -> CampaignOutcomeCohortStats:
    assigned = len(rows)
    contacted = sum(1 for r in rows if r.contacted)
    accepted = sum(1 for r in rows if r.accepted)
    observed = [
        row
        for row in rows
        if followup_window is not None
        and row.churned is not None
        and row.followup_date is not None
        and row.created_at <= row.followup_date <= row.created_at + followup_window
    ]
    churned = sum(1 for r in observed if r.churned is True)
    retained = sum(1 for r in observed if r.churned is False)
    churn_rate = round(churned / len(observed), 4) if observed else None
    return CampaignOutcomeCohortStats(
        assigned_count=assigned,
        contacted_count=contacted,
        accepted_count=accepted,
        observed_followup_count=len(observed),
        churned_count=churned,
        retained_count=retained,
        observed_churn_rate=churn_rate,
    )


def _to_outcome_item(
    outcome: CampaignOutcome,
    external_id: str,
    action_name: str,
    model_version: str,
) -> CampaignOutcomeItemResponse:
    return CampaignOutcomeItemResponse(
        id=outcome.id,
        campaign_id=outcome.campaign_id,
        customer_id=outcome.customer_id,
        customer_external_id=external_id,
        campaign_action_id=outcome.campaign_action_id,
        action_name=action_name,
        model_version_id=outcome.model_version_id,
        model_version=model_version,
        selection_run_id=outcome.selection_run_id,
        cohort=outcome.cohort,  # type: ignore[arg-type]
        contacted=outcome.contacted,
        contacted_at=outcome.contacted_at,
        accepted=outcome.accepted,
        accepted_at=outcome.accepted_at,
        churned=outcome.churned,
        followup_date=outcome.followup_date,
        notes=outcome.notes,
        updated_at=outcome.updated_at,
    )


def _build_outcomes_summary(
    db: Session,
    *,
    campaign: Campaign,
    mv: ModelVersion | None,
) -> CampaignOutcomeSummaryResponse:
    all_rows = list(
        db.execute(
            select(CampaignOutcome).where(CampaignOutcome.campaign_id == campaign.id)
        )
        .scalars()
        .all()
    )
    initialized = len(all_rows) > 0
    followup_window = (
        timedelta(days=campaign.followup_window_days)
        if campaign.followup_window_days is not None
        else None
    )
    treatment_stats = _compute_cohort_stats(
        [r for r in all_rows if r.cohort == "treatment"], followup_window=followup_window
    )
    holdout_stats = _compute_cohort_stats(
        [r for r in all_rows if r.cohort == "holdout"], followup_window=followup_window
    )

    observed_lift: float | None = None
    if (
        treatment_stats.observed_churn_rate is not None
        and holdout_stats.observed_churn_rate is not None
    ):
        observed_lift = round(
            holdout_stats.observed_churn_rate - treatment_stats.observed_churn_rate,
            4,
        )

    return CampaignOutcomeSummaryResponse(
        initialized=initialized,
        model_version=mv.version if mv is not None else None,
        selection_run_id=campaign.selection_run_id,
        holdout_rate=float(campaign.holdout_rate) if campaign.holdout_rate is not None else None,
        holdout_seed=campaign.holdout_seed,
        followup_window_days=campaign.followup_window_days,
        treatment=treatment_stats,
        holdout=holdout_stats,
        observed_retention_lift=observed_lift,
        pilot_disclaimer=_PILOT_DISCLAIMER,
    )


def initialize_campaign_outcomes(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    payload: CampaignOutcomeInitializeRequest,
    user: User,
) -> CampaignOutcomeSummaryResponse:
    """Create outcome tracking rows with seeded treatment/holdout split from approved snapshot."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id).with_for_update()
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Campaign not found")
    if campaign.status != "approved":
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Pilot outcome tracking can only be initialized for approved campaigns",
            details={"campaign_id": str(campaign_id), "status": campaign.status},
        )
    if campaign.selection_run_id is None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Approved campaign has no frozen selection run",
        )

    existing_count = int(
        db.scalar(
            select(func.count(CampaignOutcome.id)).where(
                CampaignOutcome.campaign_id == campaign.id
            )
        )
        or 0
    )
    if existing_count > 0:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Pilot outcome tracking is already initialized for this campaign",
        )

    batch = db.execute(
        select(UploadBatch).where(UploadBatch.id == campaign.batch_id)
    ).scalar_one()
    if batch.model_version_id is None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Campaign batch has no pinned model version",
        )
    mv = db.execute(
        select(ModelVersion).where(ModelVersion.id == batch.model_version_id)
    ).scalar_one()

    assignments = list(
        db.execute(
            select(CampaignAssignment)
            .where(
                CampaignAssignment.campaign_id == campaign.id,
                CampaignAssignment.selection_run_id == campaign.selection_run_id,
            )
            .order_by(CampaignAssignment.customer_id.asc())
        )
        .scalars()
        .all()
    )
    if not assignments:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Approved campaign has zero frozen customer assignments to track",
        )

    # Deterministic seeded holdout selection prior to outreach
    holdout_count = int(
        (Decimal(len(assignments)) * payload.holdout_rate).to_integral_value()
    )
    if payload.holdout_rate > 0 and holdout_count == 0 and len(assignments) >= 2:
        holdout_count = 1
    if holdout_count >= len(assignments):
        holdout_count = max(0, len(assignments) - 1)

    indices = list(range(len(assignments)))
    rng = random.Random(payload.holdout_seed)
    rng.shuffle(indices)
    holdout_indices = set(indices[:holdout_count])

    outcome_dicts = [
        {
            "campaign_id": campaign.id,
            "customer_id": row.customer_id,
            "campaign_action_id": row.campaign_action_id,
            "model_version_id": mv.id,
            "selection_run_id": campaign.selection_run_id,
            "cohort": "holdout" if idx in holdout_indices else "treatment",
            "contacted": False,
            "accepted": False,
            "updated_by": user.id,
        }
        for idx, row in enumerate(assignments)
    ]
    for start in range(0, len(outcome_dicts), _BULK_INSERT_CHUNK):
        db.execute(
            insert(CampaignOutcome),
            outcome_dicts[start : start + _BULK_INSERT_CHUNK],
        )

    campaign.holdout_rate = payload.holdout_rate
    campaign.holdout_seed = payload.holdout_seed
    campaign.followup_window_days = payload.followup_window_days

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.outcomes_initialize",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={
            "model_version": mv.version,
            "selection_run_id": str(campaign.selection_run_id),
            "holdout_rate": f"{payload.holdout_rate:.3f}",
            "holdout_seed": payload.holdout_seed,
            "followup_window_days": payload.followup_window_days,
            "total_assigned": len(assignments),
            "holdout_count": holdout_count,
            "treatment_count": len(assignments) - holdout_count,
        },
    )
    db.commit()
    db.refresh(campaign)
    return _build_outcomes_summary(db, campaign=campaign, mv=mv)


def list_campaign_outcomes(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    cohort: OutcomeCohort | None = None,
    status: OutcomeFilterStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> CampaignOutcomeListResponse:
    """List paginated pilot outcome rows and cohort summary for one campaign."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id)
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Campaign not found")

    batch = db.execute(
        select(UploadBatch).where(UploadBatch.id == campaign.batch_id)
    ).scalar_one()
    mv = (
        db.execute(select(ModelVersion).where(ModelVersion.id == batch.model_version_id))
        .scalar_one_or_none()
        if batch.model_version_id is not None
        else None
    )

    summary = _build_outcomes_summary(db, campaign=campaign, mv=mv)

    filters = [CampaignOutcome.campaign_id == campaign.id]
    if cohort is not None:
        filters.append(CampaignOutcome.cohort == cohort)
    if status == "pending":
        filters.append(CampaignOutcome.churned.is_(None))
    elif status == "contacted":
        filters.append(CampaignOutcome.contacted.is_(True))
    elif status == "accepted":
        filters.append(CampaignOutcome.accepted.is_(True))
    elif status == "churned":
        filters.append(CampaignOutcome.churned.is_(True))
    elif status == "retained":
        filters.append(CampaignOutcome.churned.is_(False))

    if search and search.strip():
        filters.append(func.strpos(func.lower(Customer.external_id), search.strip().lower()) > 0)

    total = int(
        db.scalar(
            select(func.count(CampaignOutcome.id))
            .join(Customer, Customer.id == CampaignOutcome.customer_id)
            .where(*filters)
        )
        or 0
    )

    rows = db.execute(
        select(CampaignOutcome, Customer.external_id, CampaignAction.name, ModelVersion.version)
        .join(Customer, Customer.id == CampaignOutcome.customer_id)
        .join(CampaignAction, CampaignAction.id == CampaignOutcome.campaign_action_id)
        .join(ModelVersion, ModelVersion.id == CampaignOutcome.model_version_id)
        .where(*filters)
        .order_by(CampaignOutcome.cohort.desc(), Customer.external_id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return CampaignOutcomeListResponse(
        summary=summary,
        items=[
            _to_outcome_item(outcome, external_id, action_name, model_ver)
            for outcome, external_id, action_name, model_ver in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def update_campaign_outcome(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    outcome_id: uuid.UUID,
    payload: CampaignOutcomeUpdateRequest,
    user: User,
) -> CampaignOutcomeItemResponse:
    """Record outreach, acceptance, and follow-up churn outcome for one tracked customer."""
    outcome = db.execute(
        select(CampaignOutcome)
        .where(
            CampaignOutcome.id == outcome_id,
            CampaignOutcome.campaign_id == campaign_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if outcome is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Campaign outcome record not found",
        )

    fields_set = payload.model_fields_set
    next_contacted = payload.contacted if payload.contacted is not None else outcome.contacted
    next_accepted = payload.accepted if payload.accepted is not None else outcome.accepted

    if outcome.cohort == "holdout" and (next_contacted or next_accepted):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message=(
                "Holdout group customers cannot be marked as contacted or accepted; "
                "record follow-up churn outcome only."
            ),
        )
    if next_accepted and not next_contacted:
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="A customer must be marked contacted before offer acceptance",
        )

    now = datetime.now(UTC)
    outcome.contacted = next_contacted
    if "contacted_at" in fields_set:
        outcome.contacted_at = payload.contacted_at
    elif next_contacted and outcome.contacted_at is None:
        outcome.contacted_at = now
    elif not next_contacted:
        outcome.contacted_at = None

    outcome.accepted = next_accepted
    if "accepted_at" in fields_set:
        outcome.accepted_at = payload.accepted_at
    elif next_accepted and outcome.accepted_at is None:
        outcome.accepted_at = now
    elif not next_accepted:
        outcome.accepted_at = None

    if "churned" in fields_set:
        outcome.churned = payload.churned
        if payload.churned is None:
            outcome.followup_date = None
        elif "followup_date" not in fields_set and outcome.followup_date is None:
            outcome.followup_date = now
    if "followup_date" in fields_set:
        outcome.followup_date = payload.followup_date

    if "notes" in fields_set:
        outcome.notes = payload.notes.strip() if payload.notes and payload.notes.strip() else None

    outcome.updated_by = user.id
    outcome.updated_at = now

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.outcome_update",
        entity_type="campaign_outcome",
        entity_id=str(outcome.id),
        payload={
            "campaign_id": str(campaign_id),
            "cohort": outcome.cohort,
            "contacted": outcome.contacted,
            "accepted": outcome.accepted,
            "churned": outcome.churned,
        },
    )
    db.commit()
    db.refresh(outcome)

    row = db.execute(
        select(Customer.external_id, CampaignAction.name, ModelVersion.version)
        .join(CampaignOutcome, CampaignOutcome.customer_id == Customer.id)
        .join(CampaignAction, CampaignAction.id == CampaignOutcome.campaign_action_id)
        .join(ModelVersion, ModelVersion.id == CampaignOutcome.model_version_id)
        .where(CampaignOutcome.id == outcome.id)
    ).one()
    return _to_outcome_item(outcome, row[0], row[1], row[2])


def export_campaign_outcomes_csv(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    user: User,
) -> tuple[str, str]:
    """Export formula-escaped pilot outcome tracking CSV preserving campaign & model attribution."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id)
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Campaign not found")

    rows = db.execute(
        select(CampaignOutcome, Customer.external_id, CampaignAction.name, ModelVersion.version)
        .join(Customer, Customer.id == CampaignOutcome.customer_id)
        .join(CampaignAction, CampaignAction.id == CampaignOutcome.campaign_action_id)
        .join(ModelVersion, ModelVersion.id == CampaignOutcome.model_version_id)
        .where(CampaignOutcome.campaign_id == campaign.id)
        .order_by(CampaignOutcome.cohort.desc(), Customer.external_id.asc())
    ).all()
    if not rows:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Pilot outcome tracking has not been initialized for this campaign",
        )

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.outcomes_export",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={"row_count": len(rows)},
    )
    db.commit()

    csv_rows: list[list[object]] = []
    for outcome, external_id, action_name, model_ver in rows:
        churned_str = (
            ""
            if outcome.churned is None
            else ("Yes" if outcome.churned else "No")
        )
        csv_rows.append(
            [
                str(campaign.id),
                campaign.name,
                model_ver,
                str(outcome.selection_run_id),
                external_id,
                action_name,
                outcome.cohort,
                "Yes" if outcome.contacted else "No",
                outcome.contacted_at.isoformat() if outcome.contacted_at else "",
                "Yes" if outcome.accepted else "No",
                outcome.accepted_at.isoformat() if outcome.accepted_at else "",
                churned_str,
                outcome.followup_date.isoformat() if outcome.followup_date else "",
                outcome.notes or "",
            ]
        )

    content = render_csv_rows(
        [
            "campaign_id",
            "campaign_name",
            "model_version",
            "selection_run_id",
            "customer_external_id",
            "assigned_action",
            "cohort",
            "contacted",
            "contacted_at",
            "accepted",
            "accepted_at",
            "churned",
            "followup_date",
            "notes",
        ],
        csv_rows,
    )
    return f"campaign-{campaign.id}-outcomes.csv", content
