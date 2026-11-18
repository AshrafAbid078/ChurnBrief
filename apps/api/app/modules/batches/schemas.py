"""Pydantic schemas for batches list, detail, and summary KPIs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class BatchItemResponse(BaseModel):
    """Summary row for one uploaded CSV batch."""

    id: uuid.UUID
    filename: str
    status: str
    row_count: int | None
    scored_count: int
    error_count: int
    model_version_id: uuid.UUID | None
    model_version: str | None
    scoring_attempt: int
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class BatchListResponse(BaseModel):
    """Paginated batch list."""

    items: list[BatchItemResponse]
    total: int
    page: int
    page_size: int


class HistogramBin(BaseModel):
    """Single probability histogram bin."""

    bin_start: float
    bin_end: float
    count: int


class ContractExposureItem(BaseModel):
    """Annualized revenue exposure aggregated by contract type."""

    contract: str
    customer_count: int
    high_risk_count: int
    avg_probability: float
    revenue_at_risk: float


class TopRiskCustomerItem(BaseModel):
    """High-risk customer preview row shown on dashboard."""

    id: uuid.UUID
    external_id: str
    contract: str
    tenure: int
    monthly_charges: float
    churn_probability: float
    risk_tier: Literal["high", "medium", "low"]
    revenue_at_risk: float


class TierCounts(BaseModel):
    """Customer counts per computed risk tier."""

    high: int
    medium: int
    low: int


class RiskThresholds(BaseModel):
    """Configured risk-tier probability cutoffs."""

    high: float
    medium: float


class BatchSummaryResponse(BaseModel):
    """Dashboard KPIs, probability histogram, tier breakdown, and contract exposure."""

    batch_id: uuid.UUID
    filename: str
    model_version: str
    total_customers: int
    avg_churn_probability: float
    high_risk_count: int
    medium_risk_count: int
    low_risk_count: int
    total_revenue_at_risk: float
    revenue_exposure_horizon_months: int = 12
    revenue_exposure_label: str = "Annualized revenue exposure (Predicted)"
    tier_counts: TierCounts
    thresholds: RiskThresholds
    histogram: list[HistogramBin]
    revenue_at_risk_by_contract: list[ContractExposureItem]
    top_high_risk_customers: list[TopRiskCustomerItem]


class ValidationErrorItemSchema(BaseModel):
    """Single validation error item reported for an invalid CSV upload."""

    row: int | None
    column: str
    message: str


class BatchUploadResponse(BatchItemResponse):
    """Accepted batch response returned after upload or failed-batch retry."""

    batch_id: uuid.UUID
    dispatched: bool
    notice: str | None = None


class BatchErrorReportResponse(BaseModel):
    """Bounded validation error report returned by GET /batches/{id}/errors."""

    batch_id: uuid.UUID
    filename: str
    status: str
    error_count: int
    errors: list[ValidationErrorItemSchema]
