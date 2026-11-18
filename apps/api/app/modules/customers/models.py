"""Customer and Prediction ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Customer(Base):
    """Customer record scoped to one uploaded batch."""

    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("batch_id", "external_id", name="uq_customers_batch_external_id"),
        Index("ix_customers_batch_id", "batch_id"),
        Index("ix_customers_external_id", "external_id"),
        Index("ix_customers_batch_external_id", "batch_id", "external_id"),
        CheckConstraint(
            "senior_citizen IS NULL OR senior_citizen IN (0, 1)",
            name="ck_customers_senior_citizen",
        ),
        CheckConstraint(
            "tenure IS NULL OR (tenure >= 0 AND tenure <= 120)",
            name="ck_customers_tenure",
        ),
        CheckConstraint(
            "monthly_charges IS NULL OR monthly_charges >= 0",
            name="ck_customers_monthly_charges",
        ),
        CheckConstraint(
            "total_charges IS NULL OR total_charges >= 0",
            name="ck_customers_total_charges",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("upload_batches.id", ondelete="CASCADE"), nullable=False
    )
    external_id: Mapped[str] = mapped_column(Text, nullable=False)
    gender: Mapped[str | None] = mapped_column(Text, nullable=True)
    senior_citizen: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    partner: Mapped[str | None] = mapped_column(Text, nullable=True)
    dependents: Mapped[str | None] = mapped_column(Text, nullable=True)
    tenure: Mapped[int | None] = mapped_column(Integer, nullable=True)
    phone_service: Mapped[str | None] = mapped_column(Text, nullable=True)
    multiple_lines: Mapped[str | None] = mapped_column(Text, nullable=True)
    internet_service: Mapped[str | None] = mapped_column(Text, nullable=True)
    online_security: Mapped[str | None] = mapped_column(Text, nullable=True)
    online_backup: Mapped[str | None] = mapped_column(Text, nullable=True)
    device_protection: Mapped[str | None] = mapped_column(Text, nullable=True)
    tech_support: Mapped[str | None] = mapped_column(Text, nullable=True)
    streaming_tv: Mapped[str | None] = mapped_column(Text, nullable=True)
    streaming_movies: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract: Mapped[str | None] = mapped_column(Text, nullable=True)
    paperless_billing: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(Text, nullable=True)
    monthly_charges: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    total_charges: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    churn_label: Mapped[bool | None] = mapped_column(Boolean, nullable=True)


class Prediction(Base):
    """Calibrated churn probability, raw log-odds score, and top-5 SHAP factors."""

    __tablename__ = "predictions"
    __table_args__ = (
        UniqueConstraint(
            "customer_id", "model_version_id", name="uq_predictions_customer_model"
        ),
        Index("ix_predictions_churn_probability_desc", text("churn_probability DESC")),
        Index(
            "ix_predictions_model_prob_desc",
            "model_version_id",
            text("churn_probability DESC"),
        ),
        CheckConstraint(
            "churn_probability >= 0 AND churn_probability <= 1",
            name="ck_predictions_probability_range",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False
    )
    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False
    )
    churn_probability: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    raw_score: Mapped[float] = mapped_column(Float, nullable=False)
    top_factors: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
