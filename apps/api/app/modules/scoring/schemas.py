"""Pydantic schemas for model info endpoint (/models/current)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ModelInfoResponse(BaseModel):
    """Metadata, untouched-test metrics, calibration curve, global SHAP, and limitations."""

    id: uuid.UUID
    name: str
    version: str
    model_family: str
    mlflow_run_id: str | None
    data_sha256: str
    trained_at: datetime
    feature_schema: dict[str, Any]
    metrics: dict[str, Any]
    global_shap: list[dict[str, Any]]
    limitations: list[str]
    evidence_label: str = "Predicted"
