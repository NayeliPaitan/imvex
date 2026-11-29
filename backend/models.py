from sqlalchemy import CHAR, CheckConstraint, Index, UniqueConstraint, Column, Integer, String, Boolean, Numeric, Text, ForeignKey, DateTime, Date, Enum as SAEnum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
import enum
from database import Base


class UserRole(str, enum.Enum):
    superadmin = "superadmin"
    company_admin = "company_admin"
    company_user = "company_user"
    inventory_manager = "inventory_manager"


class Company(Base):
    __tablename__ = "companies"
    id         = Column(Integer, primary_key=True)
    name       = Column(String(200), nullable=False)
    ruc        = Column(String(20), unique=True)
    address    = Column(Text)
    phone      = Column(String(30))
    email      = Column(String(150))
    logo_url   = Column(Text)
    is_active  = Column(Boolean, default=True)
    plan       = Column(String(50), default="basic")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    users      = relationship("User", back_populates="company")
    products   = relationship("Product", back_populates="company")
    categories = relationship("Category", back_populates="company")
    sales      = relationship("Sale", back_populates="company")


class User(Base):
    __tablename__ = "users"
    id              = Column(Integer, primary_key=True)
    company_id      = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=True)
    username        = Column(String(100), unique=True, nullable=False)
    email           = Column(String(150), unique=True, nullable=False)
    full_name       = Column(String(200))
    hashed_password = Column(Text, nullable=False)
    role            = Column(SAEnum(UserRole, name="user_role"), default=UserRole.company_user)
    is_active       = Column(Boolean, default=True)
    avatar_url      = Column(Text, nullable=True)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())
    company = relationship("Company", back_populates="users")
    sales   = relationship("Sale", back_populates="user")


class Category(Base):
    __tablename__ = "categories"
    id          = Column(Integer, primary_key=True)
    company_id  = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    name        = Column(String(100), nullable=False)
    description = Column(Text)
    line        = Column(String(100), nullable=True)
    created_at  = Column(DateTime(timezone=True), server_default=func.now())
    company  = relationship("Company", back_populates="categories")
    products = relationship("Product", back_populates="category")
    __table_args__ = (UniqueConstraint("company_id", "name", name="categories_company_id_name_key"),)


class Product(Base):
    __tablename__ = "products"
    id            = Column(Integer, primary_key=True)
    company_id    = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    category_id   = Column(Integer, ForeignKey("categories.id"), nullable=True)
    code          = Column(String(50))
    name          = Column(String(200), nullable=False)
    description   = Column(Text)
    unit_cost     = Column(Numeric(12, 2), default=0)
    sale_price    = Column(Numeric(12, 2), default=0)
    stock         = Column(Integer, default=0)
    stock_minimum = Column(Integer, default=0)
    unit          = Column(String(30), default="unidad")
    manual_abc    = Column(CHAR(1), nullable=True)
    supplier_id   = Column(Integer, ForeignKey("suppliers.id"), nullable=True)
    is_active     = Column(Boolean, default=True)
    created_at    = Column(DateTime(timezone=True), server_default=func.now())
    updated_at    = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    company    = relationship("Company", back_populates="products")
    category   = relationship("Category", back_populates="products")
    supplier   = relationship("Supplier", back_populates="products")
    sale_items = relationship("SaleItem", back_populates="product")
    movements  = relationship("InventoryMovement", back_populates="product")
    @property
    def supplier_name(self):
        return self.supplier.name if self.supplier else None

    @property
    def supplier_lead_time_days(self):
        return self.supplier.lead_time_days if self.supplier else None

    __table_args__ = (
        UniqueConstraint("company_id", "code", name="products_company_id_code_key"),
        CheckConstraint("manual_abc IN ('A', 'B', 'C')", name="ck_products_manual_abc"),
    )


class Sale(Base):
    __tablename__ = "sales"
    id             = Column(Integer, primary_key=True)
    company_id     = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    user_id        = Column(Integer, ForeignKey("users.id"), nullable=True)
    sale_date      = Column(DateTime(timezone=True), server_default=func.now())
    total_amount   = Column(Numeric(12, 2), default=0)
    discount       = Column(Numeric(12, 2), default=0)
    payment_method = Column(String(30), default="efectivo")
    notes          = Column(Text)
    status         = Column(String(30), default="completed")
    # Origen: pos (POS / pantalla de ventas), inventory (salida por venta) o import (historial importado)
    source         = Column(String(20), nullable=False, default="pos", server_default="pos")
    import_id      = Column(Integer, ForeignKey("sales_imports.id"), nullable=True)
    created_at     = Column(DateTime(timezone=True), server_default=func.now())
    company = relationship("Company", back_populates="sales")
    user    = relationship("User", back_populates="sales")
    items   = relationship("SaleItem", back_populates="sale", cascade="all, delete-orphan")


