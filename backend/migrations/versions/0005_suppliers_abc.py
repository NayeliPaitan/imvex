"""Sprint 3: proveedores, ajustes por empresa y clasificacion ABC.

Revision ID: 0005_suppliers_abc
Revises: 0004_reason_code_sales_import
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_suppliers_abc"
down_revision = "0004_reason_code_sales_import"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("ruc", sa.String(length=11), nullable=True),
        sa.Column("contact_name", sa.String(length=150), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=150), nullable=True),
        sa.Column("lead_time_days", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.CheckConstraint("lead_time_days BETWEEN 1 AND 365", name="ck_suppliers_lead_time"),
    )
    op.create_index("ix_suppliers_company_id", "suppliers", ["company_id"])
    op.create_index("uq_suppliers_company_lower_name", "suppliers",
                    ["company_id", sa.text("lower(name)")], unique=True)
    op.add_column("products", sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id"), nullable=True))

    op.create_table(
        "company_settings",
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("abc_window_days", sa.Integer(), nullable=False, server_default="365"),
        sa.Column("service_level", sa.Numeric(4, 3), nullable=False, server_default="0.95"),
        sa.Column("demand_window_days", sa.Integer(), nullable=False, server_default="180"),
        sa.Column("min_history_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("dead_stock_days", sa.Integer(), nullable=False, server_default="90"),
    )

    op.create_table(
        "abc_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("trigger", sa.String(length=20), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("products_count", sa.Integer(), nullable=False),
        sa.Column("total_consumption_value", sa.Numeric(16, 2), nullable=False),
        sa.CheckConstraint("trigger IN ('manual', 'scheduled')", name="ck_abc_runs_trigger"),
    )
    op.create_index("ix_abc_runs_company_id", "abc_runs", ["company_id"])

    op.create_table(
        "abc_classifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("abc_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("units_sold", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("consumption_value", sa.Numeric(16, 2), nullable=False),
        sa.Column("percentage", sa.Numeric(8, 4), nullable=False),
        sa.Column("cumulative_percentage", sa.Numeric(8, 4), nullable=False),
        sa.Column("category", sa.CHAR(1), nullable=False),
        sa.Column("no_history", sa.Boolean(), nullable=False, server_default="false"),
        sa.CheckConstraint("category IN ('A', 'B', 'C')", name="ck_abc_class_category"),
    )
    op.create_index("ix_abc_classifications_run_id", "abc_classifications", ["run_id"])
    op.create_index("ix_abc_classifications_company_id", "abc_classifications", ["company_id"])


def downgrade() -> None:
    op.drop_index("ix_abc_classifications_company_id", table_name="abc_classifications")
    op.drop_index("ix_abc_classifications_run_id", table_name="abc_classifications")
    op.drop_table("abc_classifications")
    op.drop_index("ix_abc_runs_company_id", table_name="abc_runs")
    op.drop_table("abc_runs")
    op.drop_table("company_settings")
    op.drop_column("products", "supplier_id")
    op.drop_index("uq_suppliers_company_lower_name", table_name="suppliers")
    op.drop_index("ix_suppliers_company_id", table_name="suppliers")
    op.drop_table("suppliers")
