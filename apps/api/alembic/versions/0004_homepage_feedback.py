"""Store feedback submitted from the homepage."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004_homepage_feedback"
down_revision = "0003_roadmap_review_outcomes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feedback_messages",
        sa.Column(
            "id", postgresql.UUID(as_uuid=True),
            primary_key=True, server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            nullable=False, server_default=sa.text("now()"),
        ),
        sa.CheckConstraint("char_length(message) BETWEEN 10 AND 2000", name="ck_feedback_length"),
    )
    op.create_index("ix_feedback_created_at_id", "feedback_messages", ["created_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_feedback_created_at_id", table_name="feedback_messages")
    op.drop_table("feedback_messages")
