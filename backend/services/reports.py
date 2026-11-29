"""Datos de los reportes exportables (HU-021): cada constructor devuelve una estructura neutral que
`report_export` escribe en Excel o PDF. Los valores salen de los mismos servicios que usan los endpoints de origen."""
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

import models
from services import dead_stock_runner, indicators, reorder, reorder_runner
from services.abc_runner import get_settings, latest_categories
from timeutils import lima_day_bounds, to_lima, today_lima

MAX_MOVEMENT_DAYS = 366
THRESHOLDS = dead_stock_runner.THRESHOLDS
MOVEMENT_LABELS = {"in": "Entrada", "out": "Salida", "adjustment": "Ajuste"}

REPORTS = {
    "inventory": "Inventario valorizado",
    "reorder": "Productos por reponer",
    "dead-stock": "Capital inmovilizado",
    "indicators": "Indicadores del mes",
    "movements": "Movimientos de inventario",
}


class ReportParamError(ValueError):
    """Parametro invalido de un reporte (se responde 422)."""


def _report(slug: str, headers: List[str], kinds: List[str], widths: List[float], rows: List[list],
            params: List[tuple], summary: List[tuple], totals: Optional[list] = None) -> Dict[str, Any]:
    return {"slug": slug, "title": REPORTS[slug], "params": params, "summary": summary, "headers": headers,
            "kinds": kinds, "widths": widths, "rows": rows, "totals": totals}


def _fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


# ─── inventory ────────────────────────────────────────────────────────────────

def _inventory_status(p: models.Product, param: Optional[models.InventoryParameter]) -> str:
    if param is None:
        return "Sin calcular"
    if reorder_runner.needs_reorder(p.stock, param):
        return "Por reponer"
    if (p.stock or 0) <= 0:
        return "Agotado"
    if param.status != reorder.OK:
        return reorder_runner.STATUS_LABELS.get(param.status, param.status)
    return "OK"


def inventory_report(db: Session, company_id: int, **_) -> Dict[str, Any]:
    P, I = models.Product, models.InventoryParameter
    rows_db = (
        db.query(P, I).outerjoin(I, I.product_id == P.id)
        .options(joinedload(P.supplier), joinedload(P.category))
        .filter(P.company_id == company_id, P.is_active == True)  # noqa: E712
        .order_by(P.name, P.id).all()
    )
    cats = latest_categories(db, company_id)
    rows, total_stock, total_value = [], 0, 0.0
    for p, i in rows_db:
        stock = p.stock or 0
        cost = float(p.unit_cost or 0)
        value = round(stock * cost, 2)
        total_stock += stock
        total_value += value
        rows.append([
            p.code or "", p.name, p.category.name if p.category else "—", p.supplier.name if p.supplier else "—",
            stock, cost, value, cats.get(p.id, "—"),
            float(i.safety_stock) if i is not None and i.safety_stock is not None else None,
            float(i.reorder_point) if i is not None and i.reorder_point is not None else None,
            _inventory_status(p, i),
        ])
    total_value = round(total_value, 2)
    headers = ["Código", "Producto", "Categoría", "Proveedor", "Stock", "Costo unitario (S/)", "Valor (S/)", "ABC",
               "Stock de seguridad", "Punto de reorden", "Estado"]
    kinds = ["text", "text", "text", "text", "int", "money", "money", "text", "num", "num", "text"]
    widths = [14, 36, 22, 26, 11, 16, 16, 8, 14, 14, 20]
    totals = ["TOTAL", "", "", "", total_stock, None, total_value, "", None, None, ""]
    summary = [("Productos activos", len(rows)), ("Unidades en stock", total_stock),
               ("Valor total del inventario (S/)", total_value)]
    return _report("inventory", headers, kinds, widths, rows, [], summary, totals)


# ─── reorder ──────────────────────────────────────────────────────────────────

def reorder_report(db: Session, company_id: int, **_) -> Dict[str, Any]:
    items = reorder_runner.reorder_items(db, company_id)
    rows = [[it["code"] or "", it["name"], it["stock"], it["reorder_point"], it["shortfall"],
             it["supplier_name"] or "—", it["lead_time_days"]] for it in items]
    headers = ["Código", "Producto", "Stock", "Punto de reorden", "Faltante (ROP − stock)", "Proveedor",
               "Tiempo de entrega (días)"]
    kinds = ["text", "text", "int", "num", "num", "text", "int"]
    widths = [14, 40, 11, 16, 20, 30, 18]
    return _report("reorder", headers, kinds, widths, rows, [], [("Productos por reponer", len(rows))])


# ─── dead-stock ───────────────────────────────────────────────────────────────

