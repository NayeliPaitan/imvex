"""QA Sprint 2: pruebas independientes de huecos de cobertura (HU-007, HU-008, HU-009, T15)."""
import io
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from openpyxl import Workbook

import models
import timeutils
from conftest import stock_of
from services.demand import daily_demand

BASE = "/api/imports/sales"
M = "/api/inventory/movements"
HEADER = "fecha,codigo,cantidad,precio_unitario,documento"


def csv_file(text, name="ventas.csv"):
    return {"file": (name, text.encode("utf-8"), "text/csv")}


def _confirm(client, h, files):
    return client.post(BASE, files=files, headers=h)


def _preview(client, h, files):
    return client.post(BASE + "/preview", files=files, headers=h)


@pytest.fixture
def prods(company_a, make_product):
    a = make_product(company_a, "Arroz", stock=10, sale_price="5.00", code="ARR-1")
    b = make_product(company_a, "Azucar", stock=20, sale_price="4.00", code="AZU-1")
    return a, b


# ─── HU-007 ──────────────────────────────────────────────────────────────────

def test_mismo_documento_en_fechas_distintas_son_ventas_distintas(client, auth_headers, db, admin_a, prods):
    text = f"{HEADER}\n01/03/2026,ARR-1,1,,B-1\n02/03/2026,AZU-1,1,,B-1\n02/03/2026,ARR-1,2,,B-1\n"
    b = _confirm(client, auth_headers(admin_a), csv_file(text)).json()
    assert b["sales_count"] == 2
    sales = db.query(models.Sale).order_by(models.Sale.sale_date).all()
    assert [len(s.items) for s in sales] == [1, 2]
    assert float(sales[1].total_amount) == 4.0 * 1 + 5.0 * 2


def test_documentos_distintos_mismo_dia_son_ventas_distintas(client, auth_headers, db, admin_a, prods):
    text = f"{HEADER}\n01/03/2026,ARR-1,1,,B-1\n01/03/2026,ARR-1,2,,B-2\n"
    assert _confirm(client, auth_headers(admin_a), csv_file(text)).json()["sales_count"] == 2


def test_fecha_hoy_aceptada_y_manana_rechazada(client, auth_headers, admin_a, prods):
    today = timeutils.today_lima()
    text = f"{HEADER}\n{today.isoformat()},ARR-1,1,,\n{(today + timedelta(days=1)).isoformat()},ARR-1,1,,\n"
    b = _preview(client, auth_headers(admin_a), csv_file(text)).json()
    assert b["rows_valid"] == 1 and b["rejected"][0]["row"] == 3 and "futura" in b["rejected"][0]["reason"]


@pytest.mark.parametrize("header", [
    "FECHA,CÓDIGO,CANTIDAD,PRECIO_UNITARIO,DOCUMENTO",
    "Fecha,Codigo,Cantidad,Precio_unitario,Documento",
    " fecha , codigo , cantidad ",
    "fecha,Precio Unitario,codigo,cantidad",
])
def test_variaciones_de_encabezado(client, auth_headers, admin_a, prods, header):
    cols = header.split(",")
    row = {"fecha": "01/03/2026", "codigo": "ARR-1", "cantidad": "2", "precio": "3", "doc": "D"}
    vals = []
    for c in cols:
        n = c.strip().lower().replace("ó", "o").replace(" ", "_")
        vals.append({"fecha": row["fecha"], "codigo": row["codigo"], "cantidad": row["cantidad"],
                     "precio_unitario": row["precio"], "documento": row["doc"]}[n])
    r = _confirm(client, auth_headers(admin_a), csv_file(header + "\n" + ",".join(vals) + "\n"))
    assert r.status_code == 201 and r.json()["rows_imported"] == 1


def test_sin_columna_precio_usa_precio_de_venta(client, auth_headers, db, admin_a, prods):
    r = _confirm(client, auth_headers(admin_a), csv_file("fecha,codigo,cantidad\n01/03/2026,ARR-1,3\n"))
    assert r.status_code == 201
    it = db.query(models.SaleItem).one()
    assert float(it.unit_price) == 5.0 and float(it.subtotal) == 15.0


def test_precio_cero_explicito_es_valido(client, auth_headers, db, admin_a, prods):
    r = _confirm(client, auth_headers(admin_a), csv_file(f"{HEADER}\n01/03/2026,ARR-1,3,0,\n"))
    assert r.status_code == 201
    assert float(db.query(models.SaleItem).one().unit_price) == 0.0


def test_solo_encabezados_vista_previa_vacia_y_confirmar_400(client, auth_headers, db, admin_a, prods):
    h = auth_headers(admin_a)
    p = _preview(client, h, csv_file(HEADER + "\n"))
    assert p.status_code == 200 and p.json()["rows_total"] == 0
    assert _confirm(client, h, csv_file(HEADER + "\n")).status_code == 400
    assert db.query(models.SalesImport).count() == 0


