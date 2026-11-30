"""Add manager return fields, holdout metadata, and campaign pilot outcomes table."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003_roadmap_review_outcomes"
down_revision = "0002_campaign_preview_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "campaigns",
        sa.Column("returned_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
    )
    op.add_column("campaigns", sa.Column("returned_at", sa.DateTime(timezone=True)))
    op.add_column("campaigns", sa.Column("return_comment", sa.Text()))
    op.add_column("campaigns", sa.Column("return_revision", sa.Integer()))
    op.add_column("campaigns", sa.Column("holdout_rate", sa.Numeric(4, 3)))
    op.add_column("campaigns", sa.Column("holdout_seed", sa.Integer()))
    op.add_column("campaigns", sa.Column("followup_window_days", sa.Integer()))
    op.create_check_constraint(
        "ck_campaigns_holdout_rate",
        "campaigns",
        "holdout_rate IS NULL OR (holdout_rate >= 0 AND holdout_rate <= 0.5)",
    )
    op.create_check_constraint(
        "ck_campaigns_followup_window",
        "campaigns",
        "followup_window_days IS NULL OR followup_window_days > 0",
    )

    op.create_table(
        "campaign_outcomes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "campaign_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "customer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("customers.id"),
            nullable=False,
        ),
        sa.Column(
            "campaign_action_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("campaign_actions.id"),
            nullable=False,
        ),
        sa.Column(
            "model_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("model_versions.id"),
            nullable=False,
        ),
        sa.Column("selection_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "cohort",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'treatment'"),
        ),
        sa.Column(
            "contacted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("contacted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "accepted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("churned", sa.Boolean(), nullable=True),
        sa.Column("followup_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "campaign_id",
            "customer_id",
            name="uq_campaign_outcomes_campaign_customer",
        ),
        sa.CheckConstraint(
            "cohort IN ('treatment', 'holdout')",
            name="ck_campaign_outcomes_cohort",
        ),
    )
    op.create_index(
        "ix_campaign_outcomes_campaign_cohort",
        "campaign_outcomes",
        ["campaign_id", "cohort"],
    )


def downgrade() -> None:
    op.drop_index("ix_campaign_outcomes_campaign_cohort", table_name="campaign_outcomes")
    op.drop_table("campaign_outcomes")
    op.drop_constraint("ck_campaigns_followup_window", "campaigns", type_="check")
    op.drop_constraint("ck_campaigns_holdout_rate", "campaigns", type_="check")
    for column in (
        "followup_window_days",
        "holdout_seed",
        "holdout_rate",
        "return_revision",
        "return_comment",
        "returned_at",
        "returned_by",
    ):
        op.drop_column("campaigns", column)
