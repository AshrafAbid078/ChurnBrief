"""On-demand full SHAP explanation service."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.ml_runtime.loader import (
    LoadedModelBundle,
    ModelRuntimeError,
    load_retained_model_bundle,
)
from app.ml_runtime.shap_service import full_explanation
from app.modules.batches.models import ModelVersion, UploadBatch
from app.modules.customers.models import Customer
from app.modules.customers.schemas import ShapFactorItem
from app.modules.explain.schemas import CustomerExplanationResponse
from app.modules.scoring.service import compute_risk_tier, customers_to_dataframe


def get_customer_explanation(
    db: Session,
    *,
    customer_id: uuid.UUID,
    bundle: LoadedModelBundle | None,
    settings: Settings,
) -> CustomerExplanationResponse:
    """Compute the full raw-score SHAP vector for one customer under its pinned model."""
    row = db.execute(
        select(Customer, UploadBatch, ModelVersion.version)
        .join(UploadBatch, UploadBatch.id == Customer.batch_id)
        .outerjoin(ModelVersion, ModelVersion.id == UploadBatch.model_version_id)
        .where(Customer.id == customer_id)
    ).one_or_none()
    if row is None:
        raise AppError(status_code=404, code=ErrorCode.NOT_FOUND, message="Customer not found")

    cust, batch, mv_version = row
    if batch.model_version_id is None or mv_version is None:
        raise AppError(
            status_code=409,
            code=ErrorCode.CONFLICT,
            message="Batch has no pinned model version",
        )
    if bundle is None or bundle.version != mv_version:
        try:
            bundle = load_retained_model_bundle(settings.resolved_model_dir, mv_version)
        except (ModelRuntimeError, OSError) as exc:
            raise AppError(
                status_code=503,
                code=ErrorCode.MODEL_UNAVAILABLE,
                message=f"Verified model {mv_version!r} is unavailable for this explanation",
            ) from exc

    df = customers_to_dataframe([cust])
    exp = full_explanation(bundle, df)
    prob = float(exp["calibrated_probability"])

    return CustomerExplanationResponse(
        customer_id=cust.id,
        external_id=cust.external_id,
        batch_id=cust.batch_id,
        model_version=mv_version,
        model_family=str(exp["model_family"]),
        base_value=float(exp["base_value"]),
        raw_score=float(exp["raw_score"]),
        calibrated_probability=prob,
        risk_tier=compute_risk_tier(prob, settings),
        factors=[ShapFactorItem(**f) for f in exp["factors"]],
    )
