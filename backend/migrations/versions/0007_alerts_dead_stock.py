"""Sprint 5: alertas, ejecuciones de deteccion de stock muerto y sus registros.

Revision ID: 0007_alerts_dead_stock
Revises: 0006_reorder_params
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_alerts_dead_stock"
down_revision = "0006_reorder_params"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alert_type", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("stock_at_alert", sa.Integer(), nullable=False),
        sa.Column("reorder_point_at_alert", sa.Numeric(12, 2), nullable=True),
        sa.Column("days_without_rotation", sa.Integer(), nullable=True),
        sa.Column("immobilized_value", sa.Numeric(16, 2), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("is_read", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("alert_type IN ('reorder', 'dead_stock')", name="ck_alerts_type"),
    )
    op.create_index("ix_alerts_company_id", "alerts", ["company_id"])
    op.create_index("ix_alerts_company_read", "alerts", ["company_id", "is_read"])

    op.create_table(
        "dead_stock_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("trigger", sa.String(length=20), nullable=False),
        sa.Column("threshold_days", sa.Integer(), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("products_count", sa.Integer(), nullable=False),
        sa.Column("total_immobilized_value", sa.Numeric(16, 2), nullable=False),
        sa.Column("inventory_total_value", sa.Numeric(16, 2), nullable=False),
        sa.CheckConstraint("trigger IN ('manual', 'scheduled')", name="ck_dead_stock_runs_trigger"),
    )
    op.create_index("ix_dead_stock_runs_company_id", "dead_stock_runs", ["company_id"])

    op.create_table(
        "dead_stock_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("dead_stock_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("days_without_rotation", sa.Integer(), nullable=False),
        sa.Column("stock", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(12, 2), nullable=False),
        sa.Column("immobilized_value", sa.Numeric(16, 2), nullable=False),
        sa.Column("last_sale_date", sa.Date(), nullable=True),
    )
    op.create_index("ix_dead_stock_records_run_id", "dead_stock_records", ["run_id"])
    op.create_index("ix_dead_stock_records_company_id", "dead_stock_records", ["company_id"])


def downgrade() -> None:
    op.drop_index("ix_dead_stock_records_company_id", table_name="dead_stock_records")
    op.drop_index("ix_dead_stock_records_run_id", table_name="dead_stock_records")
    op.drop_table("dead_stock_records")
    op.drop_index("ix_dead_stock_runs_company_id", table_name="dead_stock_runs")
    op.drop_table("dead_stock_runs")
    op.drop_index("ix_alerts_company_read", table_name="alerts")
    op.drop_index("ix_alerts_company_id", table_name="alerts")
    op.drop_table("alerts")
