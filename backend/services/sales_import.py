"""Lectura y validación de archivos de historial de ventas (CSV y XLSX).

No accede a la base de datos: `validate_rows` recibe el mapa de productos de la empresa.
"""
import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional

from timeutils import today_lima

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20000
MAX_QTY = 2_147_483_647
MAX_PRICE = Decimal("9999999999.99")  # Numeric(12, 2)
MAX_TOTAL = MAX_PRICE  # importe de una línea y total de una venta
MIN_DATE = date(2000, 1, 1)

REQUIRED = ("fecha", "codigo", "cantidad")
OPTIONAL = ("precio_unitario", "documento")
TEMPLATE_HEADERS = ["fecha", "codigo", "cantidad", "precio_unitario", "documento"]
TEMPLATE_EXAMPLE = ["15/03/2026", "PROD-001", "3", "25.50", "B001-0001"]


class ImportFileError(Exception):
    """Error del archivo en conjunto (formato, tamaño, encabezados)."""

    def __init__(self, detail: str, status: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status = status


@dataclass
class ValidRow:
    row: int
    date: date
    product_id: int
    code: str
    product_name: str
    quantity: int
    unit_price: Decimal
    document: Optional[str]


@dataclass
class ParseResult:
    rows_total: int = 0
    valid: List[ValidRow] = field(default_factory=list)
    rejected: List[dict] = field(default_factory=list)


def normalize_header(value) -> str:
    s = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", "_", s.strip().lstrip("﻿").lower())


def _is_blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def read_rows(filename: str, content: bytes) -> List[Dict[str, object]]:
    """Devuelve [{'_row': n, 'fecha': ..., ...}] con los encabezados normalizados.

    Las filas totalmente vacías se omiten. `_row` es el número de fila del archivo (el encabezado es la 1).
    """
    if len(content) > MAX_BYTES:
        raise ImportFileError("El archivo supera el máximo de 5 MB", 413)
    name = (filename or "").lower()
    if name.endswith(".csv"):
        raw_rows = _read_csv(content)
    elif name.endswith(".xlsx"):
        raw_rows = _read_xlsx(content)
    else:
        raise ImportFileError("Formato no admitido: use un archivo .csv o .xlsx")
    if not raw_rows:
        raise ImportFileError("El archivo está vacío")
    header = [normalize_header(h) for h in raw_rows[0]]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ImportFileError("Faltan columnas obligatorias: " + ", ".join(missing))
    pos = {c: header.index(c) for c in REQUIRED + OPTIONAL if c in header}
    out = []
    for idx, raw in enumerate(raw_rows[1:], start=2):
        if all(_is_blank(v) for v in raw):
            continue
        rec = {"_row": idx}
        for col in REQUIRED + OPTIONAL:
            i = pos.get(col)
            rec[col] = raw[i] if i is not None and i < len(raw) else None
        out.append(rec)
        if len(out) > MAX_ROWS:
            raise ImportFileError("El archivo supera el máximo de 20 000 filas")
    return out


def _read_csv(content: bytes) -> List[list]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportFileError("El archivo CSV debe estar codificado en UTF-8")
    first = text.split("\n", 1)[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","
    return list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))


def _read_xlsx(content: bytes) -> List[list]:
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        rows = []
        for r in ws.iter_rows(values_only=True):
            rows.append(list(r))
            if len(rows) > MAX_ROWS + 1000:  # corta lecturas desmedidas (filas vacías de formato)
                break
        wb.close()
    except Exception:
        raise ImportFileError("No se pudo leer el archivo XLSX")
    while rows and all(_is_blank(v) for v in rows[-1]):
        rows.pop()
    return rows


def _parse_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError("Fecha inválida (use dd/mm/aaaa o aaaa-mm-dd)")


def _parse_qty(v) -> int:
    err = ValueError("La cantidad debe ser un número entero")
    if isinstance(v, bool):
        raise err
    try:
        d = Decimal(str(v).strip())
    except InvalidOperation:
        raise err
    if not d.is_finite() or d != d.to_integral_value():
        raise err
    q = int(d)
    if q <= 0:
        raise ValueError("La cantidad debe ser mayor que 0")
    if q > MAX_QTY:
        raise ValueError("La cantidad es demasiado grande")
    return q


def _parse_price(v) -> Decimal:
    err = ValueError("El precio unitario debe ser un número")
    if isinstance(v, bool):
        raise err
    s = str(v).strip()
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise err
    if not d.is_finite():
        raise err
    if d < 0:
        raise ValueError("El precio unitario no puede ser negativo")
    if d > MAX_PRICE:
        raise ValueError("El precio unitario es demasiado grande")
    return d.quantize(Decimal("0.01"))


def _clean_text(v) -> Optional[str]:
    if _is_blank(v):
        return None
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def validate_rows(records: List[Dict[str, object]], products_by_code: Dict[str, object]) -> ParseResult:
    """`products_by_code`: código en minúsculas -> Product de la empresa (activo o inactivo)."""
    res = ParseResult(rows_total=len(records))
    today = today_lima()
    seen = set()
    sale_totals = {}  # (fecha, documento) -> total acumulado de la venta
    for rec in records:
        errors = []
        d = product = qty = None
        code = _clean_text(rec["codigo"])
        if _is_blank(rec["fecha"]):
            errors.append("Fecha vacía")
        else:
            try:
                d = _parse_date(rec["fecha"])
                if d > today:
                    errors.append("Fecha futura")
                elif d < MIN_DATE:
                    errors.append("Fecha demasiado antigua")
            except ValueError as e:
                errors.append(str(e))
        if code is None:
            errors.append("Código vacío")
        else:
            product = products_by_code.get(code.lower())
            if product is None:
                errors.append(f"Código inexistente: {code}")
        if _is_blank(rec["cantidad"]):
            errors.append("Cantidad vacía")
        else:
            try:
                qty = _parse_qty(rec["cantidad"])
            except ValueError as e:
                errors.append(str(e))
        explicit_price = None
        if not _is_blank(rec["precio_unitario"]):
            try:
                explicit_price = _parse_price(rec["precio_unitario"])
            except ValueError as e:
                errors.append(str(e))
        document = _clean_text(rec["documento"])
        if not errors:
            key = (d, code.lower(), qty, explicit_price, document)
            if key in seen:
                errors.append("Fila duplicada (idéntica a una anterior del archivo)")
            else:
                seen.add(key)
        price = None
        if not errors:
            price = explicit_price if explicit_price is not None else Decimal(product.sale_price or 0)
            subtotal = price * qty
            gkey = (d, document) if document else None
            if subtotal > MAX_TOTAL or (gkey and sale_totals.get(gkey, Decimal("0")) + subtotal > MAX_TOTAL):
                errors.append("Importe demasiado grande")
                seen.discard((d, code.lower(), qty, explicit_price, document))
            elif gkey:
                sale_totals[gkey] = sale_totals.get(gkey, Decimal("0")) + subtotal
        if errors:
            res.rejected.append({"row": rec["_row"], "reason": "; ".join(errors)})
            continue
        res.valid.append(ValidRow(
            row=rec["_row"], date=d, product_id=product.id, code=product.code or code,
            product_name=product.name, quantity=qty, unit_price=price, document=document,
        ))
    return res


def build_template(fmt: str) -> bytes:
    if fmt == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Historial"
        ws.append(TEMPLATE_HEADERS)
        ws.append(TEMPLATE_EXAMPLE)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(TEMPLATE_HEADERS)
    w.writerow(TEMPLATE_EXAMPLE)
    return buf.getvalue().encode("utf-8")
