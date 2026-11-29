"""Indicadores de la Tabla 3 (HU-020; decision D-25): rotacion, exactitud ABC, capital inmovilizado y quiebres.

Se calculan por mes calendario en hora de Lima. La exactitud del ABC y el porcentaje inmovilizado no dependen del
mes: son el estado actual (ultima ejecucion del ABC y analisis en vivo de capital inmovilizado).
"""
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from services import dead_stock_runner
from services.abc_runner import CATEGORIES, get_settings, latest_run, run_detail
from timeutils import lima_month_bounds, today_lima

MONTH_RE = re.compile(r"^([0-9]{4})-(0[1-9]|1[0-2])$")
NO_DATA = "no_data"
OK = "ok"
MIN_MONTH = date(2000, 1, 1)  # como la regla de fechas anteriores a 2000 del Sprint 2
ORDER_SOURCES = ("pos", "inventory")  # el historial importado no mueve stock (D-25)

FORMULAS = {
    "rotation": "Índice de rotación = costo de ventas del periodo ÷ inventario promedio del periodo",
    "abc_accuracy": "Exactitud ABC = productos cuya categoría automática coincide con la manual ÷ productos con "
                    "clasificación manual × 100",
    "immobilized": "Capital inmovilizado (%) = valor del stock sin rotación ÷ valor total del inventario × 100",
    "stockouts": "Quiebres de stock (%) = eventos de quiebre ÷ pedidos del periodo × 100",
}
LABELS = {
    "rotation": "Índice de rotación de inventario",
    "abc_accuracy": "Exactitud de la clasificación ABC",
    "immobilized": "Porcentaje de capital inmovilizado",
    "stockouts": "Porcentaje de quiebres de stock",
}
UNITS = {"rotation": "veces", "abc_accuracy": "%", "immobilized": "%", "stockouts": "%"}
KEYS = tuple(FORMULAS)


def parse_month(value: Optional[str], today: Optional[date] = None) -> date:
    """`AAAA-MM` -> primer dia del mes. ValueError si esta mal formado o es un mes futuro."""
    today = today or today_lima()
    if value is None:
        return today.replace(day=1)
    m = MONTH_RE.match(value.strip())
    if not m:
        raise ValueError("El mes debe tener el formato AAAA-MM")
    first = date(int(m.group(1)), int(m.group(2)), 1)
    if first < MIN_MONTH:
        raise ValueError("El mes debe ser desde 2000-01")
    if first > today.replace(day=1):
        raise ValueError("No se pueden consultar meses futuros")
    return first


def _indicator(key: str, value, numerator, denominator, **extra) -> Dict[str, Any]:
    return {
        "key": key, "label": LABELS[key], "unit": UNITS[key], "formula": FORMULAS[key],
        "value": value, "numerator": numerator, "denominator": denominator,
        "status": OK if value is not None else NO_DATA,
        "status_label": "Con datos" if value is not None else "Sin datos",
        **extra,
    }


def _net_since(db: Session, company_id: int, since) -> Dict[int, int]:
    """Efecto neto sobre el stock de los movimientos desde `since` (inclusive): suma de (nuevo - previo)."""
    M = models.InventoryMovement
    rows = (
        db.query(M.product_id,
                 func.sum(func.coalesce(M.new_stock, M.previous_stock, 0) - func.coalesce(M.previous_stock, 0)))
        .filter(M.company_id == company_id, M.created_at >= since)
        .group_by(M.product_id).all()
    )
    return {pid: int(net or 0) for pid, net in rows}


def _inventory_value_at(products: List[models.Product], net_after: Dict[int, int]) -> Decimal:
    """Valor del stock de los productos activos en una fecha: (stock actual - efecto de los movimientos posteriores)
    x costo vigente. Un stock reconstruido negativo (datos inconsistentes) se toma como 0."""
    total = Decimal("0")
    for p in products:
        stock = max((p.stock or 0) - net_after.get(p.id, 0), 0)
        total += Decimal(stock) * Decimal(p.unit_cost or 0)
    return total


