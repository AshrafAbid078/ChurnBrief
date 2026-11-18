"""Baseline ChurnBrief V1 schema.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-18
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    user_role = postgresql.ENUM("analyst", "manager", name="user_role", create_type=False)
    user_role.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=True),
        sa.Column("role", user_role, nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("csrf_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])

    op.create_table(
        "model_versions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("mlflow_run_id", sa.Text(), nullable=True),
        sa.Column("artifact_path", sa.Text(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("feature_schema", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("data_sha256", sa.Text(), nullable=False),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_current", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version", name="uq_model_versions_version"),
    )
    op.create_index(
        "one_current_model",
        "model_versions",
        ["is_current"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )

    op.create_table(
        "upload_batches",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("file_sha256", sa.Text(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("error_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("error_report", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("model_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("celery_task_id", sa.Text(), nullable=True),
        sa.Column("scoring_attempt", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('validation_failed', 'queued', 'scoring', 'completed', 'failed')",
            name="ck_upload_batches_status",
        ),
        sa.CheckConstraint(
            "row_count IS NULL OR row_count >= 0", name="ck_upload_batches_row_count"
        ),
        sa.CheckConstraint("error_count >= 0", name="ck_upload_batches_error_count"),
        sa.CheckConstraint("scoring_attempt >= 0", name="ck_upload_batches_scoring_attempt"),
        sa.CheckConstraint(
            "status = 'validation_failed' OR (model_version_id IS NOT NULL AND row_count > 0)",
            name="valid_batch_payload",
        ),
        sa.ForeignKeyConstraint(["model_version_id"], ["model_versions.id"]),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "customers",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("external_id", sa.Text(), nullable=False),
        sa.Column("gender", sa.Text(), nullable=True),
        sa.Column("senior_citizen", sa.SmallInteger(), nullable=True),
        sa.Column("partner", sa.Text(), nullable=True),
        sa.Column("dependents", sa.Text(), nullable=True),
        sa.Column("tenure", sa.Integer(), nullable=True),
        sa.Column("phone_service", sa.Text(), nullable=True),
        sa.Column("multiple_lines", sa.Text(), nullable=True),
        sa.Column("internet_service", sa.Text(), nullable=True),
        sa.Column("online_security", sa.Text(), nullable=True),
        sa.Column("online_backup", sa.Text(), nullable=True),
        sa.Column("device_protection", sa.Text(), nullable=True),
        sa.Column("tech_support", sa.Text(), nullable=True),
        sa.Column("streaming_tv", sa.Text(), nullable=True),
        sa.Column("streaming_movies", sa.Text(), nullable=True),
        sa.Column("contract", sa.Text(), nullable=True),
        sa.Column("paperless_billing", sa.Text(), nullable=True),
        sa.Column("payment_method", sa.Text(), nullable=True),
        sa.Column("monthly_charges", sa.Numeric(8, 2), nullable=True),
        sa.Column("total_charges", sa.Numeric(10, 2), nullable=True),
        sa.Column("churn_label", sa.Boolean(), nullable=True),
        sa.CheckConstraint(
            "senior_citizen IS NULL OR senior_citizen IN (0, 1)",
            name="ck_customers_senior_citizen",
        ),
        sa.CheckConstraint(
            "tenure IS NULL OR (tenure >= 0 AND tenure <= 120)",
            name="ck_customers_tenure",
        ),
        sa.CheckConstraint(
            "monthly_charges IS NULL OR monthly_charges >= 0",
            name="ck_customers_monthly_charges",
        ),
        sa.CheckConstraint(
            "total_charges IS NULL OR total_charges >= 0",
            name="ck_customers_total_charges",
        ),
        sa.ForeignKeyConstraint(["batch_id"], ["upload_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "external_id", name="uq_customers_batch_external_id"),
    )
    op.create_index("ix_customers_batch_id", "customers", ["batch_id"])
    op.create_index("ix_customers_external_id", "customers", ["external_id"])
    op.create_index(
        "ix_customers_batch_external_id", "customers", ["batch_id", "external_id"]
    )

    op.create_table(
        "predictions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("model_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("churn_probability", sa.Numeric(6, 5), nullable=False),
        sa.Column("raw_score", sa.Float(), nullable=False),
        sa.Column("top_factors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "scored_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "churn_probability >= 0 AND churn_probability <= 1",
            name="ck_predictions_probability_range",
        ),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_version_id"], ["model_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "customer_id", "model_version_id", name="uq_predictions_customer_model"
        ),
    )
    op.create_index(
        "ix_predictions_churn_probability_desc",
        "predictions",
        [sa.text("churn_probability DESC")],
    )
    op.create_index(
        "ix_predictions_model_prob_desc",
        "predictions",
        ["model_version_id", sa.text("churn_probability DESC")],
    )

    op.create_table(
        "action_catalog",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("default_cost", sa.Numeric(10, 2), nullable=False),
        sa.Column("default_save_rate", sa.Numeric(4, 3), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("default_cost >= 0", name="ck_action_catalog_default_cost"),
        sa.CheckConstraint(
            "default_save_rate >= 0 AND default_save_rate <= 1",
            name="ck_action_catalog_save_rate",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_action_catalog_name"),
    )

    op.create_table(
        "campaigns",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("budget", sa.Numeric(12, 2), nullable=False),
        sa.Column("margin", sa.Numeric(4, 3), nullable=False),
        sa.Column("horizon_months", sa.Integer(), nullable=False),
        sa.Column(
            "min_probability", sa.Numeric(4, 3), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("assumptions_note", sa.Text(), nullable=True),
        sa.Column("preview_totals", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("revision", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("preview_revision", sa.Integer(), nullable=True),
        sa.Column("preview_input_hash", sa.Text(), nullable=True),
        sa.Column("selection_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_input_hash", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('draft', 'previewed', 'approved', 'archived')",
            name="ck_campaigns_status",
        ),
        sa.CheckConstraint("budget >= 0", name="ck_campaigns_budget"),
        sa.CheckConstraint("margin >= 0 AND margin <= 1", name="ck_campaigns_margin"),
        sa.CheckConstraint("horizon_months > 0", name="ck_campaigns_horizon"),
        sa.CheckConstraint(
            "min_probability >= 0 AND min_probability <= 1",
            name="ck_campaigns_min_probability",
        ),
        sa.CheckConstraint("revision > 0", name="ck_campaigns_revision"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["batch_id"], ["upload_batches.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "campaign_actions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("catalog_action_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("cost_per_customer", sa.Numeric(10, 2), nullable=False),
        sa.Column("assumed_save_rate", sa.Numeric(4, 3), nullable=False),
        sa.Column(
            "eligibility",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("max_customers", sa.Integer(), nullable=True),
        sa.CheckConstraint("cost_per_customer >= 0", name="ck_campaign_actions_cost"),
        sa.CheckConstraint(
            "assumed_save_rate >= 0 AND assumed_save_rate <= 1",
            name="ck_campaign_actions_save_rate",
        ),
        sa.CheckConstraint(
            "max_customers IS NULL OR max_customers > 0",
            name="ck_campaign_actions_max_customers",
        ),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["catalog_action_id"], ["action_catalog.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "campaign_assignments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("campaign_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("selection_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("campaign_action_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("probability", sa.Numeric(6, 5), nullable=False),
        sa.Column("customer_value", sa.Numeric(12, 2), nullable=False),
        sa.Column("expected_gain", sa.Numeric(12, 2), nullable=False),
        sa.Column("cost", sa.Numeric(10, 2), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.CheckConstraint("probability >= 0 AND probability <= 1", name="ck_ca_probability"),
        sa.CheckConstraint("customer_value >= 0", name="ck_ca_customer_value"),
        sa.CheckConstraint("cost >= 0", name="ck_ca_cost"),
        sa.CheckConstraint("rank > 0", name="ck_ca_rank"),
        sa.ForeignKeyConstraint(["campaign_action_id"], ["campaign_actions.id"]),
        sa.ForeignKeyConstraint(["campaign_id"], ["campaigns.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "campaign_id", "customer_id", name="uq_campaign_assignments_campaign_customer"
        ),
    )

    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_table("campaign_assignments")
    op.drop_table("campaign_actions")
    op.drop_table("campaigns")
    op.drop_table("action_catalog")
    op.drop_index("ix_predictions_model_prob_desc", table_name="predictions")
    op.drop_index("ix_predictions_churn_probability_desc", table_name="predictions")
    op.drop_table("predictions")
    op.drop_index("ix_customers_batch_external_id", table_name="customers")
    op.drop_index("ix_customers_external_id", table_name="customers")
    op.drop_index("ix_customers_batch_id", table_name="customers")
    op.drop_table("customers")
    op.drop_table("upload_batches")
    op.drop_index("one_current_model", table_name="model_versions")
    op.drop_table("model_versions")
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("users")
    sa.Enum(name="user_role").drop(op.get_bind(), checkfirst=True)
