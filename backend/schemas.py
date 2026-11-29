import re
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Optional, List, Literal
from datetime import datetime
from decimal import Decimal
from models import UserRole

_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")


def _no_control(v):
    """Rechaza caracteres de control ASCII (incluidos tabulación y saltos de línea) en textos."""
    if isinstance(v, str) and _CTRL_RE.search(v):
        raise ValueError("El texto contiene caracteres de control no permitidos")
    return v


def _mk_ctrl(*fields):
    return field_validator(*fields, mode="before")(classmethod(lambda cls, v: _no_control(v)))

MAX_QTY = 1_000_000          # cantidad máxima por línea / movimiento / stock
MAX_MONEY = Decimal("9999999.99")  # precio o costo unitario máximo

# ─── Auth ─────────────────────────────────────────────────────────────────────
class Token(BaseModel):
    access_token: str
    token_type: str
    role: str
    company_id: Optional[int]
    full_name: str
    avatar_url: Optional[str] = None

class LoginRequest(BaseModel):
    username: str
    password: str


def _check_password(value: str) -> str:
    """8 a 72 caracteres; bcrypt solo admite 72 bytes, así que también se limita la longitud en bytes."""
    if len(value) < 8 or len(value) > 72:
        raise ValueError("La contraseña debe tener entre 8 y 72 caracteres")
    if len(value.encode("utf-8")) > 72:
        raise ValueError("La contraseña es demasiado larga (máximo 72 bytes)")
    return value


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=150)

    @field_validator("identifier")
    @classmethod
    def _identifier(cls, v):
        return _no_control(v.strip())


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _new_password(cls, v):
        return _check_password(v)


class ProfileUpdate(BaseModel):
    _ctrl = _mk_ctrl("full_name")
    full_name: Optional[str] = Field(default=None, max_length=200)
    avatar_url: Optional[str] = None
    current_password: Optional[str] = None
    new_password: Optional[str] = None

    @field_validator("new_password")
    @classmethod
    def _new_password(cls, v):
        return v if v is None else _check_password(v)

# ─── Company ──────────────────────────────────────────────────────────────────
class CompanyCreate(BaseModel):
    name: str
    ruc: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    plan: Optional[str] = "basic"

class CompanyUpdate(BaseModel):
    name: Optional[str] = None
    ruc: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    plan: Optional[str] = None
    is_active: Optional[bool] = None

class CompanyOut(BaseModel):
    id: int
    name: str
    ruc: Optional[str]
    address: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    is_active: bool
    plan: str
    created_at: datetime
    model_config = {"from_attributes": True}

# ─── User ─────────────────────────────────────────────────────────────────────
class UserCreate(BaseModel):
    company_id: Optional[int] = None
    username: str
    email: str
    full_name: Optional[str] = None
    password: str
    role: UserRole = UserRole.company_user

def _check_email(value: str) -> str:
    value = value.strip()
    if len(value) > 150 or "@" not in value or value.startswith("@") or value.endswith("@") or " " in value:
        raise ValueError("Correo electrónico no válido")
    return value


def _check_assignable_role(value):
    if value == UserRole.superadmin:
        raise ValueError("No se puede asignar el rol superadmin")
    return value


class CompanyUserCreate(BaseModel):
    _ctrl = _mk_ctrl("username", "full_name")
    username: str = Field(min_length=3, max_length=100)
    email: str
    full_name: Optional[str] = Field(default=None, max_length=200)
    password: str
    role: UserRole = UserRole.company_user

    @field_validator("username")
    @classmethod
    def _username(cls, v):
        v = v.strip()
        if len(v) < 3 or " " in v:
            raise ValueError("El usuario debe tener al menos 3 caracteres y no contener espacios")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        return _check_email(v)

    @field_validator("password")
    @classmethod
    def _password(cls, v):
        return _check_password(v)

    @field_validator("role")
    @classmethod
    def _role(cls, v):
        return _check_assignable_role(v)


class CompanyUserUpdate(BaseModel):
    _ctrl = _mk_ctrl("full_name")
    full_name: Optional[str] = Field(default=None, max_length=200)
    email: Optional[str] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        return v if v is None else _check_email(v)

    @field_validator("role")
    @classmethod
    def _role(cls, v):
        return v if v is None else _check_assignable_role(v)


class PasswordReset(BaseModel):
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _password(cls, v):
        return _check_password(v)


class UserOut(BaseModel):
    id: int
    company_id: Optional[int]
    username: str
    email: str
    full_name: Optional[str]
    role: UserRole
    is_active: bool
    avatar_url: Optional[str] = None
    created_at: datetime
    model_config = {"from_attributes": True}

# ─── Category ─────────────────────────────────────────────────────────────────
class CategoryCreate(BaseModel):
    _ctrl = _mk_ctrl("name", "description", "line")
    name: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None
    line: Optional[str] = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("El nombre es obligatorio")
        return v

    @field_validator("line")
    @classmethod
    def _line(cls, v):
        return (v.strip() or None) if v is not None else None

