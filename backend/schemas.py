from pydantic import BaseModel, EmailStr, Field, model_validator
from typing import Optional, List
from datetime import datetime
from decimal import Decimal
from models import UserRole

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
    name: str
    description: Optional[str] = None

class CategoryOut(BaseModel):
    id: int
    company_id: int
    name: str
    description: Optional[str]
    created_at: datetime
    model_config = {"from_attributes": True}

# ─── Product ──────────────────────────────────────────────────────────────────
class ProductCreate(BaseModel):
    category_id: Optional[int] = None
    code: Optional[str] = None
    name: str
    description: Optional[str] = None
    unit_cost: Decimal = Field(default=Decimal("0"), ge=0)
    sale_price: Decimal = Field(default=Decimal("0"), ge=0)
    stock: int = Field(default=0, ge=0)
    stock_minimum: int = Field(default=0, ge=0)
    unit: str = "unidad"

class ProductUpdate(BaseModel):
    category_id: Optional[int] = None
    code: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    unit_cost: Optional[Decimal] = Field(default=None, ge=0)
    sale_price: Optional[Decimal] = Field(default=None, ge=0)
    stock: Optional[int] = Field(default=None, ge=0)
    stock_minimum: Optional[int] = Field(default=None, ge=0)
    unit: Optional[str] = None
    is_active: Optional[bool] = None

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
    is_active: bool
    category: Optional[CategoryOut] = None
    model_config = {"from_attributes": True}

# ─── Sale ─────────────────────────────────────────────────────────────────────
class SaleItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    # El precio lo fija el servidor desde product.sale_price; se acepta pero se ignora.
    unit_price: Optional[Decimal] = Field(default=None, ge=0)

class SaleCreate(BaseModel):
    items: List[SaleItemIn] = Field(min_length=1)
    discount: Decimal = Field(default=Decimal("0"), ge=0)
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
    items: List[SaleItemOut] = []
    model_config = {"from_attributes": True}

# ─── Inventory Movement ───────────────────────────────────────────────────────
class MovementCreate(BaseModel):
    product_id: int
    movement_type: str
    quantity: int
    reason: Optional[str] = None

    @model_validator(mode="after")
    def _validate_quantity(self):
        # in/out: cantidad > 0. adjustment: stock final >= 0.
        if self.movement_type == "adjustment":
            if self.quantity < 0:
                raise ValueError("El stock final del ajuste no puede ser negativo")
        elif self.quantity <= 0:
            raise ValueError("La cantidad debe ser mayor que 0")
        return self

class MovementOut(BaseModel):
    id: int
    product_id: int
    movement_type: str
    quantity: int
    previous_stock: Optional[int]
    new_stock: Optional[int]
    reason: Optional[str]
    created_at: datetime
    model_config = {"from_attributes": True}
