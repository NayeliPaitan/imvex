from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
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

@router.get("/categories", response_model=List[schemas.CategoryOut], dependencies=[Depends(CATALOG_READ)])
def list_categories(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    return db.query(models.Category).filter(models.Category.company_id == company_id).all()


@router.post("/categories", response_model=schemas.CategoryOut, status_code=201,
             dependencies=[Depends(INVENTORY_ROLES)])
def create_category(
    payload: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    cat = models.Category(company_id=company_id, **payload.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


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
