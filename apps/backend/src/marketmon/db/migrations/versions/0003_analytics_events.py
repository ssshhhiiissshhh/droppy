"""Add analytics events.

Revision ID: 0003_analytics_events
Revises: 0002_user_notification_prefs
Create Date: 2026-05-29
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003_analytics_events"
down_revision = "0002_user_notification_prefs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analytics_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("event_name", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.telegram_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_analytics_event_created",
        "analytics_events",
        ["event_name", "created_at"],
    )
    op.create_index(
        "idx_analytics_user_created",
        "analytics_events",
        ["user_id", "created_at"],
    )
    op.create_index("idx_analytics_created", "analytics_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("idx_analytics_created", table_name="analytics_events")
    op.drop_index("idx_analytics_user_created", table_name="analytics_events")
    op.drop_index("idx_analytics_event_created", table_name="analytics_events")
    op.drop_table("analytics_events")