class CategoryUpdate(BaseModel):
    _ctrl = _mk_ctrl("name", "description", "line")
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = None
    line: Optional[str] = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("El nombre es obligatorio")
        return v

    @field_validator("line")
    @classmethod
    def _line(cls, v):
        return (v.strip() or None) if v is not None else None

class CategoryOut(BaseModel):
    id: int
    company_id: int
    name: str
    description: Optional[str]
    line: Optional[str] = None
    product_count: int = 0
    created_at: datetime
    model_config = {"from_attributes": True}

# ─── Product ──────────────────────────────────────────────────────────────────
def _clean_code(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("El código es obligatorio")
    return v


class ProductCreate(BaseModel):
    _ctrl = _mk_ctrl("code", "name", "description", "unit")
    category_id: Optional[int] = None
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    description: Optional[str] = None
    unit_cost: Decimal = Field(default=Decimal("0"), ge=0, le=MAX_MONEY)
    sale_price: Decimal = Field(default=Decimal("0"), ge=0, le=MAX_MONEY)
    stock: int = Field(default=0, ge=0, le=MAX_QTY)
    stock_minimum: int = Field(default=0, ge=0, le=MAX_QTY)
    unit: str = "unidad"
    manual_abc: Optional[Literal["A", "B", "C"]] = None
    supplier_id: Optional[int] = None

    @field_validator("code")
    @classmethod
    def _code(cls, v):
        return _clean_code(v)

class ProductUpdate(BaseModel):
    _ctrl = _mk_ctrl("code", "name", "description", "unit")
    category_id: Optional[int] = None
    code: Optional[str] = Field(default=None, max_length=50)
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = None
    unit_cost: Optional[Decimal] = Field(default=None, ge=0, le=MAX_MONEY)
    sale_price: Optional[Decimal] = Field(default=None, ge=0, le=MAX_MONEY)
    stock_minimum: Optional[int] = Field(default=None, ge=0, le=MAX_QTY)
    unit: Optional[str] = None
    manual_abc: Optional[Literal["A", "B", "C"]] = None
    supplier_id: Optional[int] = None
    is_active: Optional[bool] = None

    @model_validator(mode="before")
    @classmethod
    def _stock_not_editable(cls, data):
        # El stock solo cambia mediante movimientos de inventario (defecto D4 del Sprint 0).
        if isinstance(data, dict) and "stock" in data:
            raise ValueError("El stock no se edita aquí: use un movimiento de inventario")
        return data

    @field_validator("code")
    @classmethod
    def _code(cls, v):
        return v if v is None else _clean_code(v)

class ProductOut(BaseModel):
    id: int
    company_id: int
    category_id: Optional[int]
    code: Optional[str]
    name: str
    description: Optional[str]
    unit_cost: Decimal
    sale_price: Decimal
    stock: int
    stock_minimum: int
    unit: str
    manual_abc: Optional[str] = None
    is_active: bool
    category: Optional[CategoryOut] = None
    supplier_id: Optional[int] = None
    supplier_name: Optional[str] = None
    supplier_lead_time_days: Optional[int] = None
    abc_category: Optional[str] = None
    reorder_point: Optional[float] = None
    needs_reorder: bool = False
    model_config = {"from_attributes": True}

# ─── Supplier ─────────────────────────────────────────────────────────────────
def _opt_text(v):
    if v is None:
        return None
    v = v.strip()
    return v or None


def _check_ruc(v):
    v = _opt_text(v)
    if v is not None and not (len(v) == 11 and v.isdigit()):
        raise ValueError("El RUC debe tener 11 dígitos")
    return v


class SupplierCreate(BaseModel):
    _ctrl = _mk_ctrl("name", "ruc", "contact_name", "phone", "email")
    name: str = Field(min_length=1, max_length=200)
    ruc: Optional[str] = None
    contact_name: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=30)
    email: Optional[str] = None
    lead_time_days: int = Field(ge=1, le=365)

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("La razón social es obligatoria")
        return v

    @field_validator("ruc")
    @classmethod
    def _ruc(cls, v):
        return _check_ruc(v)

    @field_validator("contact_name", "phone")
    @classmethod
    def _text(cls, v):
        return _opt_text(v)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = _opt_text(v)
        return v if v is None else _check_email(v)


class SupplierUpdate(BaseModel):
    _ctrl = _mk_ctrl("name", "ruc", "contact_name", "phone", "email")
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    ruc: Optional[str] = None
    contact_name: Optional[str] = Field(default=None, max_length=150)
    phone: Optional[str] = Field(default=None, max_length=30)
    email: Optional[str] = None
    lead_time_days: Optional[int] = Field(default=None, ge=1, le=365)
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def _name(cls, v):
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("La razón social es obligatoria")
        return v

    @field_validator("ruc")
    @classmethod
    def _ruc(cls, v):
        return _check_ruc(v)

    @field_validator("contact_name", "phone")
    @classmethod
    def _text(cls, v):
        return _opt_text(v)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = _opt_text(v)
        return v if v is None else _check_email(v)


class SupplierOut(BaseModel):
    id: int
    company_id: int
    name: str
    ruc: Optional[str] = None
    contact_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    lead_time_days: int
    is_active: bool
    active_products: int = 0
    created_at: datetime
    model_config = {"from_attributes": True}

