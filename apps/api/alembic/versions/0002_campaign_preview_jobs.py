"""Persist background campaign preview requests and index assignment pages."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002_campaign_preview_jobs"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("preview_job_id", postgresql.UUID()))
    op.add_column(
        "campaigns",
        sa.Column("preview_job_user_id", postgresql.UUID(), sa.ForeignKey("users.id")),
    )
    op.add_column("campaigns", sa.Column("preview_job_due_at", sa.DateTime(timezone=True)))
    op.add_column(
        "campaigns",
        sa.Column("preview_job_attempt", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("campaigns", sa.Column("preview_job_error", sa.Text()))
    op.create_index("ix_campaigns_preview_job_due_at", "campaigns", ["preview_job_due_at"])
    op.create_index(
        "ix_ca_campaign_run_rank",
        "campaign_assignments",
        ["campaign_id", "selection_run_id", "rank"],
    )


def downgrade() -> None:
    op.drop_index("ix_ca_campaign_run_rank", table_name="campaign_assignments")
    op.drop_index("ix_campaigns_preview_job_due_at", table_name="campaigns")
    for column in (
        "preview_job_error",
        "preview_job_attempt",
        "preview_job_due_at",
        "preview_job_user_id",
        "preview_job_id",
    ):
        op.drop_column("campaigns", column)
