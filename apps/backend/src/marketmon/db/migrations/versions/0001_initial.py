"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-05-22

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("username", sa.Text(), nullable=True),
        sa.Column("language", sa.String(length=8), nullable=True, server_default="ru"),
        sa.Column(
            "notifications_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column("referred_by", sa.BigInteger(), nullable=True),
        sa.Column("slot_bonus", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("telegram_id"),
        sa.ForeignKeyConstraint(
            ["referred_by"], ["users.telegram_id"], ondelete="SET NULL"
        ),
    )
    op.create_index("idx_users_referred_by", "users", ["referred_by"])

    op.create_table(
        "products",
        sa.Column("wb_article", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("brand", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("last_price", sa.Integer(), nullable=True),
        sa.Column("last_in_stock", sa.Boolean(), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("wb_article"),
    )
    op.create_index(
        "idx_products_last_checked", "products", ["last_checked_at"]
    )

    op.create_table(
        "subscriptions",
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("added_price", sa.Integer(), nullable=False),
        sa.Column("target_price", sa.Integer(), nullable=True),
        sa.Column(
            "notify_on", sa.String(length=32), nullable=False, server_default="any_drop"
        ),
        sa.Column(
            "paused", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("user_id", "product_id"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.telegram_id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.wb_article"], ondelete="CASCADE"
        ),
    )
    op.create_index("idx_subs_product", "subscriptions", ["product_id"])

    op.create_table(
        "price_history",
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("price", sa.Integer(), nullable=False),
        sa.Column("in_stock", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("product_id", "observed_at"),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.wb_article"], ondelete="CASCADE"
        ),
    )

    op.create_table(
        "alerts_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.BigInteger(), nullable=False),
        sa.Column("alert_type", sa.String(length=32), nullable=False),
        sa.Column("triggered_price", sa.Integer(), nullable=False),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_alerts_user_product",
        "alerts_log",
        ["user_id", "product_id", "sent_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_alerts_user_product", table_name="alerts_log")
    op.drop_table("alerts_log")
    op.drop_table("price_history")
    op.drop_index("idx_subs_product", table_name="subscriptions")
    op.drop_table("subscriptions")
    op.drop_index("idx_products_last_checked", table_name="products")
    op.drop_table("products")
    op.drop_index("idx_users_referred_by", table_name="users")
    op.drop_table("users")
