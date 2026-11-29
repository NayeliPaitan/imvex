"""Sprint 6 - HU-021: reportes exportables (xlsx y pdf). El XLSX se verifica abriendolo; el PDF por firma y tamano."""
import io
from datetime import timedelta

import pytest
from openpyxl import load_workbook

import models
from timeutils import lima_day_bounds, today_lima

REPORTS = ["inventory", "reorder", "dead-stock", "indicators", "movements"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def noon(day):
    return lima_day_bounds(day)[0] + timedelta(hours=12)


def download(client, headers, report, fmt="xlsx", **params):
    return client.get(f"/api/reports/{report}", params={"format": fmt, **params}, headers=headers)


def sheets(resp):
    wb = load_workbook(io.BytesIO(resp.content))
    summary = {r[0].value: r[1].value for r in wb["Resumen"].iter_rows(min_row=3) if r[0].value}
    detail = [[c.value for c in r] for r in wb["Detalle"].iter_rows()]
    return wb, summary, detail[0], detail[1:]


@pytest.fixture
def world(db, company_a, admin_a, make_product, make_category):
    """Datos de la empresa A: 3 productos con proveedor, ABC, parametros, movimientos y ventas."""
    sup = models.Supplier(company_id=company_a.id, name="Textiles Sur", lead_time_days=7)
    db.add(sup)
    db.commit()
    cat = make_category(company_a, "Ropa")
    a = make_product(company_a, "Brasier", stock=5, code="BRA-1", supplier_id=sup.id, category_id=cat.id, manual_abc="A")
    b = make_product(company_a, "Faja", stock=40, code="FAJ-1", category_id=cat.id)
    c = make_product(company_a, "Medias", stock=12, code="MED-1")
    db.query(models.Product).filter_by(id=b.id).update({"unit_cost": "25.50"})
    db.add_all([
        models.InventoryParameter(company_id=company_a.id, product_id=a.id, status="ok", safety_stock=4.25,
                                  reorder_point=20, lead_time_used=7),
        models.InventoryParameter(company_id=company_a.id, product_id=b.id, status="ok", safety_stock=1,
                                  reorder_point=10),
    ])
    db.add(models.InventoryMovement(company_id=company_a.id, product_id=c.id, user_id=admin_a.id, movement_type="in",
                                    quantity=12, previous_stock=0, new_stock=12, reason="Compra",
                                    reason_code="compra", created_at=noon(today_lima() - timedelta(days=200))))
    db.add(models.InventoryMovement(company_id=company_a.id, product_id=a.id, user_id=admin_a.id,
                                    movement_type="out", quantity=3, previous_stock=8, new_stock=5,
                                    reason_code="venta", created_at=noon(today_lima() - timedelta(days=1))))
    sale = models.Sale(company_id=company_a.id, sale_date=noon(today_lima() - timedelta(days=1)), total_amount=0,
                       status="completed", source="pos")
    db.add(sale)
    db.flush()
    db.add(models.SaleItem(sale_id=sale.id, product_id=a.id, quantity=3, unit_price=25, subtotal=75))
    db.commit()
    return {"a": a, "b": b, "c": c}


# ─── Descarga en ambos formatos ──────────────────────────────────────────────

@pytest.mark.parametrize("report", REPORTS)
def test_cada_reporte_se_descarga_en_xlsx_y_pdf(client, world, admin_a, auth_headers, report):
    h = auth_headers(admin_a)
    x = download(client, h, report, "xlsx")
    assert x.status_code == 200 and x.headers["content-type"] == XLSX
    assert x.content[:2] == b"PK" and f"reporte_{report}_" in x.headers["content-disposition"]
    wb, summary, headers, _ = sheets(x)
    assert wb.sheetnames == ["Resumen", "Detalle"]
    assert summary["Empresa"] == "Empresa A"
    assert len(summary["Fecha de emisión"]) == 16 and summary["Fecha de emisión"][2] == "/"
    assert headers
    p = download(client, h, report, "pdf")
    assert p.status_code == 200 and p.headers["content-type"] == "application/pdf"
    assert p.content[:5] == b"%PDF-" and p.content.rstrip().endswith(b"%%EOF") and len(p.content) > 1500
    assert f"reporte_{report}_" in p.headers["content-disposition"] and p.headers["content-disposition"].endswith('.pdf"')


def test_formato_por_defecto_es_xlsx(client, world, admin_a, auth_headers):
    r = client.get("/api/reports/inventory", headers=auth_headers(admin_a))
    assert r.status_code == 200 and r.headers["content-type"] == XLSX


# ─── Contenido frente a los endpoints de origen ──────────────────────────────

def test_inventario_valorizado_coincide_con_productos_y_parametros(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    client.post("/api/abc/run", headers=h)
    _, summary, headers, rows = sheets(download(client, h, "inventory"))
    assert headers == ["Código", "Producto", "Categoría", "Proveedor", "Stock", "Costo unitario (S/)", "Valor (S/)",
                       "ABC", "Stock de seguridad", "Punto de reorden", "Estado"]
    body = [r for r in rows if r[0] != "TOTAL"]
    products = {p["code"]: p for p in client.get("/api/products", headers=h).json()}
    assert {r[0] for r in body} == set(products) and len(body) == 3
    for r in body:
        p = products[r[0]]
        assert r[1] == p["name"] and r[4] == p["stock"] and r[5] == float(p["unit_cost"])
        assert r[6] == round(p["stock"] * float(p["unit_cost"]), 2)
    by = {r[0]: r for r in body}
    assert by["BRA-1"][2:4] == ["Ropa", "Textiles Sur"] and by["MED-1"][2:4] == ["—", "—"]
    # valores: BRA 5 x 10 = 50, FAJ 40 x 25.50 = 1020, MED 12 x 10 = 120
    assert [by[c][6] for c in ("BRA-1", "FAJ-1", "MED-1")] == [50.0, 1020.0, 120.0]
    # parametros y ABC
    params = {p["code"]: p for p in client.get("/api/parameters", headers=h).json()}
    assert by["BRA-1"][8:10] == [4.25, 20.0] == [params["BRA-1"]["safety_stock"], params["BRA-1"]["reorder_point"]]
    assert by["MED-1"][8] is None
    abc = {i["code"]: i["category"] for i in client.get("/api/abc/latest", headers=h).json()["items"]}
    assert {c: by[c][7] for c in by} == abc
    # estado
    assert by["BRA-1"][10] == "Por reponer" and by["FAJ-1"][10] == "OK"
    # totales: iguales al valor del inventario del analisis de capital inmovilizado
    total = next(r for r in rows if r[0] == "TOTAL")
    assert total[4] == 57 and total[6] == 1190.0
    assert total[6] == client.get("/api/dead-stock", headers=h).json()["inventory_total_value"]
    assert summary["Valor total del inventario (S/)"] == 1190.0 and summary["Productos activos"] == 3


def test_inventario_excluye_inactivos(client, db, world, company_a, admin_a, auth_headers, make_product):
    make_product(company_a, "Viejo", stock=9, code="OLD", is_active=False)
    _, _, _, rows = sheets(download(client, auth_headers(admin_a), "inventory"))
    assert "OLD" not in [r[0] for r in rows]


def test_reposicion_coincide_con_dashboard_y_parametros(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    _, summary, headers, rows = sheets(download(client, h, "reorder"))
    assert headers == ["Código", "Producto", "Stock", "Punto de reorden", "Faltante (ROP − stock)", "Proveedor",
                       "Tiempo de entrega (días)"]
    assert rows == [["BRA-1", "Brasier", 5, 20.0, 15.0, "Textiles Sur", 7]]
    need = [p for p in client.get("/api/parameters", params={"needs_reorder": True}, headers=h).json()]
    assert [r[0] for r in rows] == [p["code"] for p in need]
    dash = client.get("/api/dashboard/indicators", headers=h).json()["reorder_alerts"]
    assert [(d["code"], d["stock"], d["reorder_point"], d["shortfall"]) for d in dash] == [(r[0], r[2], r[3], r[4]) for r in rows]
    assert summary["Productos por reponer"] == 1


def test_capital_inmovilizado_coincide_con_dead_stock(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    for thr in (90, 180, 365):
        live = client.get("/api/dead-stock", params={"threshold": thr}, headers=h).json()
        _, summary, _, rows = sheets(download(client, h, "dead-stock", threshold=thr))
        body = [r for r in rows if r[0] != "TOTAL"]
        assert [r[0] for r in body] == [i["code"] for i in live["items"]]
        assert [r[7] for r in body] == [i["immobilized_value"] for i in live["items"]]
        assert [r[3] for r in body] == [i["days_without_rotation"] for i in live["items"]]
        assert summary["Umbral de rotación"] == f"{thr} días"
        assert summary["Capital inmovilizado (S/)"] == live["total_immobilized_value"]
        assert summary["Valor total del inventario (S/)"] == live["inventory_total_value"]
        pct = live["immobilized_percentage"]
        assert summary["Porcentaje inmovilizado"] == ("Sin datos" if pct is None else f"{pct:.2f} %")
    # MED-1: entrada hace 200 dias, sin ventas, 12 x 10 = 120
    live = client.get("/api/dead-stock", params={"threshold": 180}, headers=h).json()
    assert [(i["code"], i["immobilized_value"]) for i in live["items"]] == [("MED-1", 120.0)]
    assert live["immobilized_percentage"] == 10.08


def test_dead_stock_usa_el_umbral_de_la_empresa_por_defecto(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    _, summary, _, _ = sheets(download(client, h, "dead-stock"))
    assert summary["Umbral de rotación"] == "90 días"


def test_indicadores_coinciden_con_el_dashboard(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    client.post("/api/abc/run", headers=h)
    src = client.get("/api/dashboard/indicators", headers=h).json()
    _, summary, headers, rows = sheets(download(client, h, "indicators"))
    assert headers == ["Indicador", "Valor", "Unidad", "Numerador", "Denominador", "Fórmula", "Estado"]
    assert summary["Mes"] == src["month"]
    assert len(rows) == 4
    for row, key in zip(rows, ("rotation", "abc_accuracy", "immobilized", "stockouts")):
        ind = src["indicators"][key]
        assert row[0] == ind["label"] and row[5] == ind["formula"] and row[6] == ind["status_label"]
        assert row[1] == (ind["value"] if ind["value"] is not None else "Sin datos")
        assert row[3] == ind["numerator"] and row[4] == ind["denominator"]


def test_indicadores_de_un_mes_pasado(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    first = (today_lima().replace(day=1) - timedelta(days=1)).replace(day=1)
    month = f"{first.year:04d}-{first.month:02d}"
    _, summary, _, rows = sheets(download(client, h, "indicators", month=month))
    assert summary["Mes"] == month
    src = client.get("/api/dashboard/indicators", params={"month": month}, headers=h).json()["indicators"]
    assert rows[0][1] == (src["rotation"]["value"] if src["rotation"]["value"] is not None else "Sin datos")


def test_movimientos_coinciden_con_el_endpoint_de_inventario(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    d_from, d_to = today_lima() - timedelta(days=400), today_lima()
    # 400 dias supera el maximo de 366
    assert download(client, h, "movements", date_from=d_from.isoformat(), date_to=d_to.isoformat()).status_code == 422
    d_from = today_lima() - timedelta(days=365)
    r = download(client, h, "movements", date_from=d_from.isoformat(), date_to=d_to.isoformat())
    assert r.status_code == 200
    _, summary, headers, rows = sheets(r)
    api = client.get("/api/inventory/movements", params={"date_from": d_from.isoformat(), "date_to": d_to.isoformat(),
                                                         "limit": 200}, headers=h).json()
    assert summary["Movimientos"] == len(rows) == api["total"] == 2
    assert summary["Desde"] == d_from.strftime("%d/%m/%Y") and summary["Hasta"] == d_to.strftime("%d/%m/%Y")
    assert headers[:5] == ["Fecha", "Código", "Producto", "Tipo", "Motivo"]
    api_by_id = sorted(api["items"], key=lambda m: m["created_at"])
    assert [r[1] for r in rows] == [m["product_code"] for m in api_by_id]
    assert [r[5:8] for r in rows] == [[m["quantity"], m["previous_stock"], m["new_stock"]] for m in api_by_id]
    assert [r[3] for r in rows] == ["Entrada", "Salida"]


def test_movimientos_filtra_por_rango(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    y = (today_lima() - timedelta(days=1)).isoformat()
    _, summary, _, rows = sheets(download(client, h, "movements", date_from=y, date_to=y))
    assert len(rows) == 1 and rows[0][1] == "BRA-1" and rows[0][8] == "admin_a"
    # por defecto: del primer dia del mes a hoy
    _, summary, _, _ = sheets(download(client, h, "movements"))
    assert summary["Desde"] == today_lima().replace(day=1).strftime("%d/%m/%Y")


def test_movimientos_rango_de_366_dias_es_valido_y_367_no(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    to = today_lima()
    ok = to - timedelta(days=365)  # 366 dias inclusive
    assert download(client, h, "movements", date_from=ok.isoformat(), date_to=to.isoformat()).status_code == 200
    bad = to - timedelta(days=366)  # 367 dias
    assert download(client, h, "movements", date_from=bad.isoformat(), date_to=to.isoformat()).status_code == 422
    assert download(client, h, "movements", date_from=to.isoformat(),
                    date_to=(to - timedelta(days=1)).isoformat()).status_code == 422


# ─── Errores ─────────────────────────────────────────────────────────────────

def test_reporte_desconocido_es_404_y_parametros_invalidos_422(client, world, admin_a, auth_headers):
    h = auth_headers(admin_a)
    assert download(client, h, "no-existe").status_code == 404
    assert download(client, h, "inventory", "csv").status_code == 422
    assert download(client, h, "dead-stock", threshold=100).status_code == 422
    assert download(client, h, "dead-stock", threshold=0).status_code == 422
    assert download(client, h, "indicators", month="2026-13").status_code == 422
    assert download(client, h, "indicators", month="2999-01").status_code == 422
    assert download(client, h, "movements", date_from="no-es-fecha").status_code == 422


# ─── Roles y aislamiento ─────────────────────────────────────────────────────

@pytest.mark.parametrize("report", REPORTS)
def test_inventory_manager_y_cajero_reciben_403(client, world, manager_a, cashier_a, superadmin, auth_headers, report):
    for u in (manager_a, cashier_a, superadmin):
        assert download(client, auth_headers(u), report).status_code == 403
    assert client.get(f"/api/reports/{report}").status_code == 401


def test_empresas_aisladas(client, db, world, company_b, admin_b, auth_headers, make_product):
    pb = make_product(company_b, "Solo B", stock=3, code="B-1")
    h = auth_headers(admin_b)
    wb, summary, _, rows = sheets(download(client, h, "inventory"))
    assert summary["Empresa"] == "Empresa B"
    assert [r[0] for r in rows if r[0] != "TOTAL"] == ["B-1"]
    _, _, _, mv = sheets(download(client, h, "movements"))
    assert mv == []
    _, _, _, rs = sheets(download(client, h, "reorder"))
    assert rs == []
    _, _, _, ds = sheets(download(client, h, "dead-stock"))
    assert [r for r in ds if r[0] != "TOTAL"] == []
    assert download(client, h, "inventory", "pdf").content[:5] == b"%PDF-"


# ─── Escritura segura ────────────────────────────────────────────────────────

def test_textos_peligrosos_se_escriben_como_texto_y_sin_caracteres_ilegales(client, db, company_a, admin_a, auth_headers, make_product):
    make_product(company_a, "=HYPERLINK(\"http://x\")", stock=1, code="+cmd")
    make_product(company_a, "Con\x01control\x1f", stock=1, code="@x")
    h = auth_headers(admin_a)
    r = download(client, h, "inventory")
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    ws = wb["Detalle"]
    cells = {ws.cell(row=i, column=1).value: ws.cell(row=i, column=2) for i in range(2, ws.max_row + 1)}
    assert cells["+cmd"].value == "=HYPERLINK(\"http://x\")" and cells["+cmd"].data_type == "s"
    assert cells["@x"].value == "Concontrol"
    pdf = download(client, h, "inventory", "pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-"


def test_reportes_vacios_se_generan(client, company_a, admin_a, auth_headers):
    h = auth_headers(admin_a)
    for rep in REPORTS:
        for fmt in ("xlsx", "pdf"):
            r = download(client, h, rep, fmt)
            assert r.status_code == 200, (rep, fmt)
    _, summary, _, rows = sheets(download(client, h, "inventory"))
    assert summary["Valor total del inventario (S/)"] == 0 and [r[0] for r in rows] == ["TOTAL"]


def test_pdf_con_muchas_filas_pagina_sin_error(client, db, company_a, admin_a, auth_headers, make_product):
    for i in range(150):
        make_product(company_a, f"Producto largo número {i} " + "x" * 40, stock=i, code=f"C{i:04d}")
    r = download(client, auth_headers(admin_a), "inventory", "pdf")
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and r.content.count(b"/Type /Page\n") >= 2
