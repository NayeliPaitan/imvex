"""Sprint 2 - HU-007: importación del historial de ventas."""
import io
from datetime import date, datetime, timedelta

import pytest
from openpyxl import Workbook, load_workbook

import models
import timeutils
from conftest import stock_of

BASE = "/api/imports/sales"
HEADER = "fecha,codigo,cantidad,precio_unitario,documento"


def csv_file(text, name="ventas.csv"):
    return {"file": (name, text.encode("utf-8"), "text/csv")}


def xlsx_file(rows, name="ventas.xlsx"):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return {"file": (name, buf.getvalue(), "application/octet-stream")}


@pytest.fixture
def prods(company_a, make_product):
    a = make_product(company_a, "Arroz", stock=10, sale_price="5.00", code="ARR-1")
    b = make_product(company_a, "Azúcar", stock=20, sale_price="4.00", code="AZU-1")
    return a, b


def _preview(client, h, files):
    return client.post(BASE + "/preview", files=files, headers=h)


def _confirm(client, h, files):
    return client.post(BASE, files=files, headers=h)


GOOD = f"""{HEADER}
01/03/2026,ARR-1,3,5.50,B001-1
2026-03-01,azu-1,2,,B001-1
02/03/2026,ARR-1,1,,
02/03/2026,ARR-1,4,,
"""


# ─── Criterios de aceptación ─────────────────────────────────────────────────

def test_archivo_valido_crea_ventas_sin_tocar_stock_ni_movimientos(client, auth_headers, db, admin_a, prods):
    a, b = prods
    r = _confirm(client, auth_headers(admin_a), csv_file(GOOD))
    assert r.status_code == 201
    body = r.json()
    assert (body["rows_total"], body["rows_imported"], body["rows_rejected"], body["status"]) == (4, 4, 0, "completed")
    # B001-1 el 01/03 agrupa 2 filas; las dos filas sin documento son 2 ventas -> 3 ventas
    assert body["sales_count"] == 3
    sales = db.query(models.Sale).order_by(models.Sale.id).all()
    assert len(sales) == 3 and all(s.source == "import" and s.import_id == body["id"] for s in sales)
    assert db.query(models.SaleItem).count() == 4
    grouped = [s for s in sales if len(s.items) == 2][0]
    assert float(grouped.total_amount) == 3 * 5.50 + 2 * 4.00
    # precio vacío -> precio de venta actual del producto
    prices = sorted(float(i.unit_price) for s in sales for i in s.items)
    assert prices == [4.0, 5.0, 5.0, 5.5]
    assert stock_of(db, a.id) == 10 and stock_of(db, b.id) == 20
    assert db.query(models.InventoryMovement).count() == 0


def test_fecha_de_venta_a_las_12_de_lima(client, auth_headers, db, admin_a, prods):
    _confirm(client, auth_headers(admin_a), csv_file(f"{HEADER}\n01/03/2026,ARR-1,1,,\n"))
    s = db.query(models.Sale).one()
    assert timeutils.to_lima(s.sale_date).strftime("%Y-%m-%d %H:%M") == "2026-03-01 12:00"


def test_filas_invalidas_con_numero_y_motivo_y_no_se_importan(client, auth_headers, db, admin_a, prods):
    tomorrow = (timeutils.today_lima() + timedelta(days=1)).isoformat()
    text = f"""{HEADER}
01/03/2026,ARR-1,3,5,
,ARR-1,1,,
31/02/2026,ARR-1,1,,
{tomorrow},ARR-1,1,,
01/03/2026,,1,,
01/03/2026,NOEXISTE,1,,
01/03/2026,ARR-1,,,
01/03/2026,ARR-1,2.5,,
01/03/2026,ARR-1,0,,
01/03/2026,ARR-1,-1,,
01/03/2026,ARR-1,abc,,
01/03/2026,ARR-1,1,-3,
01/03/2026,ARR-1,1,xyz,
01/03/2026,ARR-1,3,5,
"""
    h = auth_headers(admin_a)
    body = _confirm(client, h, csv_file(text)).json()
    assert body["rows_total"] == 14 and body["rows_imported"] == 1 and body["rows_rejected"] == 13
    rej = {r["row"]: r["reason"] for r in body["rejected"]}
    assert sorted(rej) == list(range(3, 16))
    assert "Fecha vacía" in rej[3]
    assert "Fecha inválida" in rej[4]
    assert "futura" in rej[5]
    assert "Código vacío" in rej[6]
    assert "inexistente" in rej[7]
    assert "Cantidad vacía" in rej[8]
    assert "entero" in rej[9]
    assert "mayor que 0" in rej[10] and "mayor que 0" in rej[11]
    assert "entero" in rej[12]
    assert "negativo" in rej[13]
    assert "número" in rej[14]
    assert "duplicada" in rej[15]
    assert db.query(models.SaleItem).count() == 1


