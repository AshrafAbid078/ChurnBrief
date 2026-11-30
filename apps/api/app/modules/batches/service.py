"""Read-only batch listing, detail, and SQL aggregate summary service."""

from __future__ import annotations

import uuid

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.batches.schemas import (
    BatchItemResponse,
    BatchListResponse,
    BatchSegmentsResponse,
    BatchSummaryResponse,
    ContractExposureItem,
    CustomerSegmentItem,
    HistogramBin,
    RiskThresholds,
    SegmentCampaignPrefill,
    SegmentExplorerFilters,
    TierCounts,
    TopRiskCustomerItem,
)
from app.modules.customers.models import Customer, Prediction
from app.modules.scoring.service import compute_risk_tier, count_batch_predictions


def _to_batch_item(
    db: Session,
    batch: UploadBatch,
    model_version_str: str | None,
) -> BatchItemResponse:
    scored_count = (
        count_batch_predictions(db, batch_id=batch.id, model_version_id=batch.model_version_id)
        if batch.model_version_id is not None
        else 0
    )
    return BatchItemResponse(
        id=batch.id,
        filename=batch.filename,
        status=batch.status,
        row_count=batch.row_count,
        scored_count=scored_count,
        error_count=batch.error_count,
        model_version_id=batch.model_version_id,
        model_version=model_version_str,
        scoring_attempt=batch.scoring_attempt,
        error_code=batch.error_code,
        error_message=batch.error_message,
        created_at=batch.created_at,
        started_at=batch.started_at,
        completed_at=batch.completed_at,
    )


