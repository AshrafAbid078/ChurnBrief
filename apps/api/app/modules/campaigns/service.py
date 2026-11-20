"""Campaign business logic: catalog, CRUD, preview, locked approval, archive, and export."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit_log
from app.core.csv_utils import render_csv_rows
from app.core.errors import AppError, ErrorCode
from app.modules.auth.models import User
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.campaigns.eligibility import (
    canonicalize_eligibility_for_hash,
    validate_eligibility_rules,
)
from app.modules.campaigns.models import (
    ActionCatalog,
    Campaign,
    CampaignAction,
    CampaignAssignment,
)
from app.modules.campaigns.optimizer import (
    ActionSpec,
    CustomerCandidate,
    OptimizationParams,
    quantize_cents,
    quantize_saved_customers,
    run_greedy_selection,
)
from app.modules.campaigns.schemas import (
    ActionCatalogCreateRequest,
    ActionCatalogItemResponse,
    ActionCatalogListResponse,
    CampaignActionInput,
    CampaignActionResponse,
    CampaignActionSummaryItem,
    CampaignApproveRequest,
    CampaignAssignmentResponse,
    CampaignDetailResponse,
    CampaignListItemResponse,
    CampaignListResponse,
    CampaignPreviewTotalsResponse,
    CampaignStatus,
    CampaignWriteRequest,
)
from app.modules.customers.models import Customer, Prediction
from app.modules.scoring.service import count_batch_predictions

logger = logging.getLogger(__name__)

_BULK_INSERT_CHUNK = 1000


def _fmt_dec(value: Decimal, places: int) -> str:
    quant = Decimal("1").scaleb(-places)
    return f"{value.quantize(quant):f}"


def compute_canonical_input_hash(
    *,
    campaign: Campaign,
    actions: Sequence[CampaignAction],
    model_version: ModelVersion,
) -> str:
    """Compute SHA-256 of sorted-key JSON of campaign inputs, actions (no IDs), batch, and model."""
    serialized_actions = sorted(
        [
            {
                "name": action.name,
                "cost_per_customer": _fmt_dec(Decimal(action.cost_per_customer), 2),
                "assumed_save_rate": _fmt_dec(Decimal(action.assumed_save_rate), 3),
                "max_customers": action.max_customers,
                "eligibility": canonicalize_eligibility_for_hash(action.eligibility),
            }
            for action in actions
        ],
        key=lambda item: (
            item["name"],
            item["cost_per_customer"],
            item["assumed_save_rate"],
            -1 if item["max_customers"] is None else int(item["max_customers"]),
            json.dumps(item["eligibility"], sort_keys=True, separators=(",", ":")),
        ),
    )
    payload = {
        "batch_id": str(campaign.batch_id),
        "model_version_id": str(model_version.id),
        "model_version": model_version.version,
        "name": campaign.name,
        "budget": _fmt_dec(Decimal(campaign.budget), 2),
        "margin": _fmt_dec(Decimal(campaign.margin), 3),
        "horizon_months": int(campaign.horizon_months),
        "min_probability": _fmt_dec(Decimal(campaign.min_probability), 3),
        "assumptions_note": campaign.assumptions_note or "",
        "actions": serialized_actions,
    }
    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _extract_customer_attributes(customer: Customer, probability: Decimal) -> dict[str, Any]:
    return {
        "gender": customer.gender,
        "SeniorCitizen": customer.senior_citizen,
        "Partner": customer.partner,
        "Dependents": customer.dependents,
        "tenure": customer.tenure,
        "PhoneService": customer.phone_service,
        "MultipleLines": customer.multiple_lines,
        "InternetService": customer.internet_service,
        "OnlineSecurity": customer.online_security,
        "OnlineBackup": customer.online_backup,
        "DeviceProtection": customer.device_protection,
        "TechSupport": customer.tech_support,
        "StreamingTV": customer.streaming_tv,
        "StreamingMovies": customer.streaming_movies,
        "Contract": customer.contract,
        "PaperlessBilling": customer.paperless_billing,
        "PaymentMethod": customer.payment_method,
        "MonthlyCharges": customer.monthly_charges,
        "TotalCharges": customer.total_charges,
        "probability": probability,
    }


def _resolve_completed_batch(
    db: Session,
    *,
    batch_id: uuid.UUID,
    error_status: int,
    error_code: ErrorCode,
) -> tuple[UploadBatch, ModelVersion]:
    batch = db.execute(select(UploadBatch).where(UploadBatch.id == batch_id)).scalar_one_or_none()
    if batch is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Batch not found",
            details={"batch_id": str(batch_id)},
        )
    if batch.status != "completed" or batch.model_version_id is None:
        raise AppError(
            status_code=error_status,
            code=error_code,
            message="Campaigns require a completed batch with a pinned model version",
            details={"batch_id": str(batch_id), "status": batch.status},
        )
    mv = db.execute(
        select(ModelVersion).where(ModelVersion.id == batch.model_version_id)
    ).scalar_one_or_none()
    if mv is None:
        raise AppError(
            status_code=error_status,
            code=error_code,
            message="Pinned model version for batch was not found",
            details={"batch_id": str(batch_id)},
        )
    return batch, mv


def _resolve_action_snapshots(
    db: Session,
    *,
    action_inputs: Sequence[CampaignActionInput],
) -> list[dict[str, Any]]:
    catalog_ids = {item.catalog_action_id for item in action_inputs if item.catalog_action_id}
    catalog_map: dict[uuid.UUID, ActionCatalog] = {}
    if catalog_ids:
        catalog_rows = (
            db.execute(select(ActionCatalog).where(ActionCatalog.id.in_(catalog_ids)))
            .scalars()
            .all()
        )
        catalog_map = {row.id: row for row in catalog_rows}
        missing = [str(cid) for cid in catalog_ids if cid not in catalog_map]
        if missing:
            raise AppError(
                status_code=404,
                code=ErrorCode.NOT_FOUND,
                message="Referenced catalog action not found",
                details={"missing_catalog_action_ids": sorted(missing)},
            )

    snapshots: list[dict[str, Any]] = []
    for item in action_inputs:
        catalog = catalog_map.get(item.catalog_action_id) if item.catalog_action_id else None
        name = item.name if item.name is not None else (catalog.name if catalog else "")
        cost = (
            item.cost_per_customer
            if item.cost_per_customer is not None
            else (Decimal(catalog.default_cost) if catalog else Decimal("0.00"))
        )
        save_rate = (
            item.assumed_save_rate
            if item.assumed_save_rate is not None
            else (Decimal(catalog.default_save_rate) if catalog else Decimal("0.000"))
        )
        validated_rules = validate_eligibility_rules(
            [{"field": r.field, "op": r.op, "value": r.value} for r in item.eligibility]
        )
        snapshots.append(
            {
                "catalog_action_id": item.catalog_action_id,
                "name": name,
                "cost_per_customer": quantize_cents(cost),
                "assumed_save_rate": save_rate,
                "eligibility": [rule.to_json_dict() for rule in validated_rules],
                "max_customers": item.max_customers,
            }
        )
    return snapshots


def _compute_totals_from_stored_rows(
    *,
    budget: Decimal,
    actions: Sequence[CampaignAction],
    assignments: Sequence[CampaignAssignment],
    zero_result_reason: str | None = None,
) -> dict[str, Any]:
    budget_cents = quantize_cents(Decimal(budget))
    action_map = {action.id: action for action in actions}
    by_action_rows: dict[uuid.UUID, list[CampaignAssignment]] = defaultdict(list)

    total_cost = Decimal("0.00")
    expected_net_gain = Decimal("0.00")
    expected_saved_raw = Decimal("0")

    for row in assignments:
        action = action_map[row.campaign_action_id]
        row_cost = quantize_cents(Decimal(row.cost))
        row_gain = quantize_cents(Decimal(row.expected_gain))
        row_prob = Decimal(row.probability)
        total_cost += row_cost
        expected_net_gain += row_gain
        expected_saved_raw += row_prob * Decimal(action.assumed_save_rate)
        by_action_rows[row.campaign_action_id].append(row)

    remaining_budget = budget_cents - total_cost
    expected_saved = quantize_saved_customers(expected_saved_raw)

    by_action: list[dict[str, Any]] = []
    for action in sorted(actions, key=lambda a: (a.name, str(a.id))):
        a_rows = by_action_rows[action.id]
        a_cost = sum((quantize_cents(Decimal(r.cost)) for r in a_rows), Decimal("0.00"))
        a_gain = sum((quantize_cents(Decimal(r.expected_gain)) for r in a_rows), Decimal("0.00"))
        a_saved = quantize_saved_customers(
            sum(
                (Decimal(r.probability) * Decimal(action.assumed_save_rate) for r in a_rows),
                Decimal("0"),
            )
        )
        by_action.append(
            {
                "campaign_action_id": str(action.id),
                "name": action.name,
                "targeted_customers": len(a_rows),
                "total_cost": _fmt_dec(a_cost, 2),
                "expected_net_gain": _fmt_dec(a_gain, 2),
                "expected_saved_customers": _fmt_dec(a_saved, 4),
                "cost_per_customer": _fmt_dec(Decimal(action.cost_per_customer), 2),
                "assumed_save_rate": _fmt_dec(Decimal(action.assumed_save_rate), 3),
                "max_customers": action.max_customers,
            }
        )

    return {
        "targeted_customers": len(assignments),
        "total_cost": _fmt_dec(total_cost, 2),
        "remaining_budget": _fmt_dec(remaining_budget, 2),
        "expected_net_gain": _fmt_dec(expected_net_gain, 2),
        "expected_saved_customers": _fmt_dec(expected_saved, 4),
        "by_action": by_action,
        "zero_result_reason": zero_result_reason,
        "evidence_label": "Calculated scenario",
    }


def _parse_preview_totals(raw: dict[str, Any] | None) -> CampaignPreviewTotalsResponse | None:
    if raw is None:
        return None
    by_action_items = [
        CampaignActionSummaryItem(
            campaign_action_id=uuid.UUID(str(item["campaign_action_id"])),
            name=str(item["name"]),
            targeted_customers=int(item["targeted_customers"]),
            total_cost=float(Decimal(str(item["total_cost"]))),
            expected_net_gain=float(Decimal(str(item["expected_net_gain"]))),
            expected_saved_customers=float(Decimal(str(item["expected_saved_customers"]))),
            cost_per_customer=float(Decimal(str(item["cost_per_customer"]))),
            assumed_save_rate=float(Decimal(str(item["assumed_save_rate"]))),
            max_customers=item.get("max_customers"),
        )
        for item in raw.get("by_action", [])
    ]
    return CampaignPreviewTotalsResponse(
        targeted_customers=int(raw["targeted_customers"]),
        total_cost=float(Decimal(str(raw["total_cost"]))),
        remaining_budget=float(Decimal(str(raw["remaining_budget"]))),
        expected_net_gain=float(Decimal(str(raw["expected_net_gain"]))),
        expected_saved_customers=float(Decimal(str(raw["expected_saved_customers"]))),
        by_action=by_action_items,
        zero_result_reason=raw.get("zero_result_reason"),
        evidence_label=str(raw.get("evidence_label", "Calculated scenario")),
    )


def _build_campaign_detail(db: Session, campaign: Campaign) -> CampaignDetailResponse:
    batch = db.execute(
        select(UploadBatch).where(UploadBatch.id == campaign.batch_id)
    ).scalar_one()
    mv = (
        db.execute(select(ModelVersion).where(ModelVersion.id == batch.model_version_id))
        .scalar_one_or_none()
        if batch.model_version_id is not None
        else None
    )
    user_ids = {campaign.created_by}
    if campaign.approved_by is not None:
        user_ids.add(campaign.approved_by)
    users = db.execute(select(User).where(User.id.in_(user_ids))).scalars().all()
    user_emails = {u.id: u.email for u in users}

    actions = (
        db.execute(
            select(CampaignAction)
            .where(CampaignAction.campaign_id == campaign.id)
            .order_by(CampaignAction.name.asc(), CampaignAction.id.asc())
        )
        .scalars()
        .all()
    )
    action_map = {a.id: a for a in actions}

    assignment_rows = db.execute(
        select(CampaignAssignment, Customer.external_id)
        .join(Customer, Customer.id == CampaignAssignment.customer_id)
        .where(CampaignAssignment.campaign_id == campaign.id)
        .order_by(CampaignAssignment.rank.asc())
    ).all()

    assignments_out = [
        CampaignAssignmentResponse(
            id=assignment.id,
            selection_run_id=assignment.selection_run_id,
            customer_id=assignment.customer_id,
            customer_external_id=external_id,
            campaign_action_id=assignment.campaign_action_id,
            action_name=action_map[assignment.campaign_action_id].name,
            probability=float(assignment.probability),
            assumed_save_rate=float(action_map[assignment.campaign_action_id].assumed_save_rate),
            customer_value=float(assignment.customer_value),
            expected_gain=float(assignment.expected_gain),
            cost=float(assignment.cost),
            rank=assignment.rank,
        )
        for assignment, external_id in assignment_rows
    ]

    return CampaignDetailResponse(
        id=campaign.id,
        name=campaign.name,
        batch_id=campaign.batch_id,
        batch_filename=batch.filename,
        model_version_id=batch.model_version_id,
        model_version=mv.version if mv is not None else None,
        created_by=campaign.created_by,
        created_by_email=user_emails.get(campaign.created_by),
        approved_by=campaign.approved_by,
        approved_by_email=(
            user_emails.get(campaign.approved_by) if campaign.approved_by is not None else None
        ),
        status=campaign.status,  # type: ignore[arg-type]
        budget=float(campaign.budget),
        margin=float(campaign.margin),
        horizon_months=campaign.horizon_months,
        min_probability=float(campaign.min_probability),
        assumptions_note=campaign.assumptions_note,
        revision=campaign.revision,
        preview_revision=campaign.preview_revision,
        preview_input_hash=campaign.preview_input_hash,
        selection_run_id=campaign.selection_run_id,
        approved_input_hash=campaign.approved_input_hash,
        created_at=campaign.created_at,
        approved_at=campaign.approved_at,
        archived_at=campaign.archived_at,
        actions=[
            CampaignActionResponse(
                id=a.id,
                catalog_action_id=a.catalog_action_id,
                name=a.name,
                cost_per_customer=float(a.cost_per_customer),
                assumed_save_rate=float(a.assumed_save_rate),
                eligibility=list(a.eligibility),
                max_customers=a.max_customers,
            )
            for a in actions
        ],
        preview_totals=_parse_preview_totals(campaign.preview_totals),
        assignments=assignments_out,
    )


# ---------------------------------------------------------------------------
# Action catalog operations
# ---------------------------------------------------------------------------


def list_catalog_actions(db: Session) -> ActionCatalogListResponse:
    """List active placeholder actions in the catalog."""
    rows = (
        db.execute(
            select(ActionCatalog)
            .where(ActionCatalog.is_active.is_(True))
            .order_by(ActionCatalog.name.asc())
        )
        .scalars()
        .all()
    )
    return ActionCatalogListResponse(
        items=[
            ActionCatalogItemResponse(
                id=row.id,
                name=row.name,
                description=row.description,
                default_cost=float(row.default_cost),
                default_save_rate=float(row.default_save_rate),
                is_active=row.is_active,
            )
            for row in rows
        ]
    )


def create_catalog_action(
    db: Session,
    *,
    payload: ActionCatalogCreateRequest,
    user: User,
) -> ActionCatalogItemResponse:
    """Create a new catalog action (analyst only)."""
    existing = db.execute(
        select(ActionCatalog).where(ActionCatalog.name == payload.name)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message=f"Catalog action '{payload.name}' already exists",
        )

    action = ActionCatalog(
        name=payload.name,
        description=payload.description,
        default_cost=payload.default_cost,
        default_save_rate=payload.default_save_rate,
        is_active=True,
    )
    db.add(action)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message=f"Catalog action '{payload.name}' already exists",
        ) from exc

    write_audit_log(
        db,
        user_id=user.id,
        action="action_catalog.create",
        entity_type="action_catalog",
        entity_id=str(action.id),
        payload={
            "name": action.name,
            "default_cost": _fmt_dec(Decimal(action.default_cost), 2),
            "default_save_rate": _fmt_dec(Decimal(action.default_save_rate), 3),
        },
    )
    db.commit()
    db.refresh(action)

    return ActionCatalogItemResponse(
        id=action.id,
        name=action.name,
        description=action.description,
        default_cost=float(action.default_cost),
        default_save_rate=float(action.default_save_rate),
        is_active=action.is_active,
    )


# ---------------------------------------------------------------------------
# Campaign CRUD, preview, approve, archive, export
# ---------------------------------------------------------------------------


def list_campaigns(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 25,
    batch_id: uuid.UUID | None = None,
    status: CampaignStatus | None = None,
) -> CampaignListResponse:
    """List campaigns with pagination and optional batch/status filters."""
    stmt = (
        select(Campaign, UploadBatch.filename, ModelVersion.version)
        .join(UploadBatch, UploadBatch.id == Campaign.batch_id)
        .outerjoin(ModelVersion, ModelVersion.id == UploadBatch.model_version_id)
    )
    count_stmt = select(func.count(Campaign.id))

    if batch_id is not None:
        stmt = stmt.where(Campaign.batch_id == batch_id)
        count_stmt = count_stmt.where(Campaign.batch_id == batch_id)
    if status is not None:
        stmt = stmt.where(Campaign.status == status)
        count_stmt = count_stmt.where(Campaign.status == status)

    total = int(db.execute(count_stmt).scalar_one())
    rows = db.execute(
        stmt.order_by(Campaign.created_at.desc(), Campaign.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items: list[CampaignListItemResponse] = []
    for campaign, batch_filename, mv_version in rows:
        totals = campaign.preview_totals or {}
        items.append(
            CampaignListItemResponse(
                id=campaign.id,
                name=campaign.name,
                batch_id=campaign.batch_id,
                batch_filename=batch_filename,
                model_version=mv_version,
                status=campaign.status,  # type: ignore[arg-type]
                budget=float(campaign.budget),
                margin=float(campaign.margin),
                horizon_months=campaign.horizon_months,
                min_probability=float(campaign.min_probability),
                revision=campaign.revision,
                preview_revision=campaign.preview_revision,
                targeted_customers=(
                    int(totals["targeted_customers"]) if "targeted_customers" in totals else None
                ),
                total_cost=(
                    float(Decimal(str(totals["total_cost"]))) if "total_cost" in totals else None
                ),
                expected_net_gain=(
                    float(Decimal(str(totals["expected_net_gain"])))
                    if "expected_net_gain" in totals
                    else None
                ),
                expected_saved_customers=(
                    float(Decimal(str(totals["expected_saved_customers"])))
                    if "expected_saved_customers" in totals
                    else None
                ),
                created_at=campaign.created_at,
                approved_at=campaign.approved_at,
                archived_at=campaign.archived_at,
            )
        )

    return CampaignListResponse(items=items, total=total, page=page, page_size=page_size)


def get_campaign_detail(db: Session, *, campaign_id: uuid.UUID) -> CampaignDetailResponse:
    """Fetch full details for one campaign including frozen actions and assignments."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id)
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Campaign not found",
            details={"campaign_id": str(campaign_id)},
        )
    return _build_campaign_detail(db, campaign)