def test_codigo_sin_distinguir_mayusculas_y_producto_inactivo_valido(client, auth_headers, db, admin_a, prods):
    a, _ = prods
    db.query(models.Product).filter_by(id=a.id).update({"is_active": False})
    db.commit()
    body = _confirm(client, auth_headers(admin_a), csv_file(f"{HEADER}\n01/03/2026,arr-1,1,,\n")).json()
    assert body["rows_imported"] == 1


def test_vista_previa_no_guarda_nada_y_devuelve_totales(client, auth_headers, db, admin_a, prods):
    rows = "\n".join(f"01/03/2026,ARR-1,{i},,D{i}" for i in range(1, 61))
    text = f"{HEADER}\n{rows}\n01/03/2026,ZZZ,1,,\n"
    r = _preview(client, auth_headers(admin_a), csv_file(text))
    assert r.status_code == 200
    b = r.json()
    assert (b["rows_total"], b["rows_valid"], b["rows_rejected"], b["sales_count"]) == (61, 60, 1, 60)
    assert len(b["valid_preview"]) == 50 and b["valid_preview"][0]["row"] == 2
    assert b["rejected"] == [{"row": 62, "reason": "Código inexistente: ZZZ"}]
    assert b["already_imported"] is False
    assert db.query(models.Sale).count() == 0 and db.query(models.SalesImport).count() == 0
    assert db.query(models.SaleItem).count() == 0


def test_mismo_archivo_dos_veces_409_y_reimportable_tras_revertir(client, auth_headers, db, admin_a, prods):
    h = auth_headers(admin_a)
    first = _confirm(client, h, csv_file(GOOD))
    assert first.status_code == 201
    assert _confirm(client, h, csv_file(GOOD, name="otro_nombre.csv")).status_code == 409
    assert _preview(client, h, csv_file(GOOD)).json()["already_imported"] is True
    assert db.query(models.SalesImport).count() == 1
    assert client.delete(f"{BASE}/{first.json()['id']}", headers=h).status_code == 200
    assert _confirm(client, h, csv_file(GOOD)).status_code == 201


