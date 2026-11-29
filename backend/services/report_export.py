"""Escritura generica de reportes a Excel (openpyxl) y PDF (reportlab), con la misma escritura segura que el
reporte ABC (`abc_export`): los textos siempre como texto y sin caracteres ilegales."""
import io
from datetime import datetime, timezone
from typing import Any, Dict
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from services.abc_export import _clean, _put
from timeutils import to_lima

NUMBER_FORMATS = {"money": "#,##0.00", "num": "#,##0.00", "int": "#,##0"}


def emission_text() -> str:
    return to_lima(datetime.now(timezone.utc)).strftime("%d/%m/%Y %H:%M")


def header_pairs(report: Dict[str, Any], company_name: str):
    """Empresa, fecha de emision, parametros y resumen del reporte."""
    return [("Empresa", company_name), ("Fecha de emisión", emission_text())] + list(report["params"]) + \
        list(report["summary"])


def build_xlsx(report: Dict[str, Any], company_name: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen"
    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="DDE6F0")

    ws["A1"] = report["title"]
    ws["A1"].font = Font(bold=True, size=14)
    row = 3
    for label, value in header_pairs(report, company_name):
        ws.cell(row=row, column=1, value=label).font = bold
        _put(ws, row, 2, value)
        row += 1
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 44

    wd = wb.create_sheet("Detalle")
    for col, h in enumerate(report["headers"], start=1):
        c = wd.cell(row=1, column=col, value=h)
        c.font = bold
        c.fill = head_fill
        c.alignment = Alignment(horizontal="center", wrap_text=True)
    for i, values in enumerate(report["rows"], start=2):
        for col, v in enumerate(values, start=1):
            c = _put(wd, i, col, v)
            fmt = NUMBER_FORMATS.get(report["kinds"][col - 1])
            if fmt and isinstance(v, (int, float)):
                c.number_format = fmt
    if report.get("totals"):
        r = len(report["rows"]) + 2
        for col, v in enumerate(report["totals"], start=1):
            c = _put(wd, r, col, v)
            c.font = bold
            fmt = NUMBER_FORMATS.get(report["kinds"][col - 1])
            if fmt and isinstance(v, (int, float)):
                c.number_format = fmt
    for idx, w in enumerate(report["widths"], start=1):
        wd.column_dimensions[get_column_letter(idx)].width = w
    wd.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf_value(v: Any, kind: str) -> str:
    if v is None:
        return "—"
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        return f"{v:,}" if kind == "int" else str(v)
    if isinstance(v, float):
        return f"{v:,.2f}"
    return _clean(str(v))


def build_pdf(report: Dict[str, Any], company_name: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["Normal"], fontSize=7, leading=8.5)
    head = ParagraphStyle("head", parent=cell, fontName="Helvetica-Bold")
    buf = io.BytesIO()
    page = landscape(A4)
    doc = SimpleDocTemplate(
        buf, pagesize=page, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
        title=report["title"], author="IMVEX",
    )
    story = [Paragraph(escape(report["title"]), styles["Title"]), Spacer(1, 3 * mm)]
    pairs = [[Paragraph(f"<b>{escape(k)}</b>", styles["Normal"]), Paragraph(escape(_clean(str(v))), styles["Normal"])]
             for k, v in header_pairs(report, company_name)]
    t = Table(pairs, colWidths=[60 * mm, 150 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    story += [t, Spacer(1, 5 * mm)]

    kinds, widths = report["kinds"], report["widths"]
    avail = page[0] - 20 * mm
    scale = avail / sum(widths)
    col_widths = [w * scale for w in widths]
    data = [[Paragraph(escape(h), head) for h in report["headers"]]]
    for values in report["rows"]:
        data.append([Paragraph(escape(_pdf_value(v, k)), cell) for v, k in zip(values, kinds)])
    if report.get("totals"):
        data.append([Paragraph(f"<b>{escape(_pdf_value(v, k))}</b>" if v not in (None, "") else "", cell)
                     for v, k in zip(report["totals"], kinds)])
    if len(data) == 1:
        story.append(Paragraph("Sin registros para los parámetros indicados.", styles["Normal"]))
    else:
        dt = Table(data, colWidths=col_widths, repeatRows=1)
        style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#DDE6F0")),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FA")]),
        ]
        dt.setStyle(TableStyle(style))
        story.append(dt)
    doc.build(story)
    return buf.getvalue()
