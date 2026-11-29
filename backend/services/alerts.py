"""Generacion y resolucion de alertas (HU-017, HU-018; decision D-23).

Una alerta esta abierta mientras `resolved_at` es nulo. Mientras exista una abierta del mismo tipo para un
producto no se crea otra. Ninguna funcion confirma la transaccion; las variantes `safe_*` aislan cualquier
falla en un savepoint para no interrumpir la operacion principal.
"""
import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Iterable, Optional

from sqlalchemy.orm import Session

import models
from services import reorder

logger = logging.getLogger("imvex.alerts")

REORDER = "reorder"
DEAD_STOCK = "dead_stock"


def _label(product: models.Product) -> str:
    return f"{product.code} {product.name}" if product.code else product.name


def _open_alert(db: Session, product_id: int, alert_type: str) -> Optional[models.Alert]:
    return (
        db.query(models.Alert)
        .filter(models.Alert.product_id == product_id, models.Alert.alert_type == alert_type,
                models.Alert.resolved_at.is_(None))
        .order_by(models.Alert.id).first()
    )


def _now() -> datetime:
    return datetime.now(timezone.utc)


def evaluate_reorder_product(db: Session, product: models.Product,
                             param: Optional[models.InventoryParameter]) -> None:
    """Paso 10 de la Tabla 36. Crea la alerta si status = ok y stock <= ROP (sin duplicar) y la resuelve
    cuando el stock vuelve a superar el ROP o el producto deja de ser calculable."""
    open_alert = _open_alert(db, product.id, REORDER)
    stock = product.stock or 0
    calculable = (param is not None and param.status == reorder.OK and param.reorder_point is not None
                  and product.is_active)
    if calculable and stock <= param.reorder_point:
        if open_alert is None:
            rop = Decimal(param.reorder_point)
            db.add(models.Alert(
                company_id=product.company_id, product_id=product.id, alert_type=REORDER,
                message=f"{_label(product)}: stock {stock} ≤ punto de reorden {rop:.2f}",
                stock_at_alert=stock, reorder_point_at_alert=rop,
            ))
    elif open_alert is not None:
        open_alert.resolved_at = _now()
    _resolve_dead_stock(db, product)


def _resolve_dead_stock(db: Session, product: models.Product) -> None:
    """D-23: la alerta de stock muerto se resuelve sola cuando el stock llega a 0 o el producto vuelve a venderse
    (una venta completada posterior a la alerta)."""
    alert = _open_alert(db, product.id, DEAD_STOCK)
    if alert is None:
        return
    sold_again = db.query(models.Sale.id).join(models.SaleItem, models.SaleItem.sale_id == models.Sale.id).filter(
        models.Sale.company_id == product.company_id, models.Sale.status == "completed",
        models.SaleItem.product_id == product.id, models.Sale.sale_date > alert.created_at,
    ).first() is not None
    if (product.stock or 0) <= 0 or sold_again:
        alert.resolved_at = _now()


def evaluate_reorder_alerts(db: Session, company_id: int, product_ids: Iterable[int]) -> None:
    ids = sorted(set(product_ids))
    if not ids:
        return
    products = db.query(models.Product).filter(
        models.Product.company_id == company_id, models.Product.id.in_(ids)).all()
    params = {p.product_id: p for p in db.query(models.InventoryParameter).filter(
        models.InventoryParameter.product_id.in_(ids)).all()}
    for product in products:
        evaluate_reorder_product(db, product, params.get(product.id))
    db.flush()


def safe_evaluate_product(db: Session, product: models.Product,
                          param: Optional[models.InventoryParameter]) -> None:
    """Evalua dentro de un savepoint: una falla se registra y no afecta la transaccion en curso."""
    try:
        with db.begin_nested():
            evaluate_reorder_product(db, product, param)
    except Exception:
        logger.exception("Fallo la evaluacion de la alerta de reposicion (producto %s)", product.id)


def safe_evaluate_alerts(db: Session, company_id: int, product_ids: Iterable[int]) -> None:
    """Reevalua las alertas de reposicion y confirma; jamas propaga un error (disparo automatico)."""
    ids = sorted(set(product_ids))
    if not ids:
        return
    try:
        evaluate_reorder_alerts(db, company_id, ids)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Fallo la evaluacion de alertas de reposicion (empresa %s, productos %s)", company_id, ids)


def sync_dead_stock_alerts(db: Session, company_id: int, items: list, resolve: bool = True) -> int:
    """Crea las alertas `dead_stock` de los productos detectados (sin duplicar) y resuelve las de los que ya no
    califican (solo si `resolve`; una ejecucion con un umbral distinto al de la empresa
    unicamente crea). `items` son los productos detectados (dicts con product_id, days_without_rotation,
    immobilized_value, stock, code, name). Devuelve cuantas alertas nuevas se crearon."""
    detected = {i["product_id"] for i in items}
    open_alerts = db.query(models.Alert).filter(
        models.Alert.company_id == company_id, models.Alert.alert_type == DEAD_STOCK,
        models.Alert.resolved_at.is_(None)).all()
    already_open = {a.product_id for a in open_alerts}
    now = _now()
    for a in open_alerts:
        if resolve and a.product_id not in detected:
            a.resolved_at = now
    created = 0
    for i in items:
        if i["product_id"] in already_open:
            continue
        label = f'{i["code"]} {i["name"]}' if i.get("code") else i["name"]
        db.add(models.Alert(
            company_id=company_id, product_id=i["product_id"], alert_type=DEAD_STOCK,
            message=(f'{label}: {i["days_without_rotation"]} días sin rotación, '
                     f'S/ {Decimal(i["immobilized_value"]):.2f} inmovilizados'),
            stock_at_alert=i["stock"], days_without_rotation=i["days_without_rotation"],
            immobilized_value=i["immobilized_value"],
        ))
        created += 1
    db.flush()
    return created
