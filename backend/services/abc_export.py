"""Exportacion del reporte ABC a Excel (openpyxl) y PDF (reportlab)."""
import io
from datetime import datetime
from typing import Any, Dict
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.utils import get_column_letter

from timeutils import to_lima

TRIGGER_LABEL = {"manual": "Manual", "scheduled": "Automática"}
DETAIL_HEADERS = [
    "Posición", "Código", "Producto", "Unidades", "Costo unitario (S/)", "Valor de consumo (S/)",
    "% individual", "% acumulado", "Categoría", "Clasificación manual", "Coincide",
]


_PDF_BAD_RE = ILLEGAL_CHARACTERS_RE


def _clean(v):
    """Quita caracteres ilegales (datos antiguos) de un texto."""
    return _PDF_BAD_RE.sub("", v) if isinstance(v, str) else v


def _put(ws, row, col, value):
    """Escribe una celda; los textos siempre como texto (evita inyeccion de formulas: = + - @ tab CR)."""
    value = _clean(value)
    cell = ws.cell(row=row, column=col)
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        cell.value = value
        cell.data_type = "s"
    else:
        cell.value = value
    return cell


def _fmt_dt(iso: str) -> str:
    return to_lima(datetime.fromisoformat(iso)).strftime("%d/%m/%Y %H:%M")


def _fmt_date(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m/%Y")


def _matches_text(item: Dict[str, Any]) -> str:
    if item["matches"] is None:
        return "—"
    return "Sí" if item["matches"] else "No"


def _accuracy_text(acc: Dict[str, Any]) -> str:
    if acc["percentage"] is None:
        return "Sin datos"
    return f"{acc['percentage']:.2f} % ({acc['matched']} de {acc['evaluated']})"


def _summary_pairs(detail: Dict[str, Any], company_name: str):
    run = detail["run"]
    return [
        ("Empresa", company_name),
        ("Fecha de ejecución", _fmt_dt(run["executed_at"])),
        ("Tipo de ejecución", TRIGGER_LABEL.get(run["trigger"], run["trigger"])),
        ("Ventana de cálculo", f"{_fmt_date(run['date_from'])} al {_fmt_date(run['date_to'])} ({run['window_days']} días)"),
        ("Productos clasificados", run["products_count"]),
        ("Valor total de consumo (S/)", run["total_consumption_value"]),
        ("Exactitud de la clasificación", _accuracy_text(detail["accuracy"])),
    ]


def build_xlsx(detail: Dict[str, Any], company_name: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen"
    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="DDE6F0")

    ws["A1"] = "Clasificación ABC"
    ws["A1"].font = Font(bold=True, size=14)
    row = 3
    for label, value in _summary_pairs(detail, company_name):
        ws.cell(row=row, column=1, value=label).font = bold
        _put(ws, row, 2, value)
        row += 1
    row += 1
    for col, h in enumerate(["Categoría", "Productos", "Valor de consumo (S/)", "% del valor"], start=1):
        c = ws.cell(row=row, column=col, value=h)
        c.font = bold
        c.fill = head_fill
    for cat in ("A", "B", "C"):
        row += 1
        s = detail["summary"][cat]
        ws.cell(row=row, column=1, value=cat)
        ws.cell(row=row, column=2, value=s["products"])
        ws.cell(row=row, column=3, value=s["value"])
        ws.cell(row=row, column=4, value=round(s["percentage"], 2))
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 42
    ws.column_dimensions["C"].width = 24
    ws.column_dimensions["D"].width = 14

    wd = wb.create_sheet("Detalle")
    for col, h in enumerate(DETAIL_HEADERS, start=1):
        c = wd.cell(row=1, column=col, value=h)
        c.font = bold
        c.fill = head_fill
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    for i, it in enumerate(detail["items"], start=2):
        values = [
            it["position"], it["code"], it["name"], it["units_sold"], it["unit_cost"],
            it["consumption_value"], it["percentage"], it["cumulative_percentage"], it["category"],
            it["manual_abc"] or "—", _matches_text(it),
        ]
        for col, v in enumerate(values, start=1):
            _put(wd, i, col, v)
    widths = [10, 14, 38, 10, 18, 22, 13, 13, 11, 20, 10]
    for idx, w in enumerate(widths, start=1):
        wd.column_dimensions[get_column_letter(idx)].width = w
    wd.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(detail: Dict[str, Any], company_name: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["Normal"], fontSize=7, leading=8.5)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
        title="Clasificación ABC", author="IMVEX",
    )
    story = [Paragraph("Clasificación ABC", styles["Title"]), Spacer(1, 4 * mm)]

    pairs = [[Paragraph(f"<b>{escape(k)}</b>", styles["Normal"]), Paragraph(escape(_clean(str(v))), styles["Normal"])]
             for k, v in _summary_pairs(detail, company_name)]
    t = Table(pairs, colWidths=[55 * mm, 125 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    story += [t, Spacer(1, 5 * mm)]

    cat_rows = [["Categoría", "Productos", "Valor de consumo (S/)", "% del valor"]]
    for cat in ("A", "B", "C"):
        s = detail["summary"][cat]
        cat_rows.append([cat, str(s["products"]), f"{s['value']:,.2f}", f"{s['percentage']:.2f} %"])
    ct = Table(cat_rows, colWidths=[30 * mm, 30 * mm, 50 * mm, 30 * mm])
    ct.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE6F0")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))
    story += [ct, Spacer(1, 6 * mm), Paragraph("Detalle", styles["Heading2"])]

    short_headers = ["#", "Código", "Producto", "Unid.", "Costo (S/)", "Valor (S/)", "% ind.", "% acum.", "Cat.", "Manual", "Coincide"]
    data = [short_headers]
    for it in detail["items"]:
        data.append([
            str(it["position"]), Paragraph(escape(_clean(it["code"] or "")), cell), Paragraph(escape(_clean(it["name"])), cell),
            str(it["units_sold"]), f"{it['unit_cost']:,.2f}", f"{it['consumption_value']:,.2f}",
            f"{it['percentage']:.2f}", f"{it['cumulative_percentage']:.2f}", it["category"],
            it["manual_abc"] or "—", _matches_text(it),
        ])
    widths = [8, 20, 52, 13, 17, 21, 14, 14, 9, 12, 14]
    dt = Table(data, colWidths=[w * mm for w in widths], repeatRows=1)
    dt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE6F0")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (3, 0), (7, -1), "RIGHT"),
        ("ALIGN", (8, 0), (-1, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
    ]))
    story.append(dt)
    doc.build(story)
    return buf.getvalue()