def list_batches(
    db: Session, *, page: int, page_size: int, status: str | None = None
) -> BatchListResponse:
    """Return paginated batches ordered newest first."""
    filters = [UploadBatch.status == status] if status is not None else []
    total = int(db.execute(select(func.count(UploadBatch.id)).where(*filters)).scalar_one() or 0)
    rows = db.execute(
        select(UploadBatch, ModelVersion.version)
        .outerjoin(ModelVersion, UploadBatch.model_version_id == ModelVersion.id)
        .where(*filters)
        .order_by(UploadBatch.created_at.desc(), UploadBatch.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [_to_batch_item(db, batch, mv_ver) for batch, mv_ver in rows]
    return BatchListResponse(items=items, total=total, page=page, page_size=page_size)


def get_batch_detail(db: Session, *, batch_id: uuid.UUID) -> BatchItemResponse:
    """Return status, authoritative scored count, and pinned model version for one batch."""
    row = db.execute(
        select(UploadBatch, ModelVersion.version)
        .outerjoin(ModelVersion, UploadBatch.model_version_id == ModelVersion.id)
        .where(UploadBatch.id == batch_id)
    ).one_or_none()
    if row is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Batch not found")
    batch, mv_ver = row
    return _to_batch_item(db, batch, mv_ver)


def get_batch_summary(
    db: Session,
    *,
    batch_id: uuid.UUID,
    settings: Settings,
) -> BatchSummaryResponse:
    """Compute dashboard KPIs, histogram, tiers, and contract exposure in SQL."""
    row = db.execute(
        select(UploadBatch, ModelVersion.version)
        .outerjoin(ModelVersion, UploadBatch.model_version_id == ModelVersion.id)
        .where(UploadBatch.id == batch_id)
    ).one_or_none()
    if row is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Batch not found")

    batch, mv_ver = row
    if batch.status != "completed" or batch.model_version_id is None or mv_ver is None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message=f"Batch summary is unavailable while status is {batch.status!r}",
        )

    high_t = settings.risk_high_threshold
    med_t = settings.risk_medium_threshold
    exposure_expr = Prediction.churn_probability * Customer.monthly_charges * 12

    kpi_row = db.execute(
        select(
            func.count(Customer.id),
            func.coalesce(func.avg(Prediction.churn_probability), 0.0),
            func.coalesce(func.sum(exposure_expr), 0.0),
            func.coalesce(
                func.sum(case((Prediction.churn_probability >= high_t, 1), else_=0)), 0
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Prediction.churn_probability >= med_t)
                            & (Prediction.churn_probability < high_t),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(case((Prediction.churn_probability < med_t, 1), else_=0)), 0
            ),
        )
        .join(Prediction, Prediction.customer_id == Customer.id)
        .where(
            Customer.batch_id == batch.id,
            Prediction.model_version_id == batch.model_version_id,
        )
    ).one()

    total_customers = int(kpi_row[0] or 0)
    avg_prob = float(kpi_row[1] or 0.0)
    total_rar = float(kpi_row[2] or 0.0)
    high_count = int(kpi_row[3] or 0)
    med_count = int(kpi_row[4] or 0)
    low_count = int(kpi_row[5] or 0)

    # 10 uniform bins [0.0, 0.1), ..., [0.9, 1.0]
    bin_idx_expr = func.least(
        func.floor(Prediction.churn_probability * 10),
        9,
    )
    hist_rows = db.execute(
        select(bin_idx_expr.label("bin_idx"), func.count(Customer.id))
        .join(Prediction, Prediction.customer_id == Customer.id)
        .where(
            Customer.batch_id == batch.id,
            Prediction.model_version_id == batch.model_version_id,
        )
        .group_by("bin_idx")
    ).all()
    bin_counts = {int(b): int(cnt) for b, cnt in hist_rows}
    histogram = [
        HistogramBin(
            bin_start=round(i * 0.1, 1),
            bin_end=round((i + 1) * 0.1, 1),
            count=bin_counts.get(i, 0),
        )
        for i in range(10)
    ]

    contract_rows = db.execute(
        select(
            Customer.contract,
            func.count(Customer.id),
            func.coalesce(
                func.sum(case((Prediction.churn_probability >= high_t, 1), else_=0)), 0
            ),
            func.coalesce(func.avg(Prediction.churn_probability), 0.0),
            func.coalesce(func.sum(exposure_expr), 0.0),
        )
        .join(Prediction, Prediction.customer_id == Customer.id)
        .where(
            Customer.batch_id == batch.id,
            Prediction.model_version_id == batch.model_version_id,
        )
        .group_by(Customer.contract)
        .order_by(func.sum(exposure_expr).desc())
    ).all()
    by_contract = [
        ContractExposureItem(
            contract=str(contract or "Unknown"),
            customer_count=int(cnt),
            high_risk_count=int(hr),
            avg_probability=float(avg_p),
            revenue_at_risk=float(rar),
        )
        for contract, cnt, hr, avg_p, rar in contract_rows
    ]

    top_rows = db.execute(
        select(Customer, Prediction)
        .join(Prediction, Prediction.customer_id == Customer.id)
        .where(
            Customer.batch_id == batch.id,
            Prediction.model_version_id == batch.model_version_id,
            Prediction.churn_probability >= high_t,
        )
        .order_by(Prediction.churn_probability.desc(), Customer.external_id.asc())
        .limit(10)
    ).all()
    top_customers = [
        TopRiskCustomerItem(
            id=cust.id,
            external_id=cust.external_id,
            contract=str(cust.contract or ""),
            tenure=int(cust.tenure or 0),
            monthly_charges=float(cust.monthly_charges or 0),
            churn_probability=float(pred.churn_probability),
            risk_tier=compute_risk_tier(pred.churn_probability, settings),
            revenue_at_risk=float(pred.churn_probability) * float(cust.monthly_charges or 0) * 12.0,
        )
        for cust, pred in top_rows
    ]

    return BatchSummaryResponse(
        batch_id=batch.id,
        filename=batch.filename,
        model_version=mv_ver,
        total_customers=total_customers,
        avg_churn_probability=avg_prob,
        high_risk_count=high_count,
        medium_risk_count=med_count,
        low_risk_count=low_count,
        total_revenue_at_risk=total_rar,
        tier_counts=TierCounts(high=high_count, medium=med_count, low=low_count),
        thresholds=RiskThresholds(high=high_t, medium=med_t),
        histogram=histogram,
        revenue_at_risk_by_contract=by_contract,
        top_high_risk_customers=top_customers,
    )


