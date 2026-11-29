"""Sprint 4: parametros de inventario (stock de seguridad y punto de reorden).

Revision ID: 0006_reorder_params
Revises: 0005_suppliers_abc
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_reorder_params"
down_revision = "0005_suppliers_abc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_parameters",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("service_level", sa.Numeric(4, 3), nullable=True),
        sa.Column("lead_time_override_days", sa.Integer(), nullable=True),
        sa.Column("service_level_used", sa.Numeric(4, 3), nullable=True),
        sa.Column("lead_time_used", sa.Integer(), nullable=True),
        sa.Column("z_value", sa.Numeric(8, 4), nullable=True),
        sa.Column("avg_daily_demand", sa.Numeric(12, 4), nullable=True),
        sa.Column("demand_std", sa.Numeric(12, 4), nullable=True),
        sa.Column("history_days", sa.Integer(), nullable=True),
        sa.Column("safety_stock", sa.Numeric(12, 2), nullable=True),
        sa.Column("reorder_point", sa.Numeric(12, 2), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="insufficient_history"),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("product_id", name="uq_inventory_parameters_product"),
        sa.CheckConstraint("service_level IS NULL OR service_level BETWEEN 0.5 AND 0.999",
                           name="ck_invparams_service_level"),
        sa.CheckConstraint("lead_time_override_days IS NULL OR lead_time_override_days BETWEEN 1 AND 365",
                           name="ck_invparams_lead_override"),
        sa.CheckConstraint("status IN ('ok', 'insufficient_history', 'no_lead_time')", name="ck_invparams_status"),
    )
    op.create_index("ix_inventory_parameters_company_id", "inventory_parameters", ["company_id"])


def downgrade() -> None:
    op.drop_index("ix_inventory_parameters_company_id", table_name="inventory_parameters")
    op.drop_table("inventory_parameters")