class SalesImport(Base):
    __tablename__ = "sales_imports"
    id            = Column(Integer, primary_key=True)
    company_id    = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id       = Column(Integer, ForeignKey("users.id"), nullable=True)
    filename      = Column(String(255), nullable=False)
    file_hash     = Column(String(64), nullable=False)
    rows_total    = Column(Integer, nullable=False, default=0)
    rows_imported = Column(Integer, nullable=False, default=0)
    rows_rejected = Column(Integer, nullable=False, default=0)
    status        = Column(String(20), nullable=False, default="completed")
    created_at    = Column(DateTime(timezone=True), server_default=func.now())
    user = relationship("User")


class SaleItem(Base):
    __tablename__ = "sale_items"
    id         = Column(Integer, primary_key=True)
    sale_id    = Column(Integer, ForeignKey("sales.id", ondelete="CASCADE"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity   = Column(Integer, nullable=False)
    unit_price = Column(Numeric(12, 2), nullable=False)
    subtotal   = Column(Numeric(12, 2), nullable=False)
    sale    = relationship("Sale", back_populates="items")
    product = relationship("Product", back_populates="sale_items")


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    id             = Column(Integer, primary_key=True)
    company_id     = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    product_id     = Column(Integer, ForeignKey("products.id"), nullable=False)
    user_id        = Column(Integer, ForeignKey("users.id"), nullable=True)
    movement_type  = Column(String(30), nullable=False)
    quantity       = Column(Integer, nullable=False)
    previous_stock = Column(Integer)
    new_stock      = Column(Integer)
    reason         = Column(Text)
    reason_code    = Column(String(30))
    reference_id   = Column(Integer)
    created_at     = Column(DateTime(timezone=True), server_default=func.now())
    product = relationship("Product", back_populates="movements")


class Supplier(Base):
    __tablename__ = "suppliers"
    id            = Column(Integer, primary_key=True)
    company_id    = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    name          = Column(String(200), nullable=False)
    ruc           = Column(String(11), nullable=True)
    contact_name  = Column(String(150), nullable=True)
    phone         = Column(String(30), nullable=True)
    email         = Column(String(150), nullable=True)
    lead_time_days = Column(Integer, nullable=False)
    is_active     = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at    = Column(DateTime(timezone=True), server_default=func.now())
    products = relationship("Product", back_populates="supplier")
    __table_args__ = (
        CheckConstraint("lead_time_days BETWEEN 1 AND 365", name="ck_suppliers_lead_time"),
        Index("uq_suppliers_company_lower_name", "company_id", func.lower(name), unique=True),
    )


class CompanySettings(Base):
    __tablename__ = "company_settings"
    company_id         = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    abc_window_days    = Column(Integer, nullable=False, default=365, server_default="365")
    service_level      = Column(Numeric(4, 3), nullable=False, default=0.95, server_default="0.95")
    demand_window_days = Column(Integer, nullable=False, default=180, server_default="180")
    min_history_days   = Column(Integer, nullable=False, default=30, server_default="30")
    dead_stock_days    = Column(Integer, nullable=False, default=90, server_default="90")


class AbcRun(Base):
    __tablename__ = "abc_runs"
    id                      = Column(Integer, primary_key=True)
    company_id              = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id                 = Column(Integer, ForeignKey("users.id"), nullable=True)
    trigger                 = Column(String(20), nullable=False)
    executed_at             = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    date_from               = Column(Date, nullable=False)
    date_to                 = Column(Date, nullable=False)
    products_count          = Column(Integer, nullable=False, default=0)
    total_consumption_value = Column(Numeric(16, 2), nullable=False, default=0)
    user  = relationship("User")
    items = relationship("AbcClassification", back_populates="run", cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("trigger IN ('manual', 'scheduled')", name="ck_abc_runs_trigger"),)


class AbcClassification(Base):
    __tablename__ = "abc_classifications"
    id                    = Column(Integer, primary_key=True)
    run_id                = Column(Integer, ForeignKey("abc_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id            = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id            = Column(Integer, ForeignKey("products.id"), nullable=False)
    units_sold            = Column(Integer, nullable=False, default=0)
    unit_cost             = Column(Numeric(12, 2), nullable=False, default=0)
    consumption_value     = Column(Numeric(16, 2), nullable=False, default=0)
    percentage            = Column(Numeric(8, 4), nullable=False, default=0)
    cumulative_percentage = Column(Numeric(8, 4), nullable=False, default=0)
    category              = Column(CHAR(1), nullable=False)
    no_history            = Column(Boolean, nullable=False, default=False, server_default="false")
    run     = relationship("AbcRun", back_populates="items")
    product = relationship("Product")
    __table_args__ = (CheckConstraint("category IN ('A', 'B', 'C')", name="ck_abc_class_category"),)


class InventoryParameter(Base):
    """Parametros de reposicion por producto (HU-014 a HU-016): configuracion propia y ultimo calculo."""
    __tablename__ = "inventory_parameters"
    id                      = Column(Integer, primary_key=True)
    company_id              = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id              = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    # Configuracion propia del producto (nulo = usar la de la empresa / la del proveedor)
    service_level           = Column(Numeric(4, 3), nullable=True)
    lead_time_override_days = Column(Integer, nullable=True)
    # Ultimo calculo
    service_level_used      = Column(Numeric(4, 3), nullable=True)
    lead_time_used          = Column(Integer, nullable=True)
    z_value                 = Column(Numeric(8, 4), nullable=True)
    avg_daily_demand        = Column(Numeric(12, 4), nullable=True)
    demand_std              = Column(Numeric(12, 4), nullable=True)
    history_days            = Column(Integer, nullable=True)
    safety_stock            = Column(Numeric(12, 2), nullable=True)
    reorder_point           = Column(Numeric(12, 2), nullable=True)
    status                  = Column(String(30), nullable=False, default="insufficient_history",
                                     server_default="insufficient_history")
    calculated_at           = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("product_id", name="uq_inventory_parameters_product"),
        CheckConstraint("service_level IS NULL OR service_level BETWEEN 0.5 AND 0.999", name="ck_invparams_service_level"),
        CheckConstraint("lead_time_override_days IS NULL OR lead_time_override_days BETWEEN 1 AND 365",
                        name="ck_invparams_lead_override"),
        CheckConstraint("status IN ('ok', 'insufficient_history', 'no_lead_time')", name="ck_invparams_status"),
    )


class Alert(Base):
    """Alertas de reposicion (HU-017) y de stock muerto (HU-018). Abierta = `resolved_at` nulo (D-23)."""
    __tablename__ = "alerts"
    id                     = Column(Integer, primary_key=True)
    company_id             = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id             = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    alert_type             = Column(String(20), nullable=False)
    message                = Column(Text, nullable=False)
    stock_at_alert         = Column(Integer, nullable=False, default=0)
    reorder_point_at_alert = Column(Numeric(12, 2), nullable=True)
    days_without_rotation  = Column(Integer, nullable=True)
    immobilized_value      = Column(Numeric(16, 2), nullable=True)
    created_at             = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    is_read                = Column(Boolean, nullable=False, default=False, server_default="false")
    read_at                = Column(DateTime(timezone=True), nullable=True)
    read_by                = Column(Integer, ForeignKey("users.id"), nullable=True)
    resolved_at            = Column(DateTime(timezone=True), nullable=True)
    product = relationship("Product")
    reader  = relationship("User", foreign_keys=[read_by])
    __table_args__ = (
        CheckConstraint("alert_type IN ('reorder', 'dead_stock')", name="ck_alerts_type"),
        Index("ix_alerts_company_read", "company_id", "is_read"),
    )


class DeadStockRun(Base):
    """Ejecucion guardada de la deteccion de capital inmovilizado (HU-018)."""
    __tablename__ = "dead_stock_runs"
    id                      = Column(Integer, primary_key=True)
    company_id              = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id                 = Column(Integer, ForeignKey("users.id"), nullable=True)
    trigger                 = Column(String(20), nullable=False)
    threshold_days          = Column(Integer, nullable=False)
    executed_at             = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    products_count          = Column(Integer, nullable=False, default=0)
    total_immobilized_value = Column(Numeric(16, 2), nullable=False, default=0)
    inventory_total_value   = Column(Numeric(16, 2), nullable=False, default=0)
    user    = relationship("User")
    records = relationship("DeadStockRecord", back_populates="run", cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("trigger IN ('manual', 'scheduled')", name="ck_dead_stock_runs_trigger"),)


class DeadStockRecord(Base):
    __tablename__ = "dead_stock_records"
    id                    = Column(Integer, primary_key=True)
    run_id                = Column(Integer, ForeignKey("dead_stock_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    company_id            = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id            = Column(Integer, ForeignKey("products.id"), nullable=False)
    days_without_rotation = Column(Integer, nullable=False)
    stock                 = Column(Integer, nullable=False)
    unit_cost             = Column(Numeric(12, 2), nullable=False, default=0)
    immobilized_value     = Column(Numeric(16, 2), nullable=False, default=0)
    last_sale_date        = Column(Date, nullable=True)
    run     = relationship("DeadStockRun", back_populates="records")
    product = relationship("Product")


class PasswordResetToken(Base):
    """Token de recuperacion de contrasena (HU-003, D-26): un solo uso; solo se guarda su hash SHA-256."""
    __tablename__ = "password_reset_tokens"
    id         = Column(Integer, primary_key=True)
    user_id    = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(64), nullable=False, unique=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at    = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    user = relationship("User")