def dead_stock_report(db: Session, company_id: int, threshold: Optional[int] = None, **_) -> Dict[str, Any]:
    if threshold is None:
        threshold = get_settings(db, company_id).dead_stock_days
    elif threshold not in THRESHOLDS:
        raise ReportParamError("El umbral debe ser 90, 180 o 365 días")
    res = dead_stock_runner.analyze(db, company_id, threshold)
    db.commit()  # get_settings puede crear la fila de ajustes
    rows = [[it["code"] or "", it["name"], it["abc_category"] or "—", it["days_without_rotation"],
             _fmt_date(date.fromisoformat(it["last_sale_date"])) if it["last_sale_date"] else "Sin ventas",
             it["stock"], it["unit_cost"], it["immobilized_value"]] for it in res["items"]]
    headers = ["Código", "Producto", "ABC", "Días sin rotación", "Última venta", "Stock", "Costo unitario (S/)",
               "Valor inmovilizado (S/)"]
    kinds = ["text", "text", "text", "int", "text", "int", "money", "money"]
    widths = [14, 40, 8, 16, 16, 11, 18, 20]
    pct = res["immobilized_percentage"]
    summary = [
        ("Productos sin rotación", res["products_count"]),
        ("Capital inmovilizado (S/)", res["total_immobilized_value"]),
        ("Valor total del inventario (S/)", res["inventory_total_value"]),
        ("Porcentaje inmovilizado", "Sin datos" if pct is None else f"{pct:.2f} %"),
    ]
    totals = ["TOTAL", "", "", None, "", None, None, res["total_immobilized_value"]]
    return _report("dead-stock", headers, kinds, widths, rows, [("Umbral de rotación", f"{threshold} días")],
                   summary, totals)


# ─── indicators ───────────────────────────────────────────────────────────────

def indicators_report(db: Session, company_id: int, month: Optional[str] = None, **_) -> Dict[str, Any]:
    try:
        first = indicators.parse_month(month)
    except ValueError as exc:
        raise ReportParamError(str(exc))
    data = indicators.compute_indicators(db, company_id, first.year, first.month)
    rows = []
    for key in indicators.KEYS:
        ind = data["indicators"][key]
        rows.append([ind["label"], ind["value"] if ind["value"] is not None else "Sin datos", ind["unit"],
                     ind["numerator"], ind["denominator"], ind["formula"], ind["status_label"]])
    headers = ["Indicador", "Valor", "Unidad", "Numerador", "Denominador", "Fórmula", "Estado"]
    kinds = ["text", "num", "text", "num", "num", "text", "text"]
    widths = [34, 12, 10, 16, 16, 70, 14]
    per = data["period"]
    summary = [("Periodo", f"{_fmt_date(date.fromisoformat(per['from']))} al {_fmt_date(date.fromisoformat(per['to']))}")]
    return _report("indicators", headers, kinds, widths, rows, [("Mes", data["month"])], summary)


# ─── movements ────────────────────────────────────────────────────────────────

def resolve_movement_range(date_from: Optional[date], date_to: Optional[date]) -> tuple:
    today = today_lima()
    if date_to is None:
        date_to = today if date_from is None or date_from <= today else date_from
    if date_from is None:
        date_from = date_to.replace(day=1)
    if date_to < date_from:
        raise ReportParamError("La fecha final no puede ser anterior a la inicial")
    if (date_to - date_from).days + 1 > MAX_MOVEMENT_DAYS:
        raise ReportParamError(f"El rango no puede superar {MAX_MOVEMENT_DAYS} días")
    return date_from, date_to


def movements_report(db: Session, company_id: int, date_from: Optional[date] = None,
                     date_to: Optional[date] = None, **_) -> Dict[str, Any]:
    date_from, date_to = resolve_movement_range(date_from, date_to)
    M = models.InventoryMovement
    rows_db = (
        db.query(M, models.User.full_name, models.User.username, models.Product.code, models.Product.name)
        .join(models.Product, models.Product.id == M.product_id)
        .outerjoin(models.User, models.User.id == M.user_id)
        .filter(M.company_id == company_id, M.created_at >= lima_day_bounds(date_from)[0],
                M.created_at < lima_day_bounds(date_to)[1])
        .order_by(M.created_at.asc(), M.id.asc()).all()
    )
    rows = []
    for m, full, uname, code, name in rows_db:
        rows.append([
            to_lima(m.created_at).strftime("%d/%m/%Y %H:%M"), code or "", name,
            MOVEMENT_LABELS.get(m.movement_type, m.movement_type), m.reason_code or "—", m.quantity,
            m.previous_stock, m.new_stock, full or uname or "—", m.reason or "",
        ])
    headers = ["Fecha", "Código", "Producto", "Tipo", "Motivo", "Cantidad", "Stock previo", "Stock nuevo",
               "Usuario", "Nota"]
    kinds = ["text", "text", "text", "text", "text", "int", "int", "int", "text", "text"]
    widths = [17, 14, 34, 11, 14, 10, 12, 12, 20, 36]
    return _report("movements", headers, kinds, widths, rows,
                   [("Desde", _fmt_date(date_from)), ("Hasta", _fmt_date(date_to))],
                   [("Movimientos", len(rows))])


BUILDERS: Dict[str, Callable[..., Dict[str, Any]]] = {
    "inventory": inventory_report,
    "reorder": reorder_report,
    "dead-stock": dead_stock_report,
    "indicators": indicators_report,
    "movements": movements_report,
}
