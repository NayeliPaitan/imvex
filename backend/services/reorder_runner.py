"""Calculo y almacenamiento de SS y ROP por producto (HU-014 a HU-016, decisiones D-17 a D-20).

`recalculate_product` y `recalculate_company` no confirman la transaccion: la confirma quien las llama.
`safe_recalculate` es para los disparos automaticos (T6): jamas propaga un error.
"""
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

import models
from services import alerts, reorder
from services.abc_runner import get_settings
from services.demand import daily_demand
from timeutils import to_lima, today_lima

logger = logging.getLogger("imvex.reorder")

STATUS_LABELS = {
    reorder.OK: "OK",
    reorder.INSUFFICIENT_HISTORY: "Historial insuficiente",
    reorder.NO_LEAD_TIME: "Sin tiempo de entrega",
}


def _dec(value: Optional[float], places: int) -> Optional[Decimal]:
    return None if value is None else Decimal(str(round(value, places)))


def _first_sale_date(db: Session, company_id: int, product_id: int):
    first = (
        db.query(func.min(models.Sale.sale_date))
        .join(models.SaleItem, models.SaleItem.sale_id == models.Sale.id)
        .filter(models.Sale.company_id == company_id, models.Sale.status == "completed",
                models.SaleItem.product_id == product_id)
        .scalar()
    )
    return to_lima(first).date() if first else None


def demand_series(db: Session, company_id: int, product_id: int, window_days: int) -> List[int]:
    """Serie de demanda diaria segun D-18: desde la primera venta (tope `window_days`) hasta hoy, con 0 en los dias sin venta."""
    first = _first_sale_date(db, company_id, product_id)
    if first is None:
        return []
    today = today_lima()
    covered = min((today - first).days + 1, window_days)
    if covered < 1:
        return []
    return [q for _, q in daily_demand(db, company_id, product_id, today - timedelta(days=covered - 1), today)]


def get_or_create_param(db: Session, product: models.Product) -> models.InventoryParameter:
    param = db.query(models.InventoryParameter).filter(models.InventoryParameter.product_id == product.id).first()
    if param is None:
        param = models.InventoryParameter(company_id=product.company_id, product_id=product.id)
        db.add(param)
        db.flush()
    return param


def recalculate_product(db: Session, product: models.Product,
                        settings: Optional[models.CompanySettings] = None) -> models.InventoryParameter:
    """Recalcula y guarda SS/ROP del producto (sin confirmar). Los no calculables dejan los valores en nulo."""
    settings = settings or get_settings(db, product.company_id)
    param = get_or_create_param(db, product)
    # D-19: el tiempo propio prevalece sobre el del proveedor
    lead = param.lead_time_override_days
    if lead is None and product.supplier is not None:
        lead = product.supplier.lead_time_days
    level = param.service_level if param.service_level is not None else settings.service_level
    series = demand_series(db, product.company_id, product.id, settings.demand_window_days)
    res = reorder.compute_reorder(series, lead, float(level), settings.min_history_days)

    param.service_level_used = level
    param.lead_time_used = lead if (lead is not None and lead > 0) else None
    param.history_days = res.history_days
    param.status = res.status
    param.z_value = _dec(res.z_value, 4)
    param.avg_daily_demand = _dec(res.avg_daily_demand, 4)
    param.demand_std = _dec(res.demand_std, 4)
    param.safety_stock = _dec(res.safety_stock, 2)
    param.reorder_point = _dec(res.reorder_point, 2)
    param.calculated_at = datetime.now(timezone.utc)
    db.flush()
    alerts.safe_evaluate_product(db, product, param)  # paso 10 (D-20): alerta de reposicion; no interrumpe el calculo
    return param


def recalculate_company(db: Session, company_id: int) -> int:
    """Recalcula todos los productos activos de la empresa (sin confirmar). Devuelve cuantos."""
    settings = get_settings(db, company_id)
    products = db.query(models.Product).filter(
        models.Product.company_id == company_id, models.Product.is_active == True,  # noqa: E712
    ).order_by(models.Product.id).all()
    for p in products:
        recalculate_product(db, p, settings)
    return len(products)


def safe_recalculate(db: Session, company_id: int, product_ids: Iterable[int]) -> None:
    """Disparo automatico (T6): recalcula y confirma; si falla, registra el error y no afecta la operacion principal."""
    ids = sorted(set(product_ids))
    if not ids:
        return
    try:
        settings = get_settings(db, company_id)
        products = db.query(models.Product).filter(
            models.Product.company_id == company_id, models.Product.id.in_(ids),
            models.Product.is_active == True,  # noqa: E712
        ).order_by(models.Product.id).all()
        for p in products:
            recalculate_product(db, p, settings)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Fallo el recalculo de SS/ROP (empresa %s, productos %s)", company_id, ids)


