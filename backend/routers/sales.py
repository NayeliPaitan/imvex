from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from typing import Dict, List
from decimal import Decimal

from database import get_db
import models, schemas
from auth import require_roles, get_company_id, get_current_user
from timeutils import today_lima, lima_day_bounds, to_lima
from services.reorder_runner import safe_recalculate

R = models.UserRole
router = APIRouter(
    prefix="/api/sales", tags=["sales"],
    dependencies=[Depends(require_roles(R.company_admin, R.company_user))],
)


@router.get("", response_model=List[schemas.SaleOut])
def list_sales(
    include_imported: bool = False,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    q = (
        db.query(models.Sale)
        .options(joinedload(models.Sale.items).joinedload(models.SaleItem.product))
        .filter(models.Sale.company_id == company_id)
    )
    if not include_imported:
        q = q.filter(models.Sale.source != "import")
    return (
        q
        .order_by(models.Sale.sale_date.desc())
        .limit(100)
        .all()
    )


@router.get("/today", response_model=List[schemas.SaleOut])
def sales_today(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    """Ventas del día actual (hora Lima)."""
    start, end = lima_day_bounds()
    return (
        db.query(models.Sale)
        .options(joinedload(models.Sale.items).joinedload(models.SaleItem.product))
        .filter(
            models.Sale.company_id == company_id,
            models.Sale.sale_date >= start,
            models.Sale.sale_date < end,
            models.Sale.status == "completed",
            models.Sale.source != "import",  # el historial importado no es dinero del día
        )
        .order_by(models.Sale.sale_date.desc())
        .all()
    )


@router.get("/cierre")
def cierre_caja(
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    """Resumen de cierre de caja del día actual."""
    today = today_lima()
    start, end = lima_day_bounds(today)

    sales = (
        db.query(models.Sale)
        .options(joinedload(models.Sale.items).joinedload(models.SaleItem.product))
        .filter(
            models.Sale.company_id == company_id,
            models.Sale.sale_date >= start,
            models.Sale.sale_date < end,
            models.Sale.status == "completed",
            models.Sale.source != "import",  # el historial importado no es dinero del día
        )
        .all()
    )

    # Group by payment method
    methods = {}
    for s in sales:
        pm = s.payment_method or "efectivo"
        if pm not in methods:
            methods[pm] = {"count": 0, "total": 0.0, "sales": []}
        methods[pm]["count"] += 1
        methods[pm]["total"] += float(s.total_amount)
        methods[pm]["sales"].append(s.id)

    total_general = sum(float(s.total_amount) for s in sales)
    total_descuentos = sum(float(s.discount) for s in sales)
    total_items = sum(sum(i.quantity for i in s.items) for s in sales)

    return {
        "fecha": today.isoformat(),
        "total_ventas": len(sales),
        "total_items": total_items,
        "total_descuentos": total_descuentos,
        "total_general": total_general,
        "por_metodo": methods,
        "detalle": [
            {
                "id": s.id,
                "hora": to_lima(s.sale_date).strftime("%H:%M"),
                "total": float(s.total_amount),
                "descuento": float(s.discount),
                "metodo": s.payment_method,
                "items": [
                    {"producto": i.product.name if i.product else f"#{i.product_id}",
                     "qty": i.quantity, "subtotal": float(i.subtotal)}
                    for i in s.items
                ],
            }
            for s in sales
        ],
    }


@router.post("", response_model=schemas.SaleOut, status_code=201)
def create_sale(
    payload: schemas.SaleCreate,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
    current_user: models.User = Depends(get_current_user),
):
    # Agrupar líneas duplicadas del mismo producto
    requested: Dict[int, int] = {}
    for item in payload.items:
        requested[item.product_id] = requested.get(item.product_id, 0) + item.quantity

    # Bloquear las filas (orden estable por id para evitar interbloqueos) antes de validar stock
    products = (
        db.query(models.Product)
        .filter(
            models.Product.id.in_(list(requested)),
            models.Product.company_id == company_id,
            models.Product.is_active == True,
        )
        .order_by(models.Product.id)
        .with_for_update()
        .all()
    )
    by_id = {p.id: p for p in products}

    subtotal_total = Decimal("0")
    items_to_create = []
    for product_id, quantity in requested.items():
        product = by_id.get(product_id)
        if not product:
            raise HTTPException(status_code=404, detail=f"Producto {product_id} no encontrado")
        if product.stock < quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Stock insuficiente para '{product.name}'. Disponible: {product.stock}"
            )
        unit_price = Decimal(product.sale_price or 0)  # precio fijado por el servidor
        subtotal = unit_price * quantity
        subtotal_total += subtotal
        items_to_create.append((product, quantity, unit_price, subtotal))

    if subtotal_total > Decimal("9999999999.99"):
        raise HTTPException(status_code=400, detail="El total de la venta excede el máximo permitido")
    if payload.discount > subtotal_total:
        raise HTTPException(status_code=400, detail="El descuento no puede superar el subtotal")
    total = subtotal_total - payload.discount

    sale = models.Sale(
        company_id=company_id,
        user_id=current_user.id,
        total_amount=total,
        discount=payload.discount,
        payment_method=payload.payment_method,
        notes=payload.notes,
    )
    db.add(sale)
    db.flush()

    for product, quantity, unit_price, subtotal in items_to_create:
        prev_stock = product.stock
        product.stock -= quantity
        db.add(models.SaleItem(
            sale_id=sale.id,
            product_id=product.id,
            quantity=quantity,
            unit_price=unit_price,
            subtotal=subtotal,
        ))
        db.add(models.InventoryMovement(
            company_id=company_id,
            product_id=product.id,
            user_id=current_user.id,
            movement_type="out",
            quantity=quantity,
            previous_stock=prev_stock,
            new_stock=product.stock,
            reason=f"Venta #{sale.id}",
            reason_code="venta",
            reference_id=sale.id,
        ))

    db.commit()
    safe_recalculate(db, company_id, list(requested))  # T6: tras confirmar la venta; un fallo no la afecta
    db.refresh(sale)
    return sale


@router.get("/{sale_id}", response_model=schemas.SaleOut)
def get_sale(
    sale_id: int,
    db: Session = Depends(get_db),
    company_id: int = Depends(get_company_id),
):
    sale = (
        db.query(models.Sale)
        .options(joinedload(models.Sale.items).joinedload(models.SaleItem.product))
        .filter(models.Sale.id == sale_id, models.Sale.company_id == company_id)
        .first()
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Venta no encontrada")
    return sale
