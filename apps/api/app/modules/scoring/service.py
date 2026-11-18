"""Shared scoring chunk service, risk-tier helper, and current-model metadata service."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, ErrorCode
from app.ml_runtime.loader import LoadedModelBundle
from app.ml_runtime.predictor import predict
from app.ml_runtime.shap_service import top_factors
from app.modules.batches.models import ModelVersion
from app.modules.customers.models import Customer, Prediction
from app.modules.scoring.schemas import ModelInfoResponse

RiskTier = Literal["high", "medium", "low"]

MODEL_LIMITATIONS: list[str] = [
    (
        "Trained on the classic IBM Telco benchmark (7,043 rows), a single static snapshot "
        "with no timestamps."
    ),
    (
        "Evaluation uses a stratified random 80/20 split; there is no temporal validation "
        "or real production drift."
    ),
    (
        "Predicted probabilities reflect observational churn risk only and do not measure "
        "causal treatment effects."
    ),
    (
        "SHAP values represent contributions to the raw model score (log-odds), "
        "not percentage-point changes."
    ),
]


def compute_risk_tier(probability: Decimal | float, settings: Settings) -> RiskTier:
    """Compute risk tier dynamically from probability and configured thresholds."""
    prob = float(probability)
    if prob >= settings.risk_high_threshold:
        return "high"
    if prob >= settings.risk_medium_threshold:
        return "medium"
    return "low"


def customers_to_dataframe(customers: Sequence[Customer]) -> pd.DataFrame:
    """Convert ORM Customer records into the canonical Telco input DataFrame."""
    rows = [
        {
            "customerID": c.external_id,
            "gender": c.gender,
            "SeniorCitizen": c.senior_citizen,
            "Partner": c.partner,
            "Dependents": c.dependents,
            "tenure": c.tenure,
            "PhoneService": c.phone_service,
            "MultipleLines": c.multiple_lines,
            "InternetService": c.internet_service,
            "OnlineSecurity": c.online_security,
            "OnlineBackup": c.online_backup,
            "DeviceProtection": c.device_protection,
            "TechSupport": c.tech_support,
            "StreamingTV": c.streaming_tv,
            "StreamingMovies": c.streaming_movies,
            "Contract": c.contract,
            "PaperlessBilling": c.paperless_billing,
            "PaymentMethod": c.payment_method,
            "MonthlyCharges": c.monthly_charges,
            "TotalCharges": c.total_charges,
        }
        for c in customers
    ]
    return pd.DataFrame(rows)


def _quantize_prob(prob: float) -> Decimal:
    clamped = min(max(float(prob), 0.0), 1.0)
    return Decimal(str(clamped)).quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)


def score_batch_chunk(
    db: Session,
    *,
    bundle: LoadedModelBundle,
    model_version_id: uuid.UUID,
    customers: Sequence[Customer],
) -> int:
    """Score a chunk of customers with the pinned bundle and upsert predictions idempotently."""
    if not customers:
        return 0

    chunk_df = customers_to_dataframe(customers)
    preds_df = predict(bundle, chunk_df)
    factors_list = top_factors(bundle, chunk_df, k=5)

    now = datetime.now(UTC)
    values = []
    for idx, customer in enumerate(customers):
        prob_dec = _quantize_prob(float(preds_df["churn_probability"].iloc[idx]))
        raw_val = float(preds_df["raw_score"].iloc[idx])
        values.append(
            {
                "customer_id": customer.id,
                "model_version_id": model_version_id,
                "churn_probability": prob_dec,
                "raw_score": raw_val,
                "top_factors": factors_list[idx],
                "scored_at": now,
            }
        )

    stmt = pg_insert(Prediction).values(values)
    upsert_stmt = stmt.on_conflict_do_update(
        index_elements=["customer_id", "model_version_id"],
        set_={
            "churn_probability": stmt.excluded.churn_probability,
            "raw_score": stmt.excluded.raw_score,
            "top_factors": stmt.excluded.top_factors,
            "scored_at": stmt.excluded.scored_at,
        },
    )
    db.execute(upsert_stmt)
    return len(values)


def count_batch_predictions(
    db: Session,
    *,
    batch_id: uuid.UUID,
    model_version_id: uuid.UUID,
) -> int:
    """Authoritative distinct scored-customer count for a batch and its pinned model version."""
    count = db.execute(
        select(func.count(func.distinct(Prediction.customer_id)))
        .join(Customer, Prediction.customer_id == Customer.id)
        .where(
            Customer.batch_id == batch_id,
            Prediction.model_version_id == model_version_id,
        )
    ).scalar_one()
    return int(count or 0)


def get_current_model_info(
    db: Session,
    *,
    bundle: LoadedModelBundle | None,
) -> ModelInfoResponse:
    """Return metadata, metrics, global SHAP, and limitations for the current model."""
    mv = db.execute(
        select(ModelVersion).where(ModelVersion.is_current.is_(True))
    ).scalar_one_or_none()
    if mv is None:
        raise AppError(
            status_code=503,
            code=ErrorCode.MODEL_UNAVAILABLE,
            message="No active current model version registered",
        )

    model_family = (
        bundle.model_family
        if bundle is not None and bundle.version == mv.version
        else mv.name.replace("churnbrief-", "")
    )
    global_shap = (
        bundle.global_shap
        if bundle is not None and bundle.version == mv.version
        else []
    )
    return ModelInfoResponse(
        id=mv.id,
        name=mv.name,
        version=mv.version,
        model_family=model_family,
        mlflow_run_id=mv.mlflow_run_id,
        data_sha256=mv.data_sha256,
        trained_at=mv.trained_at,
        feature_schema=mv.feature_schema,
        metrics=mv.metrics,
        global_shap=global_shap,
        limitations=MODEL_LIMITATIONS,
    )