@pytest.mark.parametrize("name", ["v.xls", "v.txt", "v", "v.csv.exe", "v.pdf"])
def test_extension_no_admitida(client, auth_headers, admin_a, prods, name):
    assert _preview(client, auth_headers(admin_a), {"file": (name, b"a,b", "text/csv")}).status_code in (400, 415)


def test_extension_en_mayusculas_se_acepta(client, auth_headers, admin_a, prods):
    r = _preview(client, auth_headers(admin_a), csv_file(f"{HEADER}\n01/03/2026,ARR-1,1,,\n", name="VENTAS.CSV"))
    assert r.status_code == 200 and r.json()["rows_valid"] == 1


def test_importadas_sin_movimientos_ni_cambio_de_stock_y_total_es_suma(client, auth_headers, db, admin_a, prods):
    a, b = prods
    text = f"{HEADER}\n01/03/2026,ARR-1,3,2.50,D\n01/03/2026,AZU-1,7,1.10,D\n"
    _confirm(client, auth_headers(admin_a), csv_file(text))
    s = db.query(models.Sale).one()
    assert float(s.total_amount) == pytest.approx(3 * 2.5 + 7 * 1.1)
    assert s.discount == 0 and s.status == "completed"
    assert db.query(models.InventoryMovement).count() == 0
    assert stock_of(db, a.id) == 10 and stock_of(db, b.id) == 20


def test_revertir_no_toca_ventas_pos_ni_inventario_del_mismo_dia(client, auth_headers, db, admin_a, cashier_a, manager_a, prods):
    a, _ = prods
    today = timeutils.today_lima().strftime("%d/%m/%Y")
    client.post("/api/sales", json={"items": [{"product_id": a.id, "quantity": 1}]}, headers=auth_headers(cashier_a))
    client.post(M, json={"product_id": a.id, "movement_type": "out", "quantity": 1, "reason_code": "venta"},
                headers=auth_headers(manager_a))
    b = _confirm(client, auth_headers(admin_a), csv_file(f"{HEADER}\n{today},ARR-1,4,,\n")).json()
    client.delete(f"{BASE}/{b['id']}", headers=auth_headers(admin_a))
    assert sorted(s.source for s in db.query(models.Sale).all()) == ["inventory", "pos"]
    assert stock_of(db, a.id) == 8
    assert client.get("/api/sales/cierre", headers=auth_headers(admin_a)).json()["total_ventas"] == 2


def test_stock_sin_cambios_al_revertir(client, auth_headers, db, admin_a, prods):
    a, _ = prods
    b = _confirm(client, auth_headers(admin_a), csv_file(f"{HEADER}\n01/03/2026,ARR-1,4,,\n")).json()
    client.delete(f"{BASE}/{b['id']}", headers=auth_headers(admin_a))
    assert stock_of(db, a.id) == 10 and db.query(models.InventoryMovement).count() == 0


def test_codigo_con_espacios_alrededor(client, auth_headers, admin_a, prods):
    r = _confirm(client, auth_headers(admin_a), csv_file(f"{HEADER}\n01/03/2026, arr-1 ,1,,\n"))
    assert r.status_code == 201 and r.json()["rows_imported"] == 1


def test_cantidad_y_precio_extremos_no_provocan_500(client, auth_headers, admin_a, prods):
    """Cantidad e importes dentro de los límites de columna individuales, pero con subtotal fuera de Numeric(12,2)."""
    text = f"{HEADER}\n01/03/2026,ARR-1,2147483647,9999999999.99,\n"
    h = auth_headers(admin_a)
    p = _preview(client, h, csv_file(text))
    assert p.status_code == 200
    r = _confirm(client, h, csv_file(text))
    assert r.status_code < 500, f"confirmación respondió {r.status_code}"


def test_cuerpo_sin_archivo_422(client, auth_headers, admin_a):
    assert client.post(BASE + "/preview", headers=auth_headers(admin_a)).status_code == 422


def test_orden_del_listado_de_lotes_reciente_primero(client, auth_headers, admin_a, prods):
    h = auth_headers(admin_a)
    one = _confirm(client, h, csv_file(f"{HEADER}\n01/03/2026,ARR-1,1,,\n")).json()
    two = _confirm(client, h, csv_file(f"{HEADER}\n02/03/2026,ARR-1,1,,\n")).json()
    assert [b["id"] for b in client.get(BASE, headers=h).json()] == [two["id"], one["id"]]


# ─── HU-008 / HU-009 ─────────────────────────────────────────────────────────

def _post(client, h, pid, mtype, qty, code=None):
    body = {"product_id": pid, "movement_type": mtype, "quantity": qty}
    if code:
        body["reason_code"] = code
    return client.post(M, json=body, headers=h)


def test_manager_registra_in_out_adjustment_y_cajero_no(client, auth_headers, manager_a, cashier_a, product_a):
    h = auth_headers(manager_a)
    assert _post(client, h, product_a.id, "in", 1, "compra").status_code == 201
    assert _post(client, h, product_a.id, "out", 1, "merma").status_code == 201
    assert _post(client, h, product_a.id, "adjustment", 5).status_code == 201
    hc = auth_headers(cashier_a)
    assert _post(client, hc, product_a.id, "in", 1, "compra").status_code == 403
    assert client.get(M, headers=hc).status_code == 403


