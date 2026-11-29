from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from datetime import date
from decimal import Decimal
from typing import List, Optional
from fastapi import Query
import models, schemas
from database import get_db
from auth import require_roles, get_company_id, get_current_user
from timeutils import lima_day_bounds, lima_month_bounds
from services.alerts import safe_evaluate_alerts
from services.reorder_runner import safe_recalculate

R = models.UserRole
MAX_STOCK = 2_147_483_647
MAX_TOTAL = Decimal("9999999999.99")  # Numeric(12, 2)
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

@router.get("/movements", response_model=schemas.MovementList, dependencies=[Depends(INVENTORY_ROLES)])
def list_movements(
    product_id: Optional[int] = None,
    movement_type: Optional[str] = None,
    reason_code: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    M = models.InventoryMovement
    q = (
        db.query(M, models.User.full_name, models.User.username, models.Product.code, models.Product.name)
        .join(models.Product, models.Product.id == M.product_id)
        .outerjoin(models.User, models.User.id == M.user_id)
        .filter(M.company_id == company_id)
    )
    if product_id:
        q = q.filter(M.product_id == product_id)
    if movement_type:
        q = q.filter(M.movement_type == movement_type)
    if reason_code:
        q = q.filter(M.reason_code == reason_code)
    # Rango de días de Lima (inclusive en ambos extremos)
    if date_from:
        q = q.filter(M.created_at >= lima_day_bounds(date_from)[0])
    if date_to:
        q = q.filter(M.created_at < lima_day_bounds(date_to)[1])
    total = q.count()
    rows = q.order_by(M.created_at.desc(), M.id.desc()).offset(offset).limit(limit).all()
    items = []
    for m, full_name, username, code, name in rows:
        out = schemas.MovementOut.model_validate(m)
        out.user_name = full_name or username
        out.product_code = code
        out.product_name = name
        items.append(out)
    return schemas.MovementList(total=total, items=items)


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

    if (payload.movement_type == "out" and payload.reason_code == "venta"
            and not product.is_active):
        # Crea una venta: igual que el POS, exige producto activo.
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    prev_stock = product.stock or 0
    reference_id = None
    if payload.movement_type == "in":
        if prev_stock + payload.quantity > MAX_STOCK:
            raise HTTPException(status_code=400, detail="El stock resultante excede el máximo permitido")
        product.stock = prev_stock + payload.quantity
    elif payload.movement_type == "out":
        if prev_stock < payload.quantity:
            raise HTTPException(status_code=400, detail="Stock insuficiente")
        product.stock = prev_stock - payload.quantity
        if payload.reason_code == "venta":
            # Salida por venta: crea además la venta (demanda) en la misma transacción.
            unit_price = Decimal(product.sale_price or 0)
            subtotal = unit_price * payload.quantity
            if subtotal > MAX_TOTAL:
                raise HTTPException(status_code=400, detail="El total de la venta excede el máximo permitido")
            sale = models.Sale(
                company_id=company_id,
                user_id=current_user.id,
                total_amount=subtotal,
                discount=Decimal("0"),
                payment_method="efectivo",
                notes="Salida por venta registrada en Inventario",
                source="inventory",
            )
            db.add(sale)
            db.flush()
            db.add(models.SaleItem(
                sale_id=sale.id, product_id=product.id,
                quantity=payload.quantity, unit_price=unit_price, subtotal=subtotal,
            ))
            reference_id = sale.id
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
        reason_code=payload.reason_code,
        reference_id=reference_id,
    )
    db.add(movement)
    db.commit()
    if payload.movement_type in ("out", "adjustment"):
        # T6: las salidas y ajustes recalculan SS/ROP; una entrada no cambia la demanda
        # (needs_reorder se evalua siempre con el stock actual).
        safe_recalculate(db, company_id, [payload.product_id])
    else:
        # Una entrada reevalua la alerta de reposicion con el stock nuevo (se resuelve si supera el ROP)
        safe_evaluate_alerts(db, company_id, [payload.product_id])
    db.refresh(movement)
    out = schemas.MovementOut.model_validate(movement)
    out.user_name = current_user.full_name or current_user.username
    out.product_code = product.code
    out.product_name = product.name
    return out