def get_batch_segments(
    db: Session,
    *,
    batch_id: uuid.UUID,
    settings: Settings,
) -> BatchSegmentsResponse:
    """Compute named descriptive customer segments by contract, tenure, and predicted risk."""
    row = db.execute(
        select(UploadBatch, ModelVersion.version)
        .outerjoin(ModelVersion, UploadBatch.model_version_id == ModelVersion.id)
        .where(UploadBatch.id == batch_id)
    ).one_or_none()
    if row is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Batch not found")

    batch, mv_ver = row
    if batch.status != "completed" or batch.model_version_id is None or mv_ver is None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message=f"Customer segments are unavailable while batch status is {batch.status!r}",
        )

    high_t = settings.risk_high_threshold
    med_t = settings.risk_medium_threshold
    exposure_expr = Prediction.churn_probability * Customer.monthly_charges * 12

    segment_expr = case(
        (
            (Prediction.churn_probability >= high_t)
            & (Customer.contract == "Month-to-month")
            & (Customer.tenure <= 12),
            "high_risk_mtm_early",
        ),
        (
            (Prediction.churn_probability >= high_t)
            & (Customer.contract == "Month-to-month")
            & (Customer.tenure > 12),
            "high_risk_mtm_tenured",
        ),
        (
            Prediction.churn_probability >= high_t,
            "high_risk_annual",
        ),
        (
            (Prediction.churn_probability >= med_t)
            & (Customer.contract == "Month-to-month"),
            "medium_risk_mtm",
        ),
        (
            Prediction.churn_probability >= med_t,
            "medium_risk_annual",
        ),
        else_="low_risk_base",
    )

    agg_rows = db.execute(
        select(
            segment_expr.label("seg_key"),
            func.count(Customer.id),
            func.coalesce(func.avg(Prediction.churn_probability), 0.0),
            func.coalesce(func.avg(Customer.monthly_charges), 0.0),
            func.coalesce(func.avg(Customer.tenure), 0.0),
            func.coalesce(func.sum(exposure_expr), 0.0),
        )
        .join(Prediction, Prediction.customer_id == Customer.id)
        .where(
            Customer.batch_id == batch.id,
            Prediction.model_version_id == batch.model_version_id,
        )
        .group_by("seg_key")
    ).all()

    stats_by_key = {
        str(seg_key): (
            int(cnt or 0),
            float(avg_p or 0.0),
            float(avg_mc or 0.0),
            float(avg_ten or 0.0),
            float(rar or 0.0),
        )
        for seg_key, cnt, avg_p, avg_mc, avg_ten, rar in agg_rows
    }
    total_customers = sum(item[0] for item in stats_by_key.values())
    total_rar = sum(item[4] for item in stats_by_key.values())

    definitions: list[
        tuple[str, str, str, SegmentExplorerFilters, SegmentCampaignPrefill]
    ] = [
        (
            "high_risk_mtm_early",
            "High-Risk Early Month-to-Month",
            (
                f"Month-to-month customers with tenure <= 12 months and "
                f"predicted risk >= {high_t:.0%}."
            ),
            SegmentExplorerFilters(
                batch_id=batch.id,
                tier="high",
                contract="Month-to-month",
                min_tenure=0,
                max_tenure=12,
            ),
            SegmentCampaignPrefill(
                batch_id=batch.id,
                name="High-Risk Early Month-to-Month Plan",
                min_probability=high_t,
                eligibility=[
                    {"field": "Contract", "op": "eq", "value": "Month-to-month"},
                    {"field": "tenure", "op": "lte", "value": 12},
                ],
            ),
        ),
        (
            "high_risk_mtm_tenured",
            "High-Risk Established Month-to-Month",
            (
                f"Month-to-month customers with tenure >= 13 months and "
                f"predicted risk >= {high_t:.0%}."
            ),
            SegmentExplorerFilters(
                batch_id=batch.id,
                tier="high",
                contract="Month-to-month",
                min_tenure=13,
                max_tenure=None,
            ),
            SegmentCampaignPrefill(
                batch_id=batch.id,
                name="High-Risk Established Month-to-Month Plan",
                min_probability=high_t,
                eligibility=[
                    {"field": "Contract", "op": "eq", "value": "Month-to-month"},
                    {"field": "tenure", "op": "gte", "value": 13},
                ],
            ),
        ),
        (
            "high_risk_annual",
            "High-Risk Annual & Two-Year",
            f"One-year or two-year contract customers with predicted risk >= {high_t:.0%}.",
            SegmentExplorerFilters(
                batch_id=batch.id,
                tier="high",
                contract="One year,Two year",
                min_tenure=None,
                max_tenure=None,
            ),
            SegmentCampaignPrefill(
                batch_id=batch.id,
                name="High-Risk Annual & Two-Year Plan",
                min_probability=high_t,
                eligibility=[
                    {"field": "Contract", "op": "in", "value": ["One year", "Two year"]},
                ],
            ),
        ),
        (
            "medium_risk_mtm",
            "Medium-Risk Month-to-Month",
            (
                f"Month-to-month customers with predicted risk between "
                f"{med_t:.0%} and {high_t:.0%}."
            ),
            SegmentExplorerFilters(
                batch_id=batch.id,
                tier="medium",
                contract="Month-to-month",
                min_tenure=None,
                max_tenure=None,
            ),
            SegmentCampaignPrefill(
                batch_id=batch.id,
                name="Medium-Risk Month-to-Month Plan",
                min_probability=med_t,
                eligibility=[
                    {"field": "Contract", "op": "eq", "value": "Month-to-month"},
                    {"field": "probability", "op": "between", "value": [med_t, high_t]},
                ],
            ),
        ),
        (
            "medium_risk_annual",
            "Medium-Risk Annual & Two-Year",
            (
                f"One-year or two-year contract customers with predicted risk between "
                f"{med_t:.0%} and {high_t:.0%}."
            ),
            SegmentExplorerFilters(
                batch_id=batch.id,
                tier="medium",
                contract="One year,Two year",
                min_tenure=None,
                max_tenure=None,
            ),
            SegmentCampaignPrefill(
                batch_id=batch.id,
                name="Medium-Risk Annual & Two-Year Plan",
                min_probability=med_t,
                eligibility=[
                    {"field": "Contract", "op": "in", "value": ["One year", "Two year"]},
                    {"field": "probability", "op": "between", "value": [med_t, high_t]},
                ],
            ),
        ),
        (
            "low_risk_base",
            "Low-Risk Stable Base",
            f"Customers across all contracts with predicted churn risk below {med_t:.0%}.",
            SegmentExplorerFilters(
                batch_id=batch.id,
                tier="low",
                contract=None,
                min_tenure=None,
                max_tenure=None,
            ),
            SegmentCampaignPrefill(
                batch_id=batch.id,
                name="Low-Risk Stable Base Plan",
                min_probability=0.0,
                eligibility=[
                    {"field": "probability", "op": "lte", "value": med_t},
                ],
            ),
        ),
    ]

    segments: list[CustomerSegmentItem] = []
    for key, name, description, explorer_filters, campaign_prefill in definitions:
        cnt, avg_p, avg_mc, avg_ten, rar = stats_by_key.get(key, (0, 0.0, 0.0, 0.0, 0.0))
        segments.append(
            CustomerSegmentItem(
                key=key,
                name=name,
                description=description,
                customer_count=cnt,
                share_of_batch=(cnt / total_customers) if total_customers > 0 else 0.0,
                avg_probability=avg_p,
                avg_monthly_charges=avg_mc,
                avg_tenure=avg_ten,
                annualized_revenue_exposure=rar,
                explorer_filters=explorer_filters,
                campaign_prefill=campaign_prefill,
            )
        )

    return BatchSegmentsResponse(
        batch_id=batch.id,
        filename=batch.filename,
        model_version=mv_ver,
        total_customers=total_customers,
        total_revenue_at_risk=total_rar,
        thresholds=RiskThresholds(high=high_t, medium=med_t),
        segments=segments,
    )