def rotation(db: Session, company_id: int, month_start, month_end) -> Dict[str, Any]:
    S, I, P = models.Sale, models.SaleItem, models.Product
    cogs = (
        db.query(func.coalesce(func.sum(I.quantity * P.unit_cost), 0))
        .join(S, S.id == I.sale_id).join(P, P.id == I.product_id)
        .filter(S.company_id == company_id, S.status == "completed", S.sale_date >= month_start, S.sale_date < month_end)
        .scalar()
    )
    cogs = Decimal(cogs)
    products = db.query(P).filter(P.company_id == company_id, P.is_active == True).all()  # noqa: E712
    opening = _inventory_value_at(products, _net_since(db, company_id, month_start))
    closing = _inventory_value_at(products, _net_since(db, company_id, month_end))
    average = (opening + closing) / 2
    value = round(float(cogs / average), 2) if average > 0 else None
    return _indicator("rotation", value, float(cogs), float(average),
                      opening_value=float(opening), closing_value=float(closing))


def stockouts(db: Session, company_id: int, month_start, month_end) -> Dict[str, Any]:
    M, S = models.InventoryMovement, models.Sale
    events = db.query(func.count(M.id)).filter(
        M.company_id == company_id, M.created_at >= month_start, M.created_at < month_end,
        M.previous_stock > 0, M.new_stock == 0).scalar()
    orders = db.query(func.count(S.id)).filter(
        S.company_id == company_id, S.status == "completed", S.source.in_(ORDER_SOURCES),
        S.sale_date >= month_start, S.sale_date < month_end).scalar()
    value = round(events * 100 / orders, 2) if orders else None
    return _indicator("stockouts", value, events, orders)


def live_indicators(db: Session, company_id: int) -> Dict[str, Any]:
    """Exactitud ABC (ultima ejecucion) y capital inmovilizado (analisis en vivo): no dependen del mes."""
    run = latest_run(db, company_id)
    abc = run_detail(db, run) if run else None
    acc = abc["accuracy"] if abc else {"percentage": None, "matched": None, "evaluated": None}
    accuracy = _indicator("abc_accuracy", acc["percentage"], acc["matched"], acc["evaluated"],
                          run_id=run.id if run else None,
                          run_executed_at=run.executed_at.isoformat() if run and run.executed_at else None)
    threshold = get_settings(db, company_id).dead_stock_days
    ds = dead_stock_runner.analyze(db, company_id, threshold)
    db.commit()  # get_settings puede crear la fila de ajustes
    immobilized = _indicator("immobilized", ds["immobilized_percentage"], ds["total_immobilized_value"],
                             ds["inventory_total_value"], threshold_days=threshold)
    return {"abc": abc, "accuracy": accuracy, "immobilized": immobilized}


def compute_indicators(db: Session, company_id: int, year: int, month: int,
                       live: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Los 4 indicadores del mes (valor, numerador, denominador, formula y estado)."""
    first = date(year, month, 1)
    start, end = lima_month_bounds(first)
    live = live or live_indicators(db, company_id)
    today = today_lima()
    nxt = first.replace(year=year + 1, month=1) if month == 12 else first.replace(month=month + 1)
    current = first == today.replace(day=1)
    return {
        "month": f"{year:04d}-{month:02d}",
        "period": {"from": first.isoformat(), "to": (today if current else nxt - timedelta(days=1)).isoformat(),
                   "is_current": current},
        "indicators": {
            "rotation": rotation(db, company_id, start, end),
            "abc_accuracy": live["accuracy"],
            "immobilized": live["immobilized"],
            "stockouts": stockouts(db, company_id, start, end),
        },
    }


def abc_distribution(abc: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Distribucion por categoria de la ultima ejecucion: numero de productos y % del valor."""
    if abc is None:
        return {"run": None, "categories": []}
    return {
        "run": {"id": abc["run"]["id"], "executed_at": abc["run"]["executed_at"]},
        "categories": [
            {"category": c, "products": abc["summary"][c]["products"], "value": abc["summary"][c]["value"],
             "percentage": round(abc["summary"][c]["percentage"], 2)}
            for c in CATEGORIES
        ],
    }


def history(db: Session, company_id: int, months: int) -> List[Dict[str, Any]]:
    """Los indicadores de los ultimos `months` meses (el mas antiguo primero, el ultimo es el mes en curso)."""
    live = live_indicators(db, company_id)
    cur = today_lima().replace(day=1)
    out = []
    for back in range(months - 1, -1, -1):
        y, m = cur.year, cur.month - back
        while m < 1:
            y, m = y - 1, m + 12
        out.append(compute_indicators(db, company_id, y, m, live))
    return out
