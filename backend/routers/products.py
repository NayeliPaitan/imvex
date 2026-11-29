from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional

from database import get_db
import models, schemas
from auth import require_roles, get_company_id, get_current_user
from services.abc_runner import latest_categories
from services.reorder_runner import needs_reorder, safe_recalculate

router = APIRouter(prefix="/api/products", tags=["products"])

R = models.UserRole
# Lectura: el POS también necesita el catálogo. Escritura: administración de inventario.
READ_ROLES = (R.company_admin, R.inventory_manager, R.company_user)
WRITE_ROLES = (R.company_admin, R.inventory_manager)


def _validate_category(db: Session, category_id: Optional[int], company_id: int):
    """La categoría debe pertenecer a la empresa del usuario."""
    if category_id is None:
        return
    exists = db.query(models.Category.id).filter(
        models.Category.id == category_id,
        models.Category.company_id == company_id,
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="La categoría no existe en tu empresa")


def _validate_supplier(db: Session, supplier_id: Optional[int], company_id: int):
    """El proveedor debe pertenecer a la empresa del usuario y estar activo."""
    if supplier_id is None:
        return
    exists = db.query(models.Supplier.id).filter(
        models.Supplier.id == supplier_id,
        models.Supplier.company_id == company_id,
        models.Supplier.is_active == True,  # noqa: E712
    ).first()
    if not exists:
        raise HTTPException(status_code=400, detail="El proveedor no existe en tu empresa o está inactivo")


def _with_abc(db: Session, products, company_id: int):
    """Adjunta abc_category (de la última ejecución ABC, o None) a cada producto."""
    cats = latest_categories(db, company_id)
    rops = {}
    ids = [p.id for p in products]
    if ids:
        rops = {pid: prm for pid, prm in db.query(models.InventoryParameter.product_id, models.InventoryParameter)
                .filter(models.InventoryParameter.product_id.in_(ids)).all()}
    for p in products:
        p.abc_category = cats.get(p.id)
        prm = rops.get(p.id)
        p.reorder_point = float(prm.reorder_point) if prm is not None and prm.reorder_point is not None else None
        p.needs_reorder = needs_reorder(p.stock, prm)
    return products


def _check_code_unique(db: Session, company_id: int, code: str, exclude_id: Optional[int] = None):
    """Unicidad por empresa sin distinguir mayúsculas ni espacios en los extremos."""
    q = db.query(models.Product.is_active).filter(
        models.Product.company_id == company_id,
        func.lower(func.trim(models.Product.code)) == code.strip().lower(),
    )
    if exclude_id is not None:
        q = q.filter(models.Product.id != exclude_id)
    rows = q.all()
    if not rows:
        return
    if any(r[0] for r in rows):
        raise HTTPException(status_code=409, detail=f"Ya existe un producto con el código «{code}» en tu empresa")
    raise HTTPException(status_code=409, detail="El código ya pertenece a un producto eliminado; usa otro código")


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("", response_model=List[schemas.ProductOut], dependencies=[Depends(require_roles(*READ_ROLES))])
def list_products(
    category_id: Optional[int] = None,
    line: Optional[str] = None,
    search: Optional[str] = None,
    low_stock: Optional[bool] = None,
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(get_current_user),
):
    if include_inactive and current_user.role != R.company_admin:
        raise HTTPException(status_code=403, detail="Solo la administradora puede ver los productos eliminados")
    q = db.query(models.Product).options(
        joinedload(models.Product.category), joinedload(models.Product.supplier),
    ).filter(models.Product.company_id == company_id)
    if not include_inactive:
        q = q.filter(models.Product.is_active == True)
    if category_id:
        q = q.filter(models.Product.category_id == category_id)
    if line and line.strip():
        q = q.join(models.Category, models.Product.category_id == models.Category.id).filter(
            func.lower(models.Category.line) == line.strip().lower()
        )
    if search and search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        q = q.filter(or_(
            models.Product.name.ilike(pattern, escape="\\"),
            models.Product.code.ilike(pattern, escape="\\"),
        ))
    if low_stock:
        q = q.filter(models.Product.stock <= models.Product.stock_minimum)
    return _with_abc(db, q.order_by(models.Product.name).all(), company_id)


@router.post("", response_model=schemas.ProductOut, status_code=201,
             dependencies=[Depends(require_roles(*WRITE_ROLES))])
def create_product(
    payload: schemas.ProductCreate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(get_current_user),
):
    _validate_category(db, payload.category_id, company_id)
    _validate_supplier(db, payload.supplier_id, company_id)
    _check_code_unique(db, company_id, payload.code)
    product = models.Product(company_id=company_id, **payload.model_dump())
    db.add(product)
    try:
        db.flush()
        if (product.stock or 0) > 0:
            # El stock inicial entra como movimiento, para conservar la trazabilidad.
            db.add(models.InventoryMovement(
                company_id=company_id,
                product_id=product.id,
                user_id=current_user.id,
                movement_type="in",
                quantity=product.stock,
                previous_stock=0,
                new_stock=product.stock,
                reason="Stock inicial",
                reason_code="stock_inicial",
            ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Ya existe un producto con el código «{payload.code}» en tu empresa")
    db.refresh(product)
    return _with_abc(db, [product], company_id)[0]


@router.get("/{product_id}", response_model=schemas.ProductOut,
            dependencies=[Depends(require_roles(*READ_ROLES))])
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = db.query(models.Product).options(
        joinedload(models.Product.category), joinedload(models.Product.supplier),
    ).filter(
        models.Product.id == product_id,
        models.Product.company_id == company_id,
        models.Product.is_active == True,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return _with_abc(db, [product], company_id)[0]


@router.put("/{product_id}", response_model=schemas.ProductOut,
            dependencies=[Depends(require_roles(*WRITE_ROLES))])
def update_product(
    product_id: int,
    payload: schemas.ProductUpdate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = db.query(models.Product).filter(
        models.Product.id == product_id,
        models.Product.company_id == company_id,
        models.Product.is_active == True,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    data = payload.model_dump(exclude_unset=True)
    for key in ("code", "name"):  # columnas obligatorias: un null explícito se ignora
        if key in data and data[key] is None:
            data.pop(key)
    if data.get("category_id") is not None:
        _validate_category(db, data["category_id"], company_id)
    if data.get("supplier_id") is not None:
        _validate_supplier(db, data["supplier_id"], company_id)
    if "code" in data:
        _check_code_unique(db, company_id, data["code"], exclude_id=product.id)
    supplier_changed = "supplier_id" in data and data["supplier_id"] != product.supplier_id
    for key, value in data.items():
        setattr(product, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe un producto con ese código en tu empresa")
    if supplier_changed:  # el tiempo de entrega cambia con el proveedor (T6)
        safe_recalculate(db, company_id, [product.id])
    db.refresh(product)
    return _with_abc(db, [product], company_id)[0]


@router.post("/{product_id}/reactivate", response_model=schemas.ProductOut,
             dependencies=[Depends(require_roles(*WRITE_ROLES))])
def reactivate_product(
    product_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = db.query(models.Product).filter(
        models.Product.id == product_id,
        models.Product.company_id == company_id,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    if product.is_active:
        raise HTTPException(status_code=409, detail="El producto ya está activo")
    product.is_active = True
    db.commit()
    db.refresh(product)
    return _with_abc(db, [product], company_id)[0]


@router.delete("/{product_id}", status_code=204,
               dependencies=[Depends(require_roles(*WRITE_ROLES))])
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    product = db.query(models.Product).filter(
        models.Product.id == product_id,
        models.Product.company_id == company_id,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    product.is_active = False
    db.commit()
