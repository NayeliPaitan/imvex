from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from typing import List
import models, schemas
from database import get_db
from auth import require_roles, get_company_id, get_current_user
from timeutils import lima_day_bounds, lima_month_bounds

R = models.UserRole
router = APIRouter(prefix="/api/inventory", tags=["inventory"])

# Categorías: lectura también para el POS; movimientos solo administración de inventario.
CATALOG_READ = require_roles(R.company_admin, R.inventory_manager, R.company_user)
INVENTORY_ROLES = require_roles(R.company_admin, R.inventory_manager)


# ─── Categories ───────────────────────────────────────────────────────────────

def _with_count(db: Session, cats, company_id: int):
    """Adjunta product_count (productos activos) a cada categoría."""
    counts = dict(
        db.query(models.Product.category_id, func.count(models.Product.id))
        .filter(models.Product.company_id == company_id, models.Product.is_active == True,
                models.Product.category_id.isnot(None))
        .group_by(models.Product.category_id).all()
    )
    for c in cats:
        c.product_count = counts.get(c.id, 0)
    return cats


def _check_name_unique(db: Session, company_id: int, name: str, exclude_id: int = None):
    q = db.query(models.Category.id).filter(
        models.Category.company_id == company_id,
        func.lower(models.Category.name) == name.lower(),
    )
    if exclude_id is not None:
        q = q.filter(models.Category.id != exclude_id)
    if q.first():
        raise HTTPException(status_code=409, detail=f"Ya existe una categoría llamada «{name}» en tu empresa")


