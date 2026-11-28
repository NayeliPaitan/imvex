"""Baseline: esquema equivalente al creado por init.sql (7 tablas y enum user_role).

Revision ID: 0001_baseline
Revises:
"""
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE TYPE user_role AS ENUM ('superadmin', 'company_admin', 'company_user')")
    op.execute("""
        CREATE TABLE companies (
            id          SERIAL PRIMARY KEY,
            name        VARCHAR(200) NOT NULL,
            ruc         VARCHAR(20) UNIQUE,
            address     TEXT,
            phone       VARCHAR(30),
            email       VARCHAR(150),
            logo_url    TEXT,
            is_active   BOOLEAN DEFAULT TRUE,
            plan        VARCHAR(50) DEFAULT 'basic',
            created_at  TIMESTAMPTZ DEFAULT NOW(),
            updated_at  TIMESTAMPTZ DEFAULT NOW()
        )""")
    op.execute("""
        CREATE TABLE users (
            id              SERIAL PRIMARY KEY,
            company_id      INT REFERENCES companies(id) ON DELETE CASCADE,
            username        VARCHAR(100) UNIQUE NOT NULL,
            email           VARCHAR(150) UNIQUE NOT NULL,
            full_name       VARCHAR(200),
            hashed_password TEXT NOT NULL,
            role            user_role DEFAULT 'company_user',
            is_active       BOOLEAN DEFAULT TRUE,
            avatar_url      TEXT,
            created_at      TIMESTAMPTZ DEFAULT NOW()
        )""")
    op.execute("""
        CREATE TABLE categories (
            id          SERIAL PRIMARY KEY,
            company_id  INT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            name        VARCHAR(100) NOT NULL,
            description TEXT,
            created_at  TIMESTAMPTZ DEFAULT NOW()
        )""")
    op.execute("""
        CREATE TABLE products (
            id              SERIAL PRIMARY KEY,
            company_id      INT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            category_id     INT REFERENCES categories(id),
            code            VARCHAR(50),
            name            VARCHAR(200) NOT NULL,
            description     TEXT,
            unit_cost       NUMERIC(12,2) DEFAULT 0,
            sale_price      NUMERIC(12,2) DEFAULT 0,
            stock           INT DEFAULT 0,
            stock_minimum   INT DEFAULT 0,
            unit            VARCHAR(30) DEFAULT 'unit',
            is_active       BOOLEAN DEFAULT TRUE,
            created_at      TIMESTAMPTZ DEFAULT NOW(),
            updated_at      TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(company_id, code)
        )""")
    op.execute("""
        CREATE TABLE sales (
            id              SERIAL PRIMARY KEY,
            company_id      INT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            user_id         INT REFERENCES users(id),
            sale_date       TIMESTAMPTZ DEFAULT NOW(),
            total_amount    NUMERIC(12,2) DEFAULT 0,
            discount        NUMERIC(12,2) DEFAULT 0,
            payment_method  VARCHAR(30) DEFAULT 'efectivo',
            notes           TEXT,
            status          VARCHAR(30) DEFAULT 'completed',
            created_at      TIMESTAMPTZ DEFAULT NOW()
        )""")
    op.execute("""
        CREATE TABLE sale_items (
            id          SERIAL PRIMARY KEY,
            sale_id     INT NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
            product_id  INT NOT NULL REFERENCES products(id),
            quantity    INT NOT NULL,
            unit_price  NUMERIC(12,2) NOT NULL,
            subtotal    NUMERIC(12,2) NOT NULL
        )""")
    op.execute("""
        CREATE TABLE inventory_movements (
            id              SERIAL PRIMARY KEY,
            company_id      INT NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            product_id      INT NOT NULL REFERENCES products(id),
            user_id         INT REFERENCES users(id),
            movement_type   VARCHAR(30) NOT NULL,
            quantity        INT NOT NULL,
            previous_stock  INT,
            new_stock       INT,
            reason          TEXT,
            reference_id    INT,
            created_at      TIMESTAMPTZ DEFAULT NOW()
        )""")


def downgrade() -> None:
    for table in ("inventory_movements", "sale_items", "sales", "products",
                  "categories", "users", "companies"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute("DROP TYPE IF EXISTS user_role")
