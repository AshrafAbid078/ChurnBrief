"""Customer explorer and profile query service (strictly batch-scoped)."""

from __future__ import annotations

import uuid
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.customers.models import Customer, Prediction
from app.modules.customers.schemas import (
    BatchAppearanceItem,
    CustomerListItem,
    CustomerListResponse,
    CustomerProfileResponse,
    ShapFactorItem,
)
from app.modules.scoring.service import compute_risk_tier

SortOption = Literal[
    "probability_desc",
    "probability_asc",
    "monthly_charges_desc",
    "tenure_asc",
    "external_id_asc",
]


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_customers(
    db: Session,
    *,
    batch_id: uuid.UUID,
    settings: Settings,
    tier: Literal["high", "medium", "low"] | None = None,
    contract: str | None = None,
    min_tenure: int | None = None,
    max_tenure: int | None = None,
    search: str | None = None,
    sort: SortOption = "probability_desc",
    page: int = 1,
    page_size: int = 25,
) -> CustomerListResponse:
    """List scored customers for one batch with tier/contract/search filters and sorting."""
    batch = db.get(UploadBatch, batch_id)
    if batch is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Batch not found")
    if batch.model_version_id is None:
        return CustomerListResponse(items=[], total=0, page=page, page_size=page_size)

    filters = [
        Customer.batch_id == batch.id,
        Prediction.model_version_id == batch.model_version_id,
    ]

    high_t = settings.risk_high_threshold
    med_t = settings.risk_medium_threshold
    if tier == "high":
        filters.append(Prediction.churn_probability >= high_t)
    elif tier == "medium":
        filters.append(
            (Prediction.churn_probability >= med_t) & (Prediction.churn_probability < high_t)
        )
    elif tier == "low":
        filters.append(Prediction.churn_probability < med_t)

    if contract:
        parts = [c.strip() for c in contract.split(",") if c.strip()]
        if len(parts) == 1:
            filters.append(Customer.contract == parts[0])
        elif len(parts) > 1:
            filters.append(Customer.contract.in_(parts))

    if min_tenure is not None:
        filters.append(Customer.tenure >= min_tenure)
    if max_tenure is not None:
        filters.append(Customer.tenure <= max_tenure)

    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        filters.append(Customer.external_id.ilike(pattern, escape="\\"))

    order_map = {
        "probability_desc": (Prediction.churn_probability.desc(), Customer.external_id.asc()),
        "probability_asc": (Prediction.churn_probability.asc(), Customer.external_id.asc()),
        "monthly_charges_desc": (Customer.monthly_charges.desc(), Customer.external_id.asc()),
        "tenure_asc": (Customer.tenure.asc(), Customer.external_id.asc()),
        "external_id_asc": (Customer.external_id.asc(),),
    }

    total = int(
        db.execute(
            select(func.count(Customer.id))
            .join(Prediction, Prediction.customer_id == Customer.id)
            .where(*filters)
        ).scalar_one()
        or 0
    )

    rows = db.execute(
        select(Customer, Prediction)
        .join(Prediction, Prediction.customer_id == Customer.id)
        .where(*filters)
        .order_by(*order_map[sort])
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        CustomerListItem(
            id=cust.id,
            batch_id=cust.batch_id,
            external_id=cust.external_id,
            contract=cust.contract,
            tenure=cust.tenure,
            internet_service=cust.internet_service,
            payment_method=cust.payment_method,
            monthly_charges=(
                float(cust.monthly_charges) if cust.monthly_charges is not None else None
            ),
            total_charges=float(cust.total_charges) if cust.total_charges is not None else None,
            churn_probability=float(pred.churn_probability),
            risk_tier=compute_risk_tier(pred.churn_probability, settings),
            revenue_at_risk=float(pred.churn_probability) * float(cust.monthly_charges or 0) * 12.0,
            top_factors=[ShapFactorItem(**f) for f in (pred.top_factors or [])],
        )
        for cust, pred in rows
    ]
    return CustomerListResponse(items=items, total=total, page=page, page_size=page_size)


def get_customer_profile(
    db: Session,
    *,
    customer_id: uuid.UUID,
    settings: Settings,
) -> CustomerProfileResponse:
    """Return full customer attributes, pinned prediction, and cross-batch appearances."""
    row = db.execute(
        select(Customer, UploadBatch, ModelVersion.version, Prediction)
        .join(UploadBatch, UploadBatch.id == Customer.batch_id)
        .outerjoin(ModelVersion, ModelVersion.id == UploadBatch.model_version_id)
        .outerjoin(
            Prediction,
            (Prediction.customer_id == Customer.id)
            & (Prediction.model_version_id == UploadBatch.model_version_id),
        )
        .where(Customer.id == customer_id)
    ).one_or_none()

    if row is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Customer not found")

    cust, _batch, mv_version, pred = row
    if pred is None or mv_version is None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Customer has not been scored under the batch's pinned model version yet",
        )

    appearances_rows = db.execute(
        select(Customer, UploadBatch, ModelVersion.version, Prediction.churn_probability)
        .join(UploadBatch, UploadBatch.id == Customer.batch_id)
        .outerjoin(ModelVersion, ModelVersion.id == UploadBatch.model_version_id)
        .outerjoin(
            Prediction,
            (Prediction.customer_id == Customer.id)
            & (Prediction.model_version_id == UploadBatch.model_version_id),
        )
        .where(Customer.external_id == cust.external_id)
        .order_by(UploadBatch.created_at.desc())
    ).all()

    appearances = [
        BatchAppearanceItem(
            customer_id=c.id,
            batch_id=b.id,
            filename=b.filename,
            batch_status=b.status,
            created_at=b.created_at,
            model_version=ver,
            churn_probability=float(prob) if prob is not None else None,
            risk_tier=compute_risk_tier(prob, settings) if prob is not None else None,
        )
        for c, b, ver, prob in appearances_rows
    ]

    monthly = float(cust.monthly_charges) if cust.monthly_charges is not None else None
    total_ch = float(cust.total_charges) if cust.total_charges is not None else None
    prob_float = float(pred.churn_probability)

    return CustomerProfileResponse(
        id=cust.id,
        batch_id=cust.batch_id,
        external_id=cust.external_id,
        gender=cust.gender,
        senior_citizen=cust.senior_citizen,
        partner=cust.partner,
        dependents=cust.dependents,
        tenure=cust.tenure,
        phone_service=cust.phone_service,
        multiple_lines=cust.multiple_lines,
        internet_service=cust.internet_service,
        online_security=cust.online_security,
        online_backup=cust.online_backup,
        device_protection=cust.device_protection,
        tech_support=cust.tech_support,
        streaming_tv=cust.streaming_tv,
        streaming_movies=cust.streaming_movies,
        contract=cust.contract,
        paperless_billing=cust.paperless_billing,
        payment_method=cust.payment_method,
        monthly_charges=monthly,
        total_charges=total_ch,
        churn_label=cust.churn_label,
        model_version=mv_version,
        churn_probability=prob_float,
        raw_score=float(pred.raw_score),
        risk_tier=compute_risk_tier(pred.churn_probability, settings),
        revenue_at_risk=prob_float * float(monthly or 0.0) * 12.0,
        scored_at=pred.scored_at,
        top_factors=[ShapFactorItem(**f) for f in (pred.top_factors or [])],
        appearances_across_batches=appearances,
    )
