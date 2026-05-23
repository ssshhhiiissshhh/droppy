"""Add notify_back_in_stock and default_notify_on to users.

Revision ID: 0002_user_notification_prefs
Revises: 0001_initial
Create Date: 2026-05-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_user_notification_prefs"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "notify_back_in_stock",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "default_notify_on",
            sa.String(length=32),
            nullable=False,
            server_default="any_drop",
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "default_notify_on")
    op.drop_column("users", "notify_back_in_stock")