@router.get("/categories", response_model=List[schemas.CategoryOut], dependencies=[Depends(CATALOG_READ)])
def list_categories(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    cats = db.query(models.Category).filter(
        models.Category.company_id == company_id
    ).order_by(models.Category.name).all()
    return _with_count(db, cats, company_id)


@router.post("/categories", response_model=schemas.CategoryOut, status_code=201,
             dependencies=[Depends(INVENTORY_ROLES)])
def create_category(
    payload: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    _check_name_unique(db, company_id, payload.name)
    cat = models.Category(company_id=company_id, **payload.model_dump())
    db.add(cat)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail=f"Ya existe una categoría llamada «{payload.name}» en tu empresa")
    db.refresh(cat)
    return _with_count(db, [cat], company_id)[0]


@router.put("/categories/{cat_id}", response_model=schemas.CategoryOut,
            dependencies=[Depends(INVENTORY_ROLES)])
def update_category(
    cat_id: int,
    payload: schemas.CategoryUpdate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    cat = db.query(models.Category).filter(
        models.Category.id == cat_id,
        models.Category.company_id == company_id,
    ).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is None:
        data.pop("name")
    if "name" in data:
        _check_name_unique(db, company_id, data["name"], exclude_id=cat.id)
    for key, value in data.items():
        setattr(cat, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe una categoría con ese nombre en tu empresa")
    db.refresh(cat)
    return _with_count(db, [cat], company_id)[0]


@router.delete("/categories/{cat_id}", status_code=204, dependencies=[Depends(INVENTORY_ROLES)])
def delete_category(
    cat_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    cat = db.query(models.Category).filter(
        models.Category.id == cat_id,
        models.Category.company_id == company_id
    ).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    active = db.query(models.Product).filter(
        models.Product.category_id == cat.id,
        models.Product.is_active == True,
    ).count()
    if active:
        raise HTTPException(
            status_code=409,
            detail=f"No se puede eliminar la categoría: tiene {active} producto(s) activo(s). "
                   "Reasígnalos o elimínalos primero.",
        )
    # Los productos inactivos se conservan (historial de ventas); solo pierden la categoría.
    db.query(models.Product).filter(models.Product.category_id == cat.id).update(
        {models.Product.category_id: None}, synchronize_session=False)
    db.delete(cat)
    db.commit()


# ─── Movements ────────────────────────────────────────────────────────────────

@router.get("/movements", response_model=List[schemas.MovementOut], dependencies=[Depends(INVENTORY_ROLES)])
def list_movements(
    product_id: int = None,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    q = db.query(models.InventoryMovement).filter(
        models.InventoryMovement.company_id == company_id
    )
    if product_id:
        q = q.filter(models.InventoryMovement.product_id == product_id)
    return q.order_by(models.InventoryMovement.created_at.desc()).limit(200).all()


@router.post("/movements", response_model=schemas.MovementOut, status_code=201,
             dependencies=[Depends(INVENTORY_ROLES)])
def create_movement(
    payload: schemas.MovementCreate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(get_current_user),
):
    if payload.movement_type not in ("in", "out", "adjustment"):
        raise HTTPException(status_code=400, detail="Tipo de movimiento inválido")

    # Bloqueo de fila: evita que dos operaciones simultáneas lean el mismo stock
    product = db.query(models.Product).filter(
        models.Product.id == payload.product_id,
        models.Product.company_id == company_id,
    ).with_for_update().first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    prev_stock = product.stock or 0
    if payload.movement_type == "in":
        product.stock = prev_stock + payload.quantity
    elif payload.movement_type == "out":
        if prev_stock < payload.quantity:
            raise HTTPException(status_code=400, detail="Stock insuficiente")
        product.stock = prev_stock - payload.quantity
    else:  # adjustment: fija el stock final
        product.stock = payload.quantity

    movement = models.InventoryMovement(
        company_id=company_id,
        product_id=payload.product_id,
        user_id=current_user.id,
        movement_type=payload.movement_type,
        quantity=payload.quantity,
        previous_stock=prev_stock,
        new_stock=product.stock,
        reason=payload.reason,
    )
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return movement


# ─── Dashboard ────────────────────────────────────────────────────────────────

@router.get("/dashboard", dependencies=[Depends(require_roles(R.company_admin))])
def dashboard_stats(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    day_start, day_end = lima_day_bounds()
    month_start, month_end = lima_month_bounds()

    total_products = db.query(models.Product).filter(
        models.Product.company_id == company_id,
        models.Product.is_active == True
    ).count()

    low_stock = db.query(models.Product).filter(
        models.Product.company_id == company_id,
        models.Product.is_active == True,
        models.Product.stock <= models.Product.stock_minimum
    ).count()

    sales_today = db.query(func.coalesce(func.sum(models.Sale.total_amount), 0)).filter(
        models.Sale.company_id == company_id,
        models.Sale.sale_date >= day_start,
        models.Sale.sale_date < day_end,
    ).scalar()

    sales_month = db.query(func.coalesce(func.sum(models.Sale.total_amount), 0)).filter(
        models.Sale.company_id == company_id,
        models.Sale.sale_date >= month_start,
        models.Sale.sale_date < month_end,
    ).scalar()

    # Top 5 products by sales quantity this month
    top_raw = (
        db.query(
            models.Product.name,
            func.sum(models.SaleItem.quantity).label("qty"),
            func.sum(models.SaleItem.subtotal).label("revenue"),
        )
        .join(models.SaleItem, models.SaleItem.product_id == models.Product.id)
        .join(models.Sale, models.Sale.id == models.SaleItem.sale_id)
        .filter(
            models.Sale.company_id == company_id,
            models.Sale.sale_date >= month_start,
            models.Sale.sale_date < month_end,
        )
        .group_by(models.Product.name)
        .order_by(func.sum(models.SaleItem.quantity).desc())
        .limit(5)
        .all()
    )

    recent_sales = (
        db.query(models.Sale)
        .filter(models.Sale.company_id == company_id)
        .order_by(models.Sale.sale_date.desc())
        .limit(5)
        .all()
    )

    return {
        "total_products": total_products,
        "low_stock_count": low_stock,
        "total_sales_today": float(sales_today),
        "total_sales_month": float(sales_month),
        "top_products": [
            {"name": r.name, "qty": int(r.qty), "revenue": float(r.revenue)}
            for r in top_raw
        ],
        "recent_sales": [
            {
                "id": s.id,
                "total": float(s.total_amount),
                "date": s.sale_date.isoformat(),
                "status": s.status,
            }
            for s in recent_sales
        ],
    }


# ─── My company info (for POS boleta) ────────────────────────────────────────

@router.get("/company-info", dependencies=[Depends(CATALOG_READ)])
def my_company_info(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    company = db.query(models.Company).filter(models.Company.id == company_id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Empresa no encontrada")
    return {
        "id": company.id,
        "name": company.name,
        "ruc": company.ruc,
        "address": company.address,
        "phone": company.phone,
        "email": company.email,
        "logo_url": company.logo_url,
    }