# ─── Kardex ───────────────────────────────────────────────────────────────────

@router.get("/kardex/{product_id}", dependencies=[Depends(INVENTORY_ROLES)])
def kardex(
    product_id: int,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    """Kardex de un producto: saldo inicial, movimientos en orden cronológico y saldo final.
    El rango de fechas son días de Lima (inclusive)."""
    product = db.query(models.Product).filter(
        models.Product.id == product_id, models.Product.company_id == company_id,
    ).first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(status_code=400, detail="La fecha final no puede ser anterior a la inicial")

    M = models.InventoryMovement
    base = db.query(M).filter(M.company_id == company_id, M.product_id == product.id)
    q = base
    if date_from:
        q = q.filter(M.created_at >= lima_day_bounds(date_from)[0])
    if date_to:
        q = q.filter(M.created_at < lima_day_bounds(date_to)[1])
    movements = q.order_by(M.created_at.asc(), M.id.asc()).all()

    if movements:
        opening = movements[0].previous_stock or 0
    else:
        prior = None
        if date_from:
            prior = base.filter(M.created_at < lima_day_bounds(date_from)[0]).order_by(
                M.created_at.desc(), M.id.desc()).first()
        if prior is not None:
            opening = prior.new_stock or 0
        else:
            # sin movimientos previos: el saldo antes de la primera operación posterior
            later = base.order_by(M.created_at.asc(), M.id.asc()).first()
            opening = (later.previous_stock or 0) if later is not None else (product.stock or 0)

    user_ids = {m.user_id for m in movements if m.user_id}
    names = {}
    if user_ids:
        names = {uid: (full or uname) for uid, full, uname in
                 db.query(models.User.id, models.User.full_name, models.User.username)
                 .filter(models.User.id.in_(user_ids)).all()}

    rows = []
    total_in = total_out = 0
    balance = opening
    for m in movements:
        prev = m.previous_stock or 0
        new = m.new_stock if m.new_stock is not None else prev
        if m.movement_type == "in":
            entrada, salida = m.quantity, 0
        elif m.movement_type == "out":
            entrada, salida = 0, m.quantity
        else:  # ajuste: la diferencia entre el saldo anterior y el que fija
            entrada, salida = max(new - prev, 0), max(prev - new, 0)
        total_in += entrada
        total_out += salida
        balance = new
        document = f"Venta #{m.reference_id}" if m.reference_id and m.reason_code == "venta" else (
            f"Ref. #{m.reference_id}" if m.reference_id else None)
        rows.append({
            "id": m.id,
            "date": m.created_at.isoformat(),
            "movement_type": m.movement_type,
            "reason_code": m.reason_code,
            "document": document,
            "reference_id": m.reference_id,
            "entrada": entrada,
            "salida": salida,
            "saldo": new,
            "user_name": names.get(m.user_id),
            "note": m.reason,
        })
    return {
        "product": {"id": product.id, "code": product.code, "name": product.name, "unit": product.unit,
                    "stock": product.stock, "is_active": product.is_active},
        "date_from": date_from.isoformat() if date_from else None,
        "date_to": date_to.isoformat() if date_to else None,
        "saldo_inicial": opening,
        "rows": rows,
        "total_entradas": total_in,
        "total_salidas": total_out,
        "saldo_final": balance if movements else opening,
    }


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
        models.Sale.source != "import",
    ).scalar()

    sales_month = db.query(func.coalesce(func.sum(models.Sale.total_amount), 0)).filter(
        models.Sale.company_id == company_id,
        models.Sale.sale_date >= month_start,
        models.Sale.sale_date < month_end,
        models.Sale.source != "import",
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
            models.Sale.source != "import",
        )
        .group_by(models.Product.name)
        .order_by(func.sum(models.SaleItem.quantity).desc())
        .limit(5)
        .all()
    )

    recent_sales = (
        db.query(models.Sale)
        .filter(models.Sale.company_id == company_id, models.Sale.source != "import")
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
