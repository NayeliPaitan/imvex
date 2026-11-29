"""Demanda diaria por producto, base de los algoritmos de los Sprints 3 a 5 (decisión D-11)."""
from datetime import date, timedelta
from typing import List, Tuple

from sqlalchemy.orm import Session

import models
from timeutils import lima_day_bounds, to_lima


def daily_demand(db: Session, company_id: int, product_id: int,
                 date_from: date, date_to: date) -> List[Tuple[date, int]]:
    """Serie diaria de unidades vendidas por día de Lima, de `date_from` a `date_to` (ambos inclusive).

    Suma `sale_items` de ventas `completed` de cualquier origen (pos, inventory, import).
    Los días sin venta aparecen con 0. Devuelve una lista de (fecha, unidades) ordenada por fecha.
    """
    if date_to < date_from:
        return []
    start = lima_day_bounds(date_from)[0]
    end = lima_day_bounds(date_to)[1]
    rows = (
        db.query(models.Sale.sale_date, models.SaleItem.quantity)
        .join(models.SaleItem, models.SaleItem.sale_id == models.Sale.id)
        .filter(
            models.Sale.company_id == company_id,
            models.SaleItem.product_id == product_id,
            models.Sale.status == "completed",
            models.Sale.sale_date >= start,
            models.Sale.sale_date < end,
        )
        .all()
    )
    totals = {}
    for sale_date, qty in rows:
        d = to_lima(sale_date).date()
        totals[d] = totals.get(d, 0) + int(qty)
    series = []
    d = date_from
    while d <= date_to:
        series.append((d, totals.get(d, 0)))
        d += timedelta(days=1)
    return series