def test_revertir_elimina_solo_sus_ventas(client, auth_headers, db, admin_a, manager_a, cashier_a, prods):
    a, b = prods
    h = auth_headers(admin_a)
    client.post("/api/sales", json={"items": [{"product_id": a.id, "quantity": 1}]}, headers=auth_headers(cashier_a))
    client.post("/api/inventory/movements", json={"product_id": a.id, "movement_type": "out", "quantity": 1,
                                                  "reason_code": "venta"}, headers=auth_headers(manager_a))
    one = _confirm(client, h, csv_file(GOOD)).json()
    two = _confirm(client, h, csv_file(f"{HEADER}\n05/03/2026,AZU-1,7,,\n")).json()
    assert db.query(models.Sale).count() == 2 + 3 + 1
    r = client.delete(f"{BASE}/{one['id']}", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "reverted"
    db.expire_all()
    assert {s.source for s in db.query(models.Sale).all()} == {"pos", "inventory", "import"}
    assert db.query(models.Sale).filter_by(import_id=one["id"]).count() == 0
    assert db.query(models.Sale).filter_by(import_id=two["id"]).count() == 1
    assert db.query(models.Sale).filter(models.Sale.source != "import").count() == 2
    assert db.query(models.SaleItem).count() == 2 + 1
    assert db.query(models.SalesImport).filter_by(id=one["id"]).one().status == "reverted"
    assert client.delete(f"{BASE}/{one['id']}", headers=h).status_code == 409
    assert client.delete(f"{BASE}/9999", headers=h).status_code == 404
    listed = {b["id"]: b for b in client.get(BASE, headers=h).json()}
    assert listed[one["id"]]["status"] == "reverted" and listed[two["id"]]["sales_count"] == 1


def test_importadas_no_aparecen_en_cierre_hoy_ni_dashboard(client, auth_headers, db, admin_a, prods):
    h = auth_headers(admin_a)
    today = timeutils.today_lima().strftime("%d/%m/%Y")
    assert _confirm(client, h, csv_file(f"{HEADER}\n{today},ARR-1,5,,\n")).status_code == 201
    assert db.query(models.Sale).count() == 1
    c = client.get("/api/sales/cierre", headers=h).json()
    assert c["total_ventas"] == 0 and c["total_general"] == 0
    assert client.get("/api/sales/today", headers=h).json() == []
    d = client.get("/api/inventory/dashboard", headers=h).json()
    assert d["total_sales_today"] == 0 and d["total_sales_month"] == 0
    assert d["top_products"] == [] and d["recent_sales"] == []


def test_aislamiento_entre_empresas(client, auth_headers, db, admin_a, admin_b, company_b, make_product, prods):
    one = _confirm(client, auth_headers(admin_a), csv_file(GOOD)).json()
    hb = auth_headers(admin_b)
    assert client.get(BASE, headers=hb).json() == []
    assert client.delete(f"{BASE}/{one['id']}", headers=hb).status_code == 404
    assert db.query(models.Sale).filter_by(import_id=one["id"]).count() == 3
    # B no ve los productos de A: el código de A no existe para B
    make_product(company_b, "Propio", code="B-1")
    r = _preview(client, hb, csv_file(GOOD)).json()
    assert r["rows_valid"] == 0 and r["rows_rejected"] == 4
    # el mismo archivo no está "ya importado" para B
    assert _preview(client, hb, csv_file(GOOD)).json()["already_imported"] is False


def test_csv_punto_y_coma(client, auth_headers, db, admin_a, prods):
    text = f"fecha;codigo;cantidad;precio_unitario;documento\r\n01/03/2026;ARR-1;3;5,50;D1\r\n02/03/2026;AZU-1;2;;\r\n"
    r = _confirm(client, auth_headers(admin_a), {"file": ("pv.csv", text.encode("utf-8"), "text/csv")})
    assert r.status_code == 201 and r.json()["rows_imported"] == 2
    item = db.query(models.SaleItem).filter_by(product_id=prods[0].id).one()
    assert float(item.unit_price) == 5.5 and item.quantity == 3


def test_csv_con_bom_encabezados_con_tilde_y_mayusculas(client, auth_headers, admin_a, prods):
    text = "﻿Fecha,Código,CANTIDAD,Precio_Unitario,Documento\n01/03/2026,ARR-1,1,,\n"
    r = _confirm(client, auth_headers(admin_a), {"file": ("b.csv", text.encode("utf-8"), "text/csv")})
    assert r.status_code == 201 and r.json()["rows_imported"] == 1


def test_xlsx_con_fechas_nativas_y_numeros(client, auth_headers, db, admin_a, make_product, company_a, prods):
    make_product(company_a, "Numérico", code="1001", sale_price="2.00")
    rows = [
        ["Fecha", "Código", "Cantidad", "Precio_unitario", "Documento"],
        [datetime(2026, 3, 1), "ARR-1", 3, 5.5, "B-1"],
        [datetime(2026, 3, 2), 1001, 2.0, None, None],          # código numérico, cantidad float entera
        ["03/03/2026", "AZU-1", "4", "3.25", None],              # texto
        [None, None, None, None, None],                           # fila vacía: se omite
        [datetime(2026, 3, 4), "ARR-1", 1.5, None, None],        # cantidad no entera
    ]
    r = _confirm(client, auth_headers(admin_a), xlsx_file(rows))
    assert r.status_code == 201
    b = r.json()
    assert (b["rows_total"], b["rows_imported"], b["rows_rejected"]) == (4, 3, 1)
    assert b["rejected"][0]["row"] == 6
    assert db.query(models.Sale).filter_by(source="import").count() == 3


def test_archivos_invalidos(client, auth_headers, admin_a, prods):
    h = auth_headers(admin_a)
    assert _preview(client, h, {"file": ("x.txt", b"hola", "text/plain")}).status_code == 400
    assert _preview(client, h, csv_file("fecha,codigo\n01/03/2026,ARR-1\n")).status_code == 400
    assert _preview(client, h, {"file": ("v.csv", b"", "text/csv")}).status_code == 400
    assert _preview(client, h, {"file": ("v.xlsx", b"no es un xlsx", "application/octet-stream")}).status_code == 400
    assert _preview(client, h, {"file": ("v.csv", "fecha,codigo,cantidad\n\xe9".encode("latin-1"), "text/csv")}).status_code == 400
    big = HEADER + "\n" + "01/03/2026,ARR-1,1,,\n" * 3
    assert _preview(client, h, {"file": ("v.csv", big.encode() + b"x" * (5 * 1024 * 1024), "text/csv")}).status_code == 413
    # sin filas válidas no se crea un lote vacío
    assert _confirm(client, h, csv_file(f"{HEADER}\n01/03/2026,NOPE,1,,\n")).status_code == 400
    assert client.get(BASE, headers=h).json() == []


@pytest.mark.slow
def test_limite_de_20000_filas(client, auth_headers, admin_a, prods):
    rows = "\n".join(f"01/03/2026,ARR-1,{i},," for i in range(1, 20002))
    r = _preview(client, auth_headers(admin_a), csv_file(f"{HEADER}\n{rows}\n"))
    assert r.status_code == 400 and "20 000" in r.json()["detail"]
    ok = "\n".join(f"01/03/2026,ARR-1,{i},," for i in range(1, 20001))
    assert _preview(client, auth_headers(admin_a), csv_file(f"{HEADER}\n{ok}\n")).json()["rows_valid"] == 20000


def test_plantillas(client, auth_headers, admin_a):
    h = auth_headers(admin_a)
    r = client.get(BASE + "/template", params={"format": "csv"}, headers=h)
    assert r.status_code == 200 and "csv" in r.headers["content-type"]
    lines = r.content.decode("utf-8").strip().splitlines()
    assert lines[0] == HEADER and len(lines) == 2
    r = client.get(BASE + "/template", params={"format": "xlsx"}, headers=h)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    assert [c.value for c in ws[1]] == HEADER.split(",") and ws.max_row == 2
    assert client.get(BASE + "/template", params={"format": "pdf"}, headers=h).status_code == 422
    assert client.get(BASE + "/template", headers=h).status_code == 200


def test_la_plantilla_descargada_se_importa(client, auth_headers, admin_a, make_product, company_a):
    make_product(company_a, "Ej", code="PROD-001")
    h = auth_headers(admin_a)
    for fmt in ("csv", "xlsx"):
        content = client.get(BASE + "/template", params={"format": fmt}, headers=h).content
        r = _preview(client, h, {"file": (f"plantilla.{fmt}", content, "application/octet-stream")})
        assert r.status_code == 200 and r.json()["rows_valid"] == 1


# ─── Permisos (T8) ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("who", ["manager_a", "cashier_a", "superadmin"])
def test_solo_company_admin(client, auth_headers, request, who, prods):
    h = auth_headers(request.getfixturevalue(who))
    assert _preview(client, h, csv_file(GOOD)).status_code == 403
    assert _confirm(client, h, csv_file(GOOD)).status_code == 403
    assert client.get(BASE, headers=h).status_code == 403
    assert client.delete(f"{BASE}/1", headers=h).status_code == 403
    assert client.get(BASE + "/template", headers=h).status_code == 403


def test_sin_token_401(client):
    assert client.get(BASE).status_code == 401
    assert client.post(BASE + "/preview", files=csv_file(GOOD)).status_code == 401


def test_fecha_anterior_al_2000_rechazada(client, auth_headers, admin_a, prods):
    text = f"{HEADER}\n31/12/1999,ARR-1,1,,\n01/01/2000,ARR-1,1,,\n"
    b = _preview(client, auth_headers(admin_a), csv_file(text)).json()
    assert b["rows_valid"] == 1 and b["rejected"] == [{"row": 2, "reason": "Fecha demasiado antigua"}]


def test_importe_demasiado_grande_por_fila_y_por_venta(client, auth_headers, db, admin_a, prods):
    h = auth_headers(admin_a)
    text = (f"{HEADER}\n01/03/2026,ARR-1,2147483647,9999999999.99,\n"
            "01/03/2026,ARR-1,1,6000000000,D1\n01/03/2026,AZU-1,1,6000000000,D1\n01/03/2026,AZU-1,1,1,D1\n")
    p = _preview(client, h, csv_file(text)).json()
    assert [r["row"] for r in p["rejected"]] == [2, 4]
    assert all(r["reason"] == "Importe demasiado grande" for r in p["rejected"])
    r = _confirm(client, h, csv_file(text))
    assert r.status_code == 201
    assert r.json()["rows_imported"] == 2 and r.json()["rows_rejected"] == 2
    assert r.json()["rejected"] == p["rejected"]