def create_campaign(
    db: Session,
    *,
    payload: CampaignWriteRequest,
    user: User,
) -> CampaignDetailResponse:
    """Create a draft campaign with campaign-owned action snapshots in one transaction."""
    batch, mv = _resolve_completed_batch(
        db,
        batch_id=payload.batch_id,
        error_status=422,
        error_code=ErrorCode.VALIDATION_ERROR,
    )
    action_snapshots = _resolve_action_snapshots(db, action_inputs=payload.actions)

    campaign = Campaign(
        name=payload.name,
        batch_id=batch.id,
        created_by=user.id,
        status="draft",
        budget=payload.budget,
        margin=payload.margin,
        horizon_months=payload.horizon_months,
        min_probability=payload.min_probability,
        assumptions_note=payload.assumptions_note,
        revision=1,
    )
    db.add(campaign)
    db.flush()

    for snap in action_snapshots:
        db.add(
            CampaignAction(
                campaign_id=campaign.id,
                catalog_action_id=snap["catalog_action_id"],
                name=snap["name"],
                cost_per_customer=snap["cost_per_customer"],
                assumed_save_rate=snap["assumed_save_rate"],
                eligibility=snap["eligibility"],
                max_customers=snap["max_customers"],
            )
        )

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.create",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={
            "batch_id": str(batch.id),
            "model_version": mv.version,
            "revision": 1,
            "budget": _fmt_dec(payload.budget, 2),
            "action_count": len(action_snapshots),
        },
    )
    db.commit()
    db.refresh(campaign)
    return _build_campaign_detail(db, campaign)


