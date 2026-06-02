"""Add Ozon check credits and Stars purchase journal.

Revision ID: 0005_ozon_check_credits
Revises: 0004_marketplace_products
Create Date: 2026-06-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0005_ozon_check_credits"
down_revision = "0004_marketplace_products"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("ozon_checks_balance", sa.Integer(), nullable=False, server_default="30"),
    )
    op.add_column(
        "users",
        sa.Column("referral_activated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "ozon_check_purchases",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("telegram_payment_charge_id", sa.Text(), nullable=False),
        sa.Column("provider_payment_charge_id", sa.Text(), nullable=False),
        sa.Column("package_code", sa.String(length=32), nullable=False),
        sa.Column("stars", sa.Integer(), nullable=False),
        sa.Column("checks", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.telegram_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("telegram_payment_charge_id"),
    )
    op.create_index(
        "idx_ozon_check_purchases_user",
        "ozon_check_purchases",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_ozon_check_purchases_user", table_name="ozon_check_purchases")
    op.drop_table("ozon_check_purchases")
    op.drop_column("users", "referral_activated_at")
    op.drop_column("users", "ozon_checks_balance")
