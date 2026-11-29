"""Deteccion de productos sin rotacion (HU-018): funcion pura segun la Tabla 37 de la Tesis.

Decisiones: D-09 (sin entradas se usa la primera venta), D-21 (la ultima salida es la ultima venta), D-22 (el stock
0 se excluye) y D-24 (antiguedad minima fija de 90 dias). No accede a la base de datos.
"""
from datetime import date
from decimal import Decimal
from typing import Any, Dict, Iterable, List, Optional, Tuple

MIN_AGE_DAYS = 90  # D-24
NO_MOVEMENTS = "producto sin movimientos registrados"


def detect_dead_stock(items: Iterable[Dict[str, Any]], threshold_days: int,
                      today: date) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Devuelve (productos sin rotacion, incidencias).

    Cada item trae `product_id`, `stock`, `unit_cost`, `first_entry_date`, `first_sale_date` y `last_sale_date`
    (fechas `date` o None). Cada producto detectado trae ademas `days_without_rotation`, `age_days`,
    `immobilized_value` (stock x costo) y `last_sale_date`.
    """
    detected: List[Dict[str, Any]] = []
    incidents: List[Dict[str, Any]] = []
    for item in items:
        stock = item.get("stock") or 0
        if stock <= 0:  # (a) D-22: sin stock no hay valor detenido
            continue
        # (b) primera entrada o, si no existe, primera venta (D-09)
        reference: Optional[date] = item.get("first_entry_date") or item.get("first_sale_date")
        if reference is None:
            incidents.append({"product_id": item["product_id"], "message": NO_MOVEMENTS})
            continue
        age = (today - reference).days  # (c)
        if age < MIN_AGE_DAYS:
            continue
        last_sale: Optional[date] = item.get("last_sale_date")
        days = age if last_sale is None else (today - last_sale).days  # (d)
        if days >= threshold_days:  # (e)
            cost = Decimal(str(item.get("unit_cost") or 0))
            detected.append({
                **item,
                "age_days": age,
                "days_without_rotation": days,
                "immobilized_value": Decimal(stock) * cost,
                "last_sale_date": last_sale,
            })
    return detected, incidents
