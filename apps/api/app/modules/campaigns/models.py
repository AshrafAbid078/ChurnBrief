"""Campaign, ActionCatalog, CampaignAction, and CampaignAssignment ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class ActionCatalog(Base):
    """Placeholder catalog retention actions (Assumed, not measured)."""

    __tablename__ = "action_catalog"
    __table_args__ = (
        CheckConstraint("default_cost >= 0", name="ck_action_catalog_default_cost"),
        CheckConstraint(
            "default_save_rate >= 0 AND default_save_rate <= 1",
            name="ck_action_catalog_save_rate",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    default_save_rate: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )


class Campaign(Base):
    """Retention campaign scenario with revision and preview/approval hashes."""

    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'previewed', 'approved', 'archived')",
            name="ck_campaigns_status",
        ),
        CheckConstraint("budget >= 0", name="ck_campaigns_budget"),
        CheckConstraint("margin >= 0 AND margin <= 1", name="ck_campaigns_margin"),
        CheckConstraint("horizon_months > 0", name="ck_campaigns_horizon"),
        CheckConstraint(
            "min_probability >= 0 AND min_probability <= 1",
            name="ck_campaigns_min_probability",
        ),
        CheckConstraint("revision > 0", name="ck_campaigns_revision"),
        CheckConstraint(
            "holdout_rate IS NULL OR (holdout_rate >= 0 AND holdout_rate <= 0.5)",
            name="ck_campaigns_holdout_rate",
        ),
        CheckConstraint(
            "followup_window_days IS NULL OR followup_window_days > 0",
            name="ck_campaigns_followup_window",
        ),
        Index("ix_campaigns_preview_job_due_at", "preview_job_due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("upload_batches.id"), nullable=False
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'draft'")
    )
    budget: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    margin: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    horizon_months: Mapped[int] = mapped_column(Integer, nullable=False)
    min_probability: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, server_default=text("0")
    )
    assumptions_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_totals: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    revision: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    preview_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preview_input_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_job_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    preview_job_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id")
    )
    preview_job_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preview_job_attempt: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    preview_job_error: Mapped[str | None] = mapped_column(Text)
    selection_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    approved_input_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    returned_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    return_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    return_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    holdout_rate: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    holdout_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    followup_window_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CampaignAction(Base):
    """Campaign-owned snapshot of action cost, assumed save rate, and eligibility."""

    __tablename__ = "campaign_actions"
    __table_args__ = (
        CheckConstraint("cost_per_customer >= 0", name="ck_campaign_actions_cost"),
        CheckConstraint(
            "assumed_save_rate >= 0 AND assumed_save_rate <= 1",
            name="ck_campaign_actions_save_rate",
        ),
        CheckConstraint(
            "max_customers IS NULL OR max_customers > 0",
            name="ck_campaign_actions_max_customers",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False
    )
    catalog_action_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("action_catalog.id"), nullable=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    cost_per_customer: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    assumed_save_rate: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    eligibility: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    max_customers: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CampaignAssignment(Base):
    """Frozen preview/approved assignment row for a single customer in a campaign."""

    __tablename__ = "campaign_assignments"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "customer_id", name="uq_campaign_assignments_campaign_customer"
        ),
        CheckConstraint("probability >= 0 AND probability <= 1", name="ck_ca_probability"),
        CheckConstraint("customer_value >= 0", name="ck_ca_customer_value"),
        CheckConstraint("cost >= 0", name="ck_ca_cost"),
        CheckConstraint("rank > 0", name="ck_ca_rank"),
        Index("ix_ca_campaign_run_rank", "campaign_id", "selection_run_id", "rank"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False
    )
    selection_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False
    )
    campaign_action_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaign_actions.id"), nullable=False
    )
    probability: Mapped[Decimal] = mapped_column(Numeric(6, 5), nullable=False)
    customer_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expected_gain: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)


class CampaignOutcome(Base):
    """Pilot outcome tracking row tied to a frozen approved campaign and model version."""

    __tablename__ = "campaign_outcomes"
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "customer_id", name="uq_campaign_outcomes_campaign_customer"
        ),
        CheckConstraint(
            "cohort IN ('treatment', 'holdout')",
            name="ck_campaign_outcomes_cohort",
        ),
        Index("ix_campaign_outcomes_campaign_cohort", "campaign_id", "cohort"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("customers.id"), nullable=False
    )
    campaign_action_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("campaign_actions.id"), nullable=False
    )
    model_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("model_versions.id"), nullable=False
    )
    selection_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    cohort: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'treatment'")
    )
    contacted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    churned: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    followup_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
