"""Pydantic schemas for customer explorer and customer profile endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

RiskTier = Literal["high", "medium", "low"]


class ShapFactorItem(BaseModel):
    """Single raw-score (log-odds) contribution entry."""

    feature: str
    value: str | int | float
    shap: float


class CustomerListItem(BaseModel):
    """Paginated row in customer explorer."""

    id: uuid.UUID
    batch_id: uuid.UUID
    external_id: str
    contract: str | None
    tenure: int | None
    internet_service: str | None
    payment_method: str | None
    monthly_charges: float | None
    total_charges: float | None
    churn_probability: float
    risk_tier: RiskTier
    revenue_at_risk: float
    top_factors: list[ShapFactorItem]


class CustomerListResponse(BaseModel):
    """Paginated customer explorer response."""

    items: list[CustomerListItem]
    total: int
    page: int
    page_size: int


class BatchAppearanceItem(BaseModel):
    """Matching external_id appearance in an uploaded batch (not a behavioral timeline)."""

    customer_id: uuid.UUID
    batch_id: uuid.UUID
    filename: str
    batch_status: str
    created_at: datetime
    model_version: str | None
    churn_probability: float | None
    risk_tier: RiskTier | None


class CustomerProfileResponse(BaseModel):
    """Full customer attributes, prediction summary, and appearances across uploaded batches."""

    id: uuid.UUID
    batch_id: uuid.UUID
    external_id: str
    gender: str | None
    senior_citizen: int | None
    partner: str | None
    dependents: str | None
    tenure: int | None
    phone_service: str | None
    multiple_lines: str | None
    internet_service: str | None
    online_security: str | None
    online_backup: str | None
    device_protection: str | None
    tech_support: str | None
    streaming_tv: str | None
    streaming_movies: str | None
    contract: str | None
    paperless_billing: str | None
    payment_method: str | None
    monthly_charges: float | None
    total_charges: float | None
    churn_label: bool | None
    model_version: str
    churn_probability: float
    raw_score: float
    risk_tier: RiskTier
    revenue_at_risk: float
    scored_at: datetime
    top_factors: list[ShapFactorItem]
    appearances_label: str = "Appearances across uploaded batches"
    appearances_across_batches: list[BatchAppearanceItem]
