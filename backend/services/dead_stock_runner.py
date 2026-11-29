"""Analisis y ejecucion de la deteccion de capital inmovilizado (HU-018 y HU-019; decisiones D-09, D-21 a D-24)."""
import logging
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from services import alerts
from services.abc_runner import get_settings, latest_categories
from services.dead_stock import detect_dead_stock
from timeutils import to_lima, today_lima

logger = logging.getLogger("imvex.dead_stock")

THRESHOLDS = (90, 180, 365)


def _day(dt) -> Optional[Any]:
    return to_lima(dt).date() if dt else None


def _collect(db: Session, company_id: int, products: List[models.Product]) -> List[Dict[str, Any]]:
    """Datos de entrada de `detect_dead_stock` para los productos dados (fechas en dia de Lima)."""
    first_entries = dict(
        db.query(models.InventoryMovement.product_id, func.min(models.InventoryMovement.created_at))
        .filter(models.InventoryMovement.company_id == company_id, models.InventoryMovement.movement_type == "in")
        .group_by(models.InventoryMovement.product_id).all()
    )
    sales = {
        pid: (first, last) for pid, first, last in
        db.query(models.SaleItem.product_id, func.min(models.Sale.sale_date), func.max(models.Sale.sale_date))
        .join(models.Sale, models.Sale.id == models.SaleItem.sale_id)
        .filter(models.Sale.company_id == company_id, models.Sale.status == "completed")  # D-21: cualquier origen
        .group_by(models.SaleItem.product_id).all()
    }
    items = []
    for p in products:
        first_sale, last_sale = sales.get(p.id, (None, None))
        items.append({
            "product_id": p.id,
            "stock": p.stock or 0,
            "unit_cost": p.unit_cost or 0,
            "first_entry_date": _day(first_entries.get(p.id)),
            "first_sale_date": _day(first_sale),
            "last_sale_date": _day(last_sale),
        })
    return items


def _totals(detected: List[Dict[str, Any]], inventory_total: Decimal) -> Dict[str, Any]:
    total = sum((i["immobilized_value"] for i in detected), Decimal("0"))
    pct = round(float(total * 100 / inventory_total), 2) if inventory_total > 0 else None  # Tabla 3
    return {
        "products_count": len(detected),
        "total_immobilized_value": total,
        "inventory_total_value": inventory_total,
        "immobilized_percentage": pct,
        "max_days_without_rotation": max((i["days_without_rotation"] for i in detected), default=None),
    }


def _raw_analysis(db: Session, company_id: int, threshold: int) -> Dict[str, Any]:
    products = db.query(models.Product).filter(
        models.Product.company_id == company_id, models.Product.is_active == True,  # noqa: E712
    ).order_by(models.Product.id).all()
    by_id = {p.id: p for p in products}
    cats = latest_categories(db, company_id)
    detected, incidents = detect_dead_stock(_collect(db, company_id, products), threshold, today_lima())
    for d in detected:
        p = by_id[d["product_id"]]
        d.update(code=p.code, name=p.name, abc_category=cats.get(p.id))
    detected.sort(key=lambda d: (-d["immobilized_value"], d["product_id"]))
    for inc in incidents:
        p = by_id[inc["product_id"]]
        inc.update(code=p.code, name=p.name)
    inventory_total = sum((Decimal(p.stock) * Decimal(p.unit_cost or 0) for p in products if (p.stock or 0) > 0),
                          Decimal("0"))
    return {"threshold_days": threshold, "items": detected, "incidents": incidents,
            **_totals(detected, inventory_total)}


def _item_out(d: Dict[str, Any]) -> Dict[str, Any]:
    last = d.get("last_sale_date")
    return {
        "product_id": d["product_id"], "code": d.get("code"), "name": d.get("name"),
        "abc_category": d.get("abc_category"),
        "days_without_rotation": d["days_without_rotation"],
        "last_sale_date": last.isoformat() if last else None,
        "stock": d["stock"], "unit_cost": float(d["unit_cost"]),
        "immobilized_value": float(d["immobilized_value"]),
    }


