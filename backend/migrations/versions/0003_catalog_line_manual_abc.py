"""Catalogo: categories.line, products.manual_abc y nombre de categoria unico por empresa.

Revision ID: 0003_catalog_line_manual_abc
Revises: 0002_inventory_manager_role
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_catalog_line_manual_abc"
down_revision = "0002_inventory_manager_role"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("categories", sa.Column("line", sa.String(length=100), nullable=True))
    op.add_column("products", sa.Column("manual_abc", sa.CHAR(length=1), nullable=True))
    op.create_check_constraint("ck_products_manual_abc", "products", "manual_abc IN ('A', 'B', 'C')")
    op.create_unique_constraint("categories_company_id_name_key", "categories", ["company_id", "name"])


def downgrade() -> None:
    op.drop_constraint("categories_company_id_name_key", "categories", type_="unique")
    op.drop_constraint("ck_products_manual_abc", "products", type_="check")
    op.drop_column("products", "manual_abc")
    op.drop_column("categories", "line")
