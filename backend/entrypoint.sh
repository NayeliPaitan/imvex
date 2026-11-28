#!/bin/sh
set -e

# Si la base viene de init.sql (tiene tablas pero no alembic_version), se marca la
# linea base antes de migrar. En una base vacia, "upgrade head" crea todo.
python - <<'PY'
import os, subprocess
from sqlalchemy import create_engine, inspect

engine = create_engine(os.environ["DATABASE_URL"])
tables = set(inspect(engine).get_table_names())
engine.dispose()
if "alembic_version" not in tables and "companies" in tables:
    print("Base creada por init.sql detectada: alembic stamp 0001_baseline")
    subprocess.run(["alembic", "stamp", "0001_baseline"], check=True)
PY

alembic upgrade head
exec "$@"
