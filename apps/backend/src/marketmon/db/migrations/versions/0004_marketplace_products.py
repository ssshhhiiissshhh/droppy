"""Make products marketplace-neutral.

Revision ID: 0004_marketplace_products
Revises: 0003_analytics_events
Create Date: 2026-06-02
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_marketplace_products"
down_revision = "0003_analytics_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Preserve current WB article values as Droppy product IDs so existing links,
    # subscriptions and history keep working without a data rewrite.
    op.alter_column("products", "wb_article", new_column_name="id")
    op.execute("CREATE SEQUENCE products_id_seq OWNED BY products.id")
    op.execute(
        "SELECT setval('products_id_seq', COALESCE((SELECT MAX(id) FROM products), 0) + 1, false)"
    )
    op.alter_column(
        "products",
        "id",
        existing_type=sa.BigInteger(),
        server_default=sa.text("nextval('products_id_seq'::regclass)"),
    )
    op.add_column(
        "products",
        sa.Column(
            "marketplace",
            sa.String(length=32),
            nullable=False,
            server_default="wildberries",
        ),
    )
    op.add_column("products", sa.Column("external_id", sa.Text(), nullable=True))
    op.add_column("products", sa.Column("canonical_url", sa.Text(), nullable=True))
    op.add_column(
        "products",
        sa.Column(
            "price_details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.execute("UPDATE products SET external_id = id::text WHERE external_id IS NULL")
    op.execute(
        """
        UPDATE products
        SET canonical_url = 'https://www.wildberries.ru/catalog/' || id::text || '/detail.aspx'
        WHERE marketplace = 'wildberries' AND canonical_url IS NULL
        """
    )
    op.alter_column("products", "external_id", existing_type=sa.Text(), nullable=False)
    op.create_unique_constraint(
        "uq_products_marketplace_external_id",
        "products",
        ["marketplace", "external_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_products_marketplace_external_id", "products", type_="unique")
    op.drop_column("products", "price_details")
    op.drop_column("products", "canonical_url")
    op.drop_column("products", "external_id")
    op.drop_column("products", "marketplace")
    op.alter_column("products", "id", server_default=None)
    op.execute("DROP SEQUENCE products_id_seq")
    op.alter_column("products", "id", new_column_name="wb_article")
