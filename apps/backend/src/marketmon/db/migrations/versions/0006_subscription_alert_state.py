"""Add compact smart alert state to subscriptions.

Revision ID: 0006_subscription_alert_state
Revises: 0005_ozon_check_credits
Create Date: 2026-06-05
"""

import sqlalchemy as sa
from alembic import op

revision = "0006_subscription_alert_state"
down_revision = "0005_ozon_check_credits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("last_price_alert_price", sa.Integer(), nullable=True),
    )
    op.add_column(
        "subscriptions",
        sa.Column("last_price_alert_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "subscriptions",
        sa.Column("max_price_since_alert", sa.Integer(), nullable=True),
    )
    op.add_column(
        "subscriptions",
        sa.Column(
            "target_alert_armed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )


def downgrade() -> None:
    op.drop_column("subscriptions", "target_alert_armed")
    op.drop_column("subscriptions", "max_price_since_alert")
    op.drop_column("subscriptions", "last_price_alert_at")
    op.drop_column("subscriptions", "last_price_alert_price")
