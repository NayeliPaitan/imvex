import os

from alembic import context
from sqlalchemy import create_engine, pool

import models  # noqa: F401  (registra las tablas en Base.metadata)
from database import Base

config = context.config
target_metadata = Base.metadata


def get_url() -> str:
    # Las pruebas pueden indicar otra base con config.attributes["url"].
    return (
        config.attributes.get("url")
        or os.getenv("DATABASE_URL")
        or "postgresql://admin:admin123@localhost:5432/inventory_system"
    )


def run_migrations_offline() -> None:
    context.configure(url=get_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(get_url(), poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
