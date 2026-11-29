"""Sprint 2: sales_imports, sales.source/import_id e inventory_movements.reason_code.

Revision ID: 0004_reason_code_sales_import
Revises: 0003_catalog_line_manual_abc
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_reason_code_sales_import"
down_revision = "0003_catalog_line_manual_abc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sales_imports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("rows_total", sa.Integer(), nullable=False),
        sa.Column("rows_imported", sa.Integer(), nullable=False),
        sa.Column("rows_rejected", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_sales_imports_company_id", "sales_imports", ["company_id"])
    op.add_column("sales", sa.Column("source", sa.String(length=20), nullable=False, server_default="pos"))
    op.add_column("sales", sa.Column("import_id", sa.Integer(), sa.ForeignKey("sales_imports.id"), nullable=True))
    op.add_column("inventory_movements", sa.Column("reason_code", sa.String(length=30), nullable=True))
    # El movimiento de stock inicial del Sprint 1 y las salidas del POS ya tienen motivo conocido.
    op.execute("UPDATE inventory_movements SET reason_code = 'stock_inicial' WHERE reason = 'Stock inicial' AND movement_type = 'in'")
    op.execute("UPDATE inventory_movements SET reason_code = 'venta' WHERE movement_type = 'out' AND reason LIKE 'Venta #%'")


def downgrade() -> None:
    op.drop_column("inventory_movements", "reason_code")
    op.drop_column("sales", "import_id")
    op.drop_column("sales", "source")
    op.drop_index("ix_sales_imports_company_id", table_name="sales_imports")
    op.drop_table("sales_imports")