def test_manager_no_accede_a_importaciones(client, auth_headers, manager_a):
    h = auth_headers(manager_a)
    assert client.get(BASE, headers=h).status_code == 403
    assert client.post(BASE + "/preview", files=csv_file(HEADER + "\n"), headers=h).status_code == 403


def test_salida_venta_aparece_en_ventas_de_hoy_y_cierre(client, auth_headers, admin_a, manager_a, product_a):
    r = _post(client, auth_headers(manager_a), product_a.id, "out", 2, "venta").json()
    today = client.get("/api/sales/today", headers=auth_headers(admin_a)).json()
    assert [s["id"] for s in today] == [r["reference_id"]]
    assert today[0]["source"] == "inventory" and today[0]["payment_method"] == "efectivo"
    assert today[0]["items"][0]["unit_price"] in (25, 25.0, "25.00")
    c = client.get("/api/sales/cierre", headers=auth_headers(admin_a)).json()
    assert c["total_general"] == 50.0


def test_offset_mayor_que_el_total(client, auth_headers, manager_a, product_a):
    h = auth_headers(manager_a)
    _post(client, h, product_a.id, "in", 1, "compra")
    r = client.get(M, params={"offset": 100}, headers=h).json()
    assert r["total"] == 1 and r["items"] == []


def test_filtro_motivo_y_fechas_combinados_y_producto_de_otra_empresa(client, auth_headers, manager_a, admin_b, product_a):
    h = auth_headers(manager_a)
    _post(client, h, product_a.id, "in", 1, "compra")
    today = timeutils.today_lima().isoformat()
    assert client.get(M, params={"reason_code": "compra", "date_from": today, "date_to": today}, headers=h).json()["total"] == 1
    assert client.get(M, params={"reason_code": "merma", "date_from": today, "date_to": today}, headers=h).json()["total"] == 0
    # otra empresa no puede registrar sobre el producto ni filtrarlo
    assert _post(client, auth_headers(admin_b), product_a.id, "in", 1, "compra").status_code == 404
    assert client.get(M, params={"product_id": product_a.id}, headers=auth_headers(admin_b)).json()["total"] == 0


def test_movimientos_filtro_fecha_invalida_422(client, auth_headers, manager_a):
    assert client.get(M, params={"date_from": "no-es-fecha"}, headers=auth_headers(manager_a)).status_code == 422


def test_cantidad_gigante_no_provoca_500(client, auth_headers, manager_a, product_a):
    r = _post(client, auth_headers(manager_a), product_a.id, "in", 3_000_000_000, "compra")
    assert r.status_code in (400, 422), f"respondió {r.status_code}"


def test_entrada_que_desborda_stock_no_provoca_500(client, auth_headers, db, manager_a, product_a):
    # La cantidad por movimiento está acotada (1 000 000): se deja el stock cerca del máximo directamente.
    db.query(models.Product).filter_by(id=product_a.id).update({"stock": 2_147_483_000})
    db.commit()
    h = auth_headers(manager_a)
    assert _post(client, h, product_a.id, "in", 647, "compra").status_code == 201
    r = _post(client, h, product_a.id, "in", 1, "compra")
    assert r.status_code == 400 and "excede" in r.json()["detail"]
    assert _post(client, h, product_a.id, "in", 1_000_001, "compra").status_code == 422


# ─── T15 ─────────────────────────────────────────────────────────────────────

def test_demanda_con_importacion_real_y_las_tres_fuentes(client, auth_headers, db, admin_a, manager_a, cashier_a,
                                                          company_a, prods):
    a, _ = prods
    today = timeutils.today_lima()
    client.post("/api/sales", json={"items": [{"product_id": a.id, "quantity": 2}]}, headers=auth_headers(cashier_a))
    _post(client, auth_headers(manager_a), a.id, "out", 3, "venta")
    _post(client, auth_headers(manager_a), a.id, "out", 1, "merma")  # no es demanda
    y = today - timedelta(days=1)
    _confirm(client, auth_headers(admin_a), csv_file(f"{HEADER}\n{y.strftime('%d/%m/%Y')},ARR-1,6,,\n"))
    s = dict(daily_demand(db, company_a.id, a.id, y - timedelta(days=1), today))
    assert s == {y - timedelta(days=1): 0, y: 6, today: 5}
    # tras revertir, la demanda importada desaparece
    batch = client.get(BASE, headers=auth_headers(admin_a)).json()[0]
    client.delete(f"{BASE}/{batch['id']}", headers=auth_headers(admin_a))
    s = dict(daily_demand(db, company_a.id, a.id, y, today))
    assert s[y] == 0 and s[today] == 5


def test_demanda_un_solo_dia_y_rango_largo(db, company_a, product_a):
    d = datetime(2026, 1, 1).date()
    assert daily_demand(db, company_a.id, product_a.id, d, d) == [(d, 0)]
    assert len(daily_demand(db, company_a.id, product_a.id, d, d + timedelta(days=364))) == 365