# ─── Sale ─────────────────────────────────────────────────────────────────────
class SaleItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=MAX_QTY)
    # El precio lo fija el servidor desde product.sale_price; se acepta pero se ignora.
    unit_price: Optional[Decimal] = Field(default=None, ge=0, le=MAX_MONEY)

class SaleCreate(BaseModel):
    items: List[SaleItemIn] = Field(min_length=1)
    discount: Decimal = Field(default=Decimal("0"), ge=0, le=MAX_MONEY)
    payment_method: str = "efectivo"
    notes: Optional[str] = None

class SaleItemOut(BaseModel):
    id: int
    product_id: int
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    product: Optional[ProductOut] = None
    model_config = {"from_attributes": True}

class SaleOut(BaseModel):
    id: int
    company_id: int
    user_id: Optional[int]
    sale_date: datetime
    total_amount: Decimal
    discount: Decimal
    payment_method: str
    notes: Optional[str]
    status: str
    source: str = "pos"
    items: List[SaleItemOut] = []
    model_config = {"from_attributes": True}

# ─── Inventory Movement ───────────────────────────────────────────────────────
IN_REASONS = ("compra", "devolucion_cliente", "stock_inicial", "otro")
OUT_REASONS = ("venta", "merma", "uso_interno", "devolucion_proveedor", "otro")
ADJUSTMENT_REASONS = ("ajuste_conteo",)
_REASONS_BY_TYPE = {"in": IN_REASONS, "out": OUT_REASONS, "adjustment": ADJUSTMENT_REASONS}
_DEFAULT_REASON = {"in": "otro", "out": "otro", "adjustment": "ajuste_conteo"}


class MovementCreate(BaseModel):
    product_id: int
    movement_type: str
    quantity: int = Field(le=MAX_QTY)
    reason_code: Optional[str] = None  # si se omite: otro (entrada/salida) o ajuste_conteo (ajuste)
    reason: Optional[str] = None       # nota libre opcional (p. ej. número de guía)

    @model_validator(mode="after")
    def _validate(self):
        # in/out: cantidad > 0. adjustment: stock final >= 0.
        if self.movement_type == "adjustment":
            if self.quantity < 0:
                raise ValueError("El stock final del ajuste no puede ser negativo")
        elif self.quantity <= 0:
            raise ValueError("La cantidad debe ser mayor que 0")
        allowed = _REASONS_BY_TYPE.get(self.movement_type)
        if allowed is not None:  # un tipo desconocido lo rechaza el endpoint con 400
            if self.reason_code is None:
                self.reason_code = _DEFAULT_REASON[self.movement_type]
            elif self.reason_code not in allowed:
                raise ValueError(f"Motivo no válido para este tipo de movimiento. Permitidos: {', '.join(allowed)}")
        return self

class MovementOut(BaseModel):
    id: int
    product_id: int
    movement_type: str
    quantity: int
    previous_stock: Optional[int]
    new_stock: Optional[int]
    reason: Optional[str]
    reason_code: Optional[str] = None
    reference_id: Optional[int] = None
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    product_code: Optional[str] = None
    product_name: Optional[str] = None
    created_at: datetime
    model_config = {"from_attributes": True}

class MovementList(BaseModel):
    total: int
    items: List[MovementOut]


# ─── Ajustes de la empresa y parametros de inventario (Sprint 4) ───────────────
_LEVEL_MIN = Decimal("0.50")
_LEVEL_MAX = Decimal("0.999")


def _three_decimals(v):
    if v is not None and v != v.quantize(Decimal("0.001")):
        raise ValueError("El nivel de servicio admite como máximo 3 decimales")
    return v


class SettingsUpdate(BaseModel):
    """Actualizacion parcial de los ajustes; un null explicito se ignora."""
    _lvl = field_validator("service_level")(classmethod(lambda cls, v: _three_decimals(v)))
    service_level: Optional[Decimal] = Field(default=None, ge=_LEVEL_MIN, le=_LEVEL_MAX)
    demand_window_days: Optional[int] = Field(default=None, ge=30, le=730)
    min_history_days: Optional[int] = Field(default=None, ge=7, le=365)
    abc_window_days: Optional[int] = Field(default=None, ge=30, le=730)
    dead_stock_days: Optional[Literal[90, 180, 365]] = None


class SettingsOut(BaseModel):
    service_level: float
    demand_window_days: int
    min_history_days: int
    abc_window_days: int
    dead_stock_days: int
    recalculated_products: Optional[int] = None
    model_config = {"from_attributes": True}


class ParameterUpdate(BaseModel):
    """Los campos presentes se aplican (null = usar el valor de la empresa / del proveedor); los ausentes no cambian."""
    _lvl = field_validator("service_level")(classmethod(lambda cls, v: _three_decimals(v)))
    service_level: Optional[Decimal] = Field(default=None, ge=_LEVEL_MIN, le=_LEVEL_MAX)
    lead_time_override_days: Optional[int] = Field(default=None, ge=1, le=365)
    supplier_id: Optional[int] = None
