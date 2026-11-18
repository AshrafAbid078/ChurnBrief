"""Pydantic schemas for full customer SHAP explanation."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel

from app.modules.customers.schemas import ShapFactorItem


class CustomerExplanationResponse(BaseModel):
    """Full 22-feature raw log-odds explanation and calibrated probability."""

    customer_id: uuid.UUID
    external_id: str
    batch_id: uuid.UUID
    model_version: str
    model_family: str
    base_value: float
    raw_score: float
    calibrated_probability: float
    risk_tier: Literal["high", "medium", "low"]
    factors: list[ShapFactorItem]
    explanation_note: str = (
        "SHAP values are contributions to the raw model score (log-odds), "
        "not percentage-point changes in calibrated probability."
    )
    evidence_label: str = "Predicted"
