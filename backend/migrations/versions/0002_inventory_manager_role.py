"""Agrega el rol inventory_manager al enum user_role.

Revision ID: 0002_inventory_manager_role
Revises: 0001_baseline
"""
from alembic import op

revision = "0002_inventory_manager_role"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # IF NOT EXISTS: init.sql ya incluye el valor en volúmenes nuevos.
    # Se ejecuta fuera de la transacción: un valor nuevo de enum no se puede usar en la misma.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'inventory_manager'")


def downgrade() -> None:
    # PostgreSQL no permite quitar valores de un enum; se deja vacío a propósito.
    pass
