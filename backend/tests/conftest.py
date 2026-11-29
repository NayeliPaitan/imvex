"""Fixtures de pruebas.

Las pruebas operan SOLO sobre la base `imvex_test` (TEST_DATABASE_URL), en el mismo
servidor PostgreSQL. La base se crea si no existe y se migra con Alembic desde cero
al inicio de cada sesión (esto verifica la ruta "base vacía -> upgrade head").
Nunca se toca `inventory_system`.
"""
import os
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL", "postgresql://admin:admin123@db:5432/imvex_test"
)
TEST_DB_NAME = make_url(TEST_DATABASE_URL).database

# Salvaguarda: jamás correr contra la base de desarrollo.
assert TEST_DB_NAME == "imvex_test", (
    f"TEST_DATABASE_URL debe apuntar a la base 'imvex_test' (recibido: {TEST_DB_NAME!r})"
)

# La app crea su engine al importarse: debe apuntar a la base de pruebas.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ.setdefault("APP_TIMEZONE", "America/Lima")
os.environ["ENABLE_SCHEDULER"] = "false"  # las pruebas nunca inician el planificador

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import models  # noqa: E402
from auth import create_access_token, get_password_hash  # noqa: E402
from database import SessionLocal  # noqa: E402
from main import app  # noqa: E402


def _ensure_database():
    admin_url = make_url(TEST_DATABASE_URL).set(database="postgres")
    eng = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with eng.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": TEST_DB_NAME}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    eng.dispose()


def _migrate_from_scratch():
    eng = create_engine(TEST_DATABASE_URL, isolation_level="AUTOCOMMIT")
    with eng.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    eng.dispose()
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["url"] = TEST_DATABASE_URL
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
def _database():
    _ensure_database()
    _migrate_from_scratch()
    yield


@pytest.fixture(autouse=True)
def _clean_tables(_database):
    """TRUNCATE de todas las tablas de negocio después de cada prueba."""
    yield
    eng = create_engine(TEST_DATABASE_URL, isolation_level="AUTOCOMMIT")
    tables = ", ".join(t.name for t in models.Base.metadata.sorted_tables)
    with eng.connect() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    eng.dispose()


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client():
    return TestClient(app)


# ─── Empresas y usuarios ──────────────────────────────────────────────────────

def _make_company(db, name, ruc):
    c = models.Company(name=name, ruc=ruc)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _make_user(db, username, role, company=None):
    u = models.User(
        username=username,
        email=f"{username}@test.com",
        full_name=username,
        hashed_password=get_password_hash("pass1234"),
        role=role,
        company_id=company.id if company else None,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


@pytest.fixture
def company_a(db):
    return _make_company(db, "Empresa A", "20000000001")


@pytest.fixture
def company_b(db):
    return _make_company(db, "Empresa B", "20000000002")


@pytest.fixture
def superadmin(db):
    return _make_user(db, "superadmin_t", models.UserRole.superadmin)


@pytest.fixture
def admin_a(db, company_a):
    return _make_user(db, "admin_a", models.UserRole.company_admin, company_a)


@pytest.fixture
def manager_a(db, company_a):
    return _make_user(db, "manager_a", models.UserRole.inventory_manager, company_a)


@pytest.fixture
def cashier_a(db, company_a):
    return _make_user(db, "cashier_a", models.UserRole.company_user, company_a)


@pytest.fixture
def admin_b(db, company_b):
    return _make_user(db, "admin_b", models.UserRole.company_admin, company_b)


@pytest.fixture
def auth_headers():
    def _headers(user):
        token = create_access_token({"sub": user.username})
        return {"Authorization": f"Bearer {token}"}
    return _headers


# ─── Datos de inventario ──────────────────────────────────────────────────────

@pytest.fixture
def make_category(db):
    def _make(company, name="Cat"):
        c = models.Category(company_id=company.id, name=name)
        db.add(c)
        db.commit()
        db.refresh(c)
        return c
    return _make


@pytest.fixture
def make_product(db):
    def _make(company, name="Prod", stock=10, sale_price="25.00", **kw):
        p = models.Product(
            company_id=company.id, name=name, stock=stock,
            sale_price=sale_price, unit_cost="10.00", **kw
        )
        db.add(p)
        db.commit()
        db.refresh(p)
        return p
    return _make


@pytest.fixture
def product_a(make_product, company_a):
    return make_product(company_a, "Prod A", stock=10)


@pytest.fixture
def category_a(make_category, company_a):
    return make_category(company_a, "Cat A")


def stock_of(db, product_id):
    db.expire_all()
    return db.query(models.Product.stock).filter(models.Product.id == product_id).scalar()