def update_campaign(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    payload: CampaignWriteRequest,
    user: User,
) -> CampaignDetailResponse:
    """Edit draft/previewed campaign: bump revision, clear preview, drop assignments."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id).with_for_update()
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Campaign not found",
            details={"campaign_id": str(campaign_id)},
        )
    if campaign.status in {"approved", "archived"}:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Approved or archived campaigns are immutable and cannot be edited",
            details={"campaign_id": str(campaign_id), "status": campaign.status},
        )

    batch, mv = _resolve_completed_batch(
        db,
        batch_id=payload.batch_id,
        error_status=422,
        error_code=ErrorCode.VALIDATION_ERROR,
    )
    action_snapshots = _resolve_action_snapshots(db, action_inputs=payload.actions)

    # Delete frozen assignments first (FK references campaign_actions), then replace actions.
    db.execute(delete(CampaignAssignment).where(CampaignAssignment.campaign_id == campaign.id))
    db.execute(delete(CampaignAction).where(CampaignAction.campaign_id == campaign.id))
    db.flush()

    campaign.name = payload.name
    campaign.batch_id = batch.id
    campaign.budget = payload.budget
    campaign.margin = payload.margin
    campaign.horizon_months = payload.horizon_months
    campaign.min_probability = payload.min_probability
    campaign.assumptions_note = payload.assumptions_note
    campaign.status = "draft"
    campaign.revision = int(campaign.revision) + 1
    campaign.preview_revision = None
    campaign.preview_input_hash = None
    campaign.selection_run_id = None
    campaign.preview_totals = None

    for snap in action_snapshots:
        db.add(
            CampaignAction(
                campaign_id=campaign.id,
                catalog_action_id=snap["catalog_action_id"],
                name=snap["name"],
                cost_per_customer=snap["cost_per_customer"],
                assumed_save_rate=snap["assumed_save_rate"],
                eligibility=snap["eligibility"],
                max_customers=snap["max_customers"],
            )
        )

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.update",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={
            "batch_id": str(batch.id),
            "model_version": mv.version,
            "revision": campaign.revision,
            "budget": _fmt_dec(payload.budget, 2),
            "action_count": len(action_snapshots),
        },
    )
    db.commit()
    db.refresh(campaign)
    return _build_campaign_detail(db, campaign)


def preview_campaign(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    user: User,
) -> CampaignDetailResponse:
    """Run deterministic greedy selection and freeze assignments + input hash in one transaction."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id).with_for_update()
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Campaign not found",
            details={"campaign_id": str(campaign_id)},
        )
    if campaign.status in {"approved", "archived"}:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Approved or archived campaigns cannot be re-previewed",
            details={"campaign_id": str(campaign_id), "status": campaign.status},
        )

    batch, mv = _resolve_completed_batch(
        db,
        batch_id=campaign.batch_id,
        error_status=409,
        error_code=ErrorCode.CONFLICT,
    )
    scored_count = count_batch_predictions(
        db, batch_id=batch.id, model_version_id=mv.id
    )
    if batch.row_count is None or scored_count != batch.row_count:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Batch predictions are incomplete for its pinned model version",
            details={
                "batch_id": str(batch.id),
                "scored_count": scored_count,
                "row_count": batch.row_count,
            },
        )

    actions = (
        db.execute(
            select(CampaignAction)
            .where(CampaignAction.campaign_id == campaign.id)
            .order_by(CampaignAction.name.asc(), CampaignAction.id.asc())
        )
        .scalars()
        .all()
    )
    if not actions:
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="Campaign must have at least one action before preview",
        )

    action_specs = [
        ActionSpec(
            action_id=action.id,
            name=action.name,
            cost_per_customer=Decimal(action.cost_per_customer),
            assumed_save_rate=Decimal(action.assumed_save_rate),
            eligibility=validate_eligibility_rules(action.eligibility),
            max_customers=action.max_customers,
        )
        for action in actions
    ]

    # Scoped strictly to this campaign's batch and its pinned model version.
    rows = db.execute(
        select(Customer, Prediction.churn_probability)
        .join(Prediction, Prediction.customer_id == Customer.id)
        .where(
            Customer.batch_id == batch.id,
            Prediction.model_version_id == mv.id,
        )
        .order_by(Customer.id.asc())
    ).all()

    candidates: list[CustomerCandidate] = []
    for customer, churn_prob in rows:
        if customer.monthly_charges is None:
            continue
        prob_dec = Decimal(churn_prob)
        candidates.append(
            CustomerCandidate(
                customer_id=customer.id,
                external_id=customer.external_id,
                monthly_charges=Decimal(customer.monthly_charges),
                probability=prob_dec,
                attributes=_extract_customer_attributes(customer, prob_dec),
            )
        )

    result = run_greedy_selection(
        customers=candidates,
        actions=action_specs,
        params=OptimizationParams(
            budget=Decimal(campaign.budget),
            margin=Decimal(campaign.margin),
            horizon_months=int(campaign.horizon_months),
            min_probability=Decimal(campaign.min_probability),
        ),
    )

    selection_run_id = uuid.uuid4()
    input_hash = compute_canonical_input_hash(
        campaign=campaign,
        actions=actions,
        model_version=mv,
    )

    db.execute(delete(CampaignAssignment).where(CampaignAssignment.campaign_id == campaign.id))
    db.flush()

    if result.assignments:
        assignment_dicts = [
            {
                "campaign_id": campaign.id,
                "selection_run_id": selection_run_id,
                "customer_id": item.customer_id,
                "campaign_action_id": item.action_id,
                "probability": item.probability,
                "customer_value": item.customer_value,
                "expected_gain": item.expected_gain,
                "cost": item.cost,
                "rank": item.rank,
            }
            for item in result.assignments
        ]
        for start in range(0, len(assignment_dicts), _BULK_INSERT_CHUNK):
            db.execute(
                insert(CampaignAssignment),
                assignment_dicts[start : start + _BULK_INSERT_CHUNK],
            )
        db.flush()

    stored_assignments = (
        db.execute(
            select(CampaignAssignment)
            .where(CampaignAssignment.campaign_id == campaign.id)
            .order_by(CampaignAssignment.rank.asc())
        )
        .scalars()
        .all()
    )

    # Recompute totals authoritatively from stored DB rows.
    preview_totals = _compute_totals_from_stored_rows(
        budget=Decimal(campaign.budget),
        actions=actions,
        assignments=stored_assignments,
        zero_result_reason=result.zero_result_reason,
    )

    campaign.status = "previewed"
    campaign.preview_revision = campaign.revision
    campaign.preview_input_hash = input_hash
    campaign.selection_run_id = selection_run_id
    campaign.preview_totals = preview_totals

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.preview",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={
            "revision": campaign.revision,
            "selection_run_id": str(selection_run_id),
            "preview_input_hash": input_hash,
            "targeted_customers": preview_totals["targeted_customers"],
            "total_cost": preview_totals["total_cost"],
            "expected_net_gain": preview_totals["expected_net_gain"],
        },
    )
    db.commit()
    db.refresh(campaign)
    logger.info(
        "Campaign previewed campaign_id=%s revision=%s targeted=%s model_version=%s",
        campaign.id,
        campaign.revision,
        preview_totals["targeted_customers"],
        mv.version,
    )
    return _build_campaign_detail(db, campaign)


