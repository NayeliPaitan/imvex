"""Ejecucion de la clasificacion ABC por empresa y consulta de ejecuciones (decisiones D-14 a D-16)."""
from datetime import timedelta
from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from services.abc import classify_abc
from timeutils import lima_day_bounds, today_lima

CATEGORIES = ("A", "B", "C")


def get_settings(db: Session, company_id: int) -> models.CompanySettings:
    """Ajustes de la empresa; se crean con los valores por defecto si no existen."""
    settings = db.get(models.CompanySettings, company_id)
    if settings is None:
        settings = models.CompanySettings(company_id=company_id)
        db.add(settings)
        db.flush()
        db.refresh(settings)
    return settings


def run_abc(db: Session, company_id: int, trigger: str = "manual", user_id: Optional[int] = None) -> models.AbcRun:
    """Clasifica los productos activos de la empresa y guarda la ejecucion y su detalle (una transaccion)."""
    if trigger not in ("manual", "scheduled"):
        raise ValueError("trigger debe ser 'manual' o 'scheduled'")
    try:
        settings = get_settings(db, company_id)
        date_to = today_lima()
        date_from = date_to - timedelta(days=settings.abc_window_days - 1)
        start = lima_day_bounds(date_from)[0]
        end = lima_day_bounds(date_to)[1]

        sold = dict(
            db.query(models.SaleItem.product_id, func.sum(models.SaleItem.quantity))
            .join(models.Sale, models.Sale.id == models.SaleItem.sale_id)
            .filter(
                models.Sale.company_id == company_id,
                models.Sale.status == "completed",
                models.Sale.sale_date >= start,
                models.Sale.sale_date < end,
            )
            .group_by(models.SaleItem.product_id)
            .all()
        )
        products = db.query(models.Product).filter(
            models.Product.company_id == company_id, models.Product.is_active == True,  # noqa: E712
        ).all()
        result = classify_abc([
            {"product_id": p.id, "units": int(sold.get(p.id, 0) or 0), "unit_cost": p.unit_cost or 0}
            for p in products
        ])
        run = models.AbcRun(
            company_id=company_id, user_id=user_id, trigger=trigger,
            date_from=date_from, date_to=date_to,
            products_count=len(result.rows), total_consumption_value=result.total_value,
        )
        db.add(run)
        db.flush()
        for r in result.rows:
            db.add(models.AbcClassification(
                run_id=run.id, company_id=company_id, product_id=r["product_id"],
                units_sold=r["units"], unit_cost=r["unit_cost"],
                consumption_value=r["consumption_value"], percentage=r["percentage"],
                cumulative_percentage=r["cumulative_percentage"], category=r["category"],
                no_history=r["no_history"],
            ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(run)
    return run


def latest_run(db: Session, company_id: int) -> Optional[models.AbcRun]:
    return (
        db.query(models.AbcRun).filter(models.AbcRun.company_id == company_id)
        .order_by(models.AbcRun.executed_at.desc(), models.AbcRun.id.desc()).first()
    )


def latest_categories(db: Session, company_id: int) -> Dict[int, str]:
    """product_id -> categoria de la ultima ejecucion de la empresa."""
    run = latest_run(db, company_id)
    if run is None:
        return {}
    rows = db.query(models.AbcClassification.product_id, models.AbcClassification.category).filter(
        models.AbcClassification.run_id == run.id).all()
    return {pid: cat for pid, cat in rows}


def run_summary(run: models.AbcRun) -> Dict[str, Any]:
    return {
        "id": run.id,
        "trigger": run.trigger,
        "executed_at": run.executed_at.isoformat() if run.executed_at else None,
        "date_from": run.date_from.isoformat(),
        "date_to": run.date_to.isoformat(),
        "window_days": (run.date_to - run.date_from).days + 1,
        "products_count": run.products_count,
        "total_consumption_value": float(run.total_consumption_value),
        "user_name": (run.user.full_name or run.user.username) if run.user else None,
    }


def run_detail(db: Session, run: models.AbcRun) -> Dict[str, Any]:
    """Ejecucion con resumen por categoria, exactitud (D-16) y detalle ordenado."""
    rows = (
        db.query(models.AbcClassification, models.Product)
        .join(models.Product, models.Product.id == models.AbcClassification.product_id)
        .filter(models.AbcClassification.run_id == run.id)
        .all()
    )
    # Orden de la ejecucion: valor descendente; los productos sin historial al final (por id).
    rows.sort(key=lambda r: (r[0].no_history, -r[0].consumption_value, r[0].product_id))
    total = Decimal(run.total_consumption_value or 0)
    items = []
    evaluated = matched = 0
    summary = {c: {"products": 0, "value": Decimal(0)} for c in CATEGORIES}
    for pos, (c, p) in enumerate(rows, start=1):
        manual = p.manual_abc
        matches = None
        if manual:
            evaluated += 1
            matches = manual == c.category
            matched += 1 if matches else 0
        summary[c.category]["products"] += 1
        summary[c.category]["value"] += c.consumption_value
        items.append({
            "position": pos,
            "product_id": p.id,
            "code": p.code,
            "name": p.name,
            "units_sold": c.units_sold,
            "unit_cost": float(c.unit_cost),
            "consumption_value": float(c.consumption_value),
            "percentage": float(c.percentage),
            "cumulative_percentage": float(c.cumulative_percentage),
            "category": c.category,
            "no_history": bool(c.no_history),
            "manual_abc": manual,
            "matches": matches,
        })
    return {
        "run": run_summary(run),
        "summary": {
            c: {
                "products": summary[c]["products"],
                "value": float(summary[c]["value"]),
                "percentage": float(summary[c]["value"] * 100 / total) if total > 0 else 0.0,
            }
            for c in CATEGORIES
        },
        # D-16: coinciden con su clasificacion manual / productos con clasificacion manual x 100
        "accuracy": {
            "percentage": round(matched * 100 / evaluated, 2) if evaluated else None,
            "matched": matched,
            "evaluated": evaluated,
        },
        "items": items,
    }