def _out(raw: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "threshold_days": raw["threshold_days"],
        "products_count": raw["products_count"],
        "total_immobilized_value": float(raw["total_immobilized_value"]),
        "inventory_total_value": float(raw["inventory_total_value"]),
        "immobilized_percentage": raw["immobilized_percentage"],
        "max_days_without_rotation": raw["max_days_without_rotation"],
        "items": [_item_out(d) for d in raw["items"]],
        "incidents": raw["incidents"],
    }


def analyze(db: Session, company_id: int, threshold: int) -> Dict[str, Any]:
    """Analisis en vivo de los productos activos; no guarda nada."""
    return _out(_raw_analysis(db, company_id, threshold))


def run_detection(db: Session, company_id: int, threshold: int, trigger: str = "manual",
                  user_id: Optional[int] = None) -> models.DeadStockRun:
    """Guarda la ejecucion y sus registros, genera las alertas `dead_stock` sin duplicar (D-23) y resuelve las de
    los productos que ya no califican. La generacion de alertas no puede impedir que se guarde la ejecucion."""
    if trigger not in ("manual", "scheduled"):
        raise ValueError("trigger debe ser 'manual' o 'scheduled'")
    try:
        raw = _raw_analysis(db, company_id, threshold)
        run = models.DeadStockRun(
            company_id=company_id, user_id=user_id, trigger=trigger, threshold_days=threshold,
            products_count=raw["products_count"], total_immobilized_value=raw["total_immobilized_value"],
            inventory_total_value=raw["inventory_total_value"],
        )
        db.add(run)
        db.flush()
        for d in raw["items"]:
            db.add(models.DeadStockRecord(
                run_id=run.id, company_id=company_id, product_id=d["product_id"],
                days_without_rotation=d["days_without_rotation"], stock=d["stock"], unit_cost=d["unit_cost"],
                immobilized_value=d["immobilized_value"], last_sale_date=d["last_sale_date"],
            ))
        try:
            with db.begin_nested():
                # Solo las ejecuciones con el umbral de la empresa resuelven alertas de productos que ya no califican
                alerts.sync_dead_stock_alerts(db, company_id, raw["items"],
                                              resolve=threshold == get_settings(db, company_id).dead_stock_days)
        except Exception:
            logger.exception("Fallo la generacion de alertas de stock muerto (empresa %s)", company_id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(run)
    return run


def run_summary(run: models.DeadStockRun) -> Dict[str, Any]:
    total, inv = Decimal(run.total_immobilized_value or 0), Decimal(run.inventory_total_value or 0)
    return {
        "id": run.id,
        "trigger": run.trigger,
        "threshold_days": run.threshold_days,
        "executed_at": run.executed_at.isoformat() if run.executed_at else None,
        "products_count": run.products_count,
        "total_immobilized_value": float(total),
        "inventory_total_value": float(inv),
        "immobilized_percentage": round(float(total * 100 / inv), 2) if inv > 0 else None,
        "user_name": (run.user.full_name or run.user.username) if run.user else None,
    }


def run_detail(db: Session, run: models.DeadStockRun) -> Dict[str, Any]:
    rows = (
        db.query(models.DeadStockRecord, models.Product)
        .join(models.Product, models.Product.id == models.DeadStockRecord.product_id)
        .filter(models.DeadStockRecord.run_id == run.id)
        .order_by(models.DeadStockRecord.immobilized_value.desc(), models.DeadStockRecord.product_id).all()
    )
    cats = latest_categories(db, run.company_id)
    items = [_item_out({
        "product_id": p.id, "code": p.code, "name": p.name, "abc_category": cats.get(p.id),
        "days_without_rotation": r.days_without_rotation, "last_sale_date": r.last_sale_date,
        "stock": r.stock, "unit_cost": r.unit_cost, "immobilized_value": r.immobilized_value,
    }) for r, p in rows]
    summary = run_summary(run)
    summary["max_days_without_rotation"] = max((i["days_without_rotation"] for i in items), default=None)
    return {"run": summary, **{k: summary[k] for k in (
        "threshold_days", "products_count", "total_immobilized_value", "inventory_total_value",
        "immobilized_percentage", "max_days_without_rotation")}, "items": items}