def approve_campaign(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    user: User,
    payload: CampaignApproveRequest | None = None,
) -> CampaignDetailResponse:
    """Atomically approve a previewed campaign under SELECT ... FOR UPDATE."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id).with_for_update()
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Campaign not found",
            details={"campaign_id": str(campaign_id)},
        )
    if campaign.status == "approved":
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Campaign is already approved",
            details={"campaign_id": str(campaign_id), "status": campaign.status},
        )
    if campaign.status != "previewed":
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Campaign must be previewed before approval; please preview again",
            details={"campaign_id": str(campaign_id), "status": campaign.status},
        )
    if (
        campaign.preview_revision is None
        or campaign.preview_revision != campaign.revision
        or not campaign.preview_input_hash
        or campaign.selection_run_id is None
        or campaign.preview_totals is None
    ):
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Campaign preview is stale or incomplete; please preview again",
            details={
                "campaign_id": str(campaign_id),
                "revision": campaign.revision,
                "preview_revision": campaign.preview_revision,
            },
        )

    if payload is not None:
        if payload.revision is not None and payload.revision != campaign.revision:
            raise AppError(
                status_code=409,
                code=ErrorCode.CONFLICT,
                message="Campaign revision changed since preview; please preview again",
                details={
                    "expected_revision": payload.revision,
                    "current_revision": campaign.revision,
                },
            )
        if (
            payload.preview_input_hash is not None
            and payload.preview_input_hash != campaign.preview_input_hash
        ):
            raise AppError(
                status_code=409,
                code=ErrorCode.CONFLICT,
                message="Campaign preview hash mismatch; please preview again",
            )

    batch, mv = _resolve_completed_batch(
        db,
        batch_id=campaign.batch_id,
        error_status=409,
        error_code=ErrorCode.CONFLICT,
    )
    scored_count = count_batch_predictions(db, batch_id=batch.id, model_version_id=mv.id)
    if batch.row_count is None or scored_count != batch.row_count:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Batch predictions no longer match the expected completed count",
        )

    actions = (
        db.execute(
            select(CampaignAction)
            .where(CampaignAction.campaign_id == campaign.id)
            .order_by(CampaignAction.name.asc(), CampaignAction.id.asc())
        )
        .scalars()
        .all()
    )
    if not actions:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Campaign has no actions; please preview again",
        )

    current_hash = compute_canonical_input_hash(
        campaign=campaign,
        actions=actions,
        model_version=mv,
    )
    if current_hash != campaign.preview_input_hash:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Campaign inputs changed since preview; please preview again",
        )

    action_ids = {a.id for a in actions}
    assignment_rows = db.execute(
        select(CampaignAssignment, Customer.batch_id)
        .join(Customer, Customer.id == CampaignAssignment.customer_id)
        .where(CampaignAssignment.campaign_id == campaign.id)
        .order_by(CampaignAssignment.rank.asc())
    ).all()

    assignments_only: list[CampaignAssignment] = []
    for row, customer_batch_id in assignment_rows:
        if row.selection_run_id != campaign.selection_run_id:
            raise AppError(
                status_code=409,
                code=ErrorCode.CONFLICT,
                message=(
                    "Frozen assignments do not match the latest preview run; please preview again"
                ),
            )
        if customer_batch_id != batch.id or row.campaign_action_id not in action_ids:
            raise AppError(
                status_code=409,
                code=ErrorCode.CONFLICT,
                message=(
                    "Frozen assignments are inconsistent with campaign scope; please preview again"
                ),
            )
        assignments_only.append(row)

    recomputed = _compute_totals_from_stored_rows(
        budget=Decimal(campaign.budget),
        actions=actions,
        assignments=assignments_only,
        zero_result_reason=campaign.preview_totals.get("zero_result_reason"),
    )
    if Decimal(recomputed["total_cost"]) > quantize_cents(Decimal(campaign.budget)):
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Frozen preview assignments exceed campaign budget; please preview again",
        )
    stored_targeted = int(campaign.preview_totals.get("targeted_customers", -1))
    if (
        int(recomputed["targeted_customers"]) != stored_targeted
        or Decimal(recomputed["total_cost"])
        != Decimal(str(campaign.preview_totals.get("total_cost", "-1")))
        or Decimal(recomputed["expected_net_gain"])
        != Decimal(str(campaign.preview_totals.get("expected_net_gain", "-1")))
        or Decimal(recomputed["expected_saved_customers"])
        != Decimal(str(campaign.preview_totals.get("expected_saved_customers", "-1")))
    ):
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message=(
                "Frozen preview totals are inconsistent with stored assignments; "
                "please preview again"
            ),
        )

    campaign.status = "approved"
    campaign.approved_by = user.id
    campaign.approved_at = datetime.now(UTC)
    campaign.approved_input_hash = current_hash

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.approve",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={
            "revision": campaign.revision,
            "selection_run_id": str(campaign.selection_run_id),
            "approved_input_hash": current_hash,
            "model_version": mv.version,
            "targeted_customers": recomputed["targeted_customers"],
            "total_cost": recomputed["total_cost"],
            "expected_net_gain": recomputed["expected_net_gain"],
        },
    )
    db.commit()
    db.refresh(campaign)
    logger.info(
        "Campaign approved campaign_id=%s revision=%s model_version=%s",
        campaign.id,
        campaign.revision,
        mv.version,
    )
    return _build_campaign_detail(db, campaign)


def archive_campaign(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    user: User,
) -> CampaignDetailResponse:
    """Archive an approved campaign (only approved -> archived is permitted)."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id).with_for_update()
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Campaign not found",
            details={"campaign_id": str(campaign_id)},
        )
    if campaign.status != "approved":
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Only approved campaigns can be archived",
            details={"campaign_id": str(campaign_id), "status": campaign.status},
        )

    campaign.status = "archived"
    campaign.archived_at = datetime.now(UTC)
    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.archive",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={"revision": campaign.revision},
    )
    db.commit()
    db.refresh(campaign)
    return _build_campaign_detail(db, campaign)