def safe_recalculate_company(db: Session, company_id: int) -> Optional[int]:
    try:
        n = recalculate_company(db, company_id)
        db.commit()
        return n
    except Exception:
        db.rollback()
        logger.exception("Fallo el recalculo de SS/ROP de la empresa %s", company_id)
        return None


# ─── Presentacion ─────────────────────────────────────────────────────────────

def _f(v) -> Optional[float]:
    return None if v is None else float(v)


def needs_reorder(stock: Optional[int], param: Optional[models.InventoryParameter]) -> bool:
    """D-20: stock actual <= punto de reorden (solo si el producto es calculable)."""
    return bool(param is not None and param.reorder_point is not None and (stock or 0) <= param.reorder_point)


def expressions(param: models.InventoryParameter) -> Dict[str, Optional[str]]:
    """Expresiones numericas coherentes con los valores guardados (null si el producto no es calculable)."""
    if param.status != reorder.OK:
        return {"safety_stock": None, "reorder_point": None}
    z, std, avg = param.z_value, param.demand_std, param.avg_daily_demand
    lead = param.lead_time_used
    return {
        "safety_stock": f"SS = {z:.4f} × {std:.4f} × √{lead} = {param.safety_stock:.2f}",
        "reorder_point": f"ROP = ({avg:.4f} × {lead}) + {param.safety_stock:.2f} = {param.reorder_point:.2f}",
    }


def status_message(param: models.InventoryParameter, min_history_days: int) -> Optional[str]:
    if param.status == reorder.INSUFFICIENT_HISTORY:
        return (f"Historial insuficiente: el producto tiene {param.history_days or 0} día(s) de historial "
                f"y se necesitan al menos {max(min_history_days, 2)}. No se estima ningún valor.")
    if param.status == reorder.NO_LEAD_TIME:
        return ("Sin tiempo de entrega: asigna un proveedor con tiempo de entrega o un tiempo propio "
                "para el producto. No se estima ningún valor.")
    return None


def param_row(product: models.Product, param: Optional[models.InventoryParameter]) -> Dict[str, Any]:
    supplier = product.supplier
    return {
        "product_id": product.id,
        "code": product.code,
        "name": product.name,
        "supplier_id": product.supplier_id,
        "supplier_name": supplier.name if supplier else None,
        "supplier_lead_time_days": supplier.lead_time_days if supplier else None,
        "lead_time_override_days": param.lead_time_override_days if param else None,
        "service_level": _f(param.service_level) if param else None,
        "lead_time_used": param.lead_time_used if param else None,
        "service_level_used": _f(param.service_level_used) if param else None,
        "z_value": _f(param.z_value) if param else None,
        "avg_daily_demand": _f(param.avg_daily_demand) if param else None,
        "demand_std": _f(param.demand_std) if param else None,
        "history_days": param.history_days if param else None,
        "safety_stock": _f(param.safety_stock) if param else None,
        "reorder_point": _f(param.reorder_point) if param else None,
        "stock": product.stock or 0,
        "needs_reorder": needs_reorder(product.stock, param),
        "status": param.status if param else None,
        "status_label": STATUS_LABELS.get(param.status) if param else None,
        "calculated_at": param.calculated_at.isoformat() if param and param.calculated_at else None,
    }


def reorder_items(db: Session, company_id: int) -> List[Dict[str, Any]]:
    """Productos activos por reponer (stock <= ROP, D-20), del mayor faltante al menor. No recalcula nada."""
    P, I = models.Product, models.InventoryParameter
    rows = (
        db.query(P, I).join(I, I.product_id == P.id)
        .options(joinedload(P.supplier))
        .filter(P.company_id == company_id, P.is_active == True,  # noqa: E712
                I.reorder_point.isnot(None), P.stock <= I.reorder_point)
        .all()
    )
    items = []
    for p, i in rows:
        stock = p.stock or 0
        rop = float(i.reorder_point)
        items.append({
            "product_id": p.id, "code": p.code, "name": p.name, "stock": stock, "reorder_point": rop,
            "shortfall": round(rop - stock, 2),
            "supplier_name": p.supplier.name if p.supplier else None,
            "lead_time_days": i.lead_time_used,
        })
    items.sort(key=lambda r: (-r["shortfall"], r["name"], r["product_id"]))
    return items