def export_campaign_csv(
    db: Session,
    *,
    campaign_id: uuid.UUID,
    user: User,
) -> tuple[str, str]:
    """Export frozen approved assignments + assumptions metadata with formula escaping."""
    campaign = db.execute(
        select(Campaign).where(Campaign.id == campaign_id)
    ).scalar_one_or_none()
    if campaign is None:
        raise AppError(
            status_code=404,
            code=ErrorCode.NOT_FOUND,
            message="Campaign not found",
            details={"campaign_id": str(campaign_id)},
        )
    if campaign.status != "approved":
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Only approved campaigns can be exported",
            details={"campaign_id": str(campaign_id), "status": campaign.status},
        )

    batch = db.execute(
        select(UploadBatch).where(UploadBatch.id == campaign.batch_id)
    ).scalar_one()
    mv = (
        db.execute(select(ModelVersion).where(ModelVersion.id == batch.model_version_id))
        .scalar_one_or_none()
        if batch.model_version_id is not None
        else None
    )

    # Read ONLY campaign-owned snapshot actions and frozen assignments (never live action_catalog).
    actions = (
        db.execute(
            select(CampaignAction)
            .where(CampaignAction.campaign_id == campaign.id)
            .order_by(CampaignAction.name.asc(), CampaignAction.id.asc())
        )
        .scalars()
        .all()
    )
    action_map = {a.id: a for a in actions}

    rows = db.execute(
        select(CampaignAssignment, Customer.external_id)
        .join(Customer, Customer.id == CampaignAssignment.customer_id)
        .where(CampaignAssignment.campaign_id == campaign.id)
        .order_by(CampaignAssignment.rank.asc())
    ).all()

    write_audit_log(
        db,
        user_id=user.id,
        action="campaign.export",
        entity_type="campaign",
        entity_id=str(campaign.id),
        payload={
            "revision": campaign.revision,
            "selection_run_id": (
                str(campaign.selection_run_id) if campaign.selection_run_id else None
            ),
            "approved_input_hash": campaign.approved_input_hash,
            "row_count": len(rows),
        },
    )
    db.commit()

    totals = _compute_totals_from_stored_rows(
        budget=Decimal(campaign.budget),
        actions=actions,
        assignments=[assignment for assignment, _ in rows],
    )

    approved_at_iso = campaign.approved_at.isoformat() if campaign.approved_at else ""
    min_prob_str = _fmt_dec(Decimal(campaign.min_probability), 3)
    csv_rows: list[list[object]] = [
        ["Campaign ID", str(campaign.id), "Calculated scenario"],
        ["Campaign Name", campaign.name, "Calculated scenario"],
        ["Status", campaign.status, "Calculated scenario"],
        ["Batch ID", str(campaign.batch_id), "Predicted"],
        ["Model Version", mv.version if mv else "unknown", "Predicted"],
        ["Approved At (UTC)", approved_at_iso, "Calculated scenario"],
        ["Approved Input Hash", campaign.approved_input_hash or "", "Calculated scenario"],
        ["Budget (USD)", _fmt_dec(Decimal(campaign.budget), 2), "Calculated scenario"],
        ["Margin", _fmt_dec(Decimal(campaign.margin), 3), "Assumed, not measured"],
        ["Horizon Months", str(campaign.horizon_months), "Assumed, not measured"],
        ["Minimum Churn Probability", min_prob_str, "Assumed, not measured"],
        ["Assumptions Note", campaign.assumptions_note or "", "Assumed, not measured"],
        ["Targeted Customers", str(totals["targeted_customers"]), "Calculated scenario"],
        ["Total Spend (USD)", totals["total_cost"], "Calculated scenario"],
        ["Remaining Budget (USD)", totals["remaining_budget"], "Calculated scenario"],
        ["Expected Net Gain (USD)", totals["expected_net_gain"], "Calculated scenario"],
        ["Expected Saved Customers", totals["expected_saved_customers"], "Calculated scenario"],
    ]

    for action in actions:
        cap_label = "unlimited" if action.max_customers is None else str(action.max_customers)
        csv_rows.append(
            [
                "Action Snapshot Name",
                action.name,
                "Assumed, not measured",
            ]
        )
        csv_rows.append(
            [
                "Action Snapshot Terms",
                (
                    f"cost=${_fmt_dec(Decimal(action.cost_per_customer), 2)}; "
                    f"assumed_save_rate={_fmt_dec(Decimal(action.assumed_save_rate), 3)}; "
                    f"max_customers={cap_label}"
                ),
                "Assumed, not measured",
            ]
        )

    csv_rows.append([])
    csv_rows.append(
        [
            "rank",
            "customer_external_id",
            "action_name",
            "churn_probability",
            "assumed_save_rate",
            "customer_value",
            "action_cost",
            "expected_gain",
            "expected_saved",
        ]
    )

    for assignment, external_id in rows:
        action = action_map[assignment.campaign_action_id]
        expected_saved = quantize_saved_customers(
            Decimal(assignment.probability) * Decimal(action.assumed_save_rate)
        )
        csv_rows.append(
            [
                assignment.rank,
                external_id,
                action.name,
                _fmt_dec(Decimal(assignment.probability), 5),
                _fmt_dec(Decimal(action.assumed_save_rate), 3),
                _fmt_dec(Decimal(assignment.customer_value), 2),
                _fmt_dec(Decimal(assignment.cost), 2),
                _fmt_dec(Decimal(assignment.expected_gain), 2),
                _fmt_dec(expected_saved, 4),
            ]
        )

    content = render_csv_rows(["Assumption / Metadata Field", "Value", "Evidence Label"], csv_rows)
    filename = f"campaign-{campaign.id}-approved.csv"
    return filename, content
